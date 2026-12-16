"""Statistics for comparing counts between a target and a reference corpus.

log_odds_ratios: for each row's 2x2 table of counts

                    positive   negative
    target          pos        neg
    reference       ref_pos    ref_neg

it reports the log odds ratio (log of (pos * ref_neg) / (neg * ref_pos)), its
standard error, a two-sided Fisher exact p-value, and a false-discovery-rate
adjusted q-value.

The Fisher test is computed for all rows at once (fisher_exact_p_values), not
one scipy call per table: the same exact p-values, in well under a second for
tens of thousands of terms instead of several seconds.

Two details matter for correctness:

* The Haldane correction (+0.5 per cell) applies to the *log odds* only, so
  tables with a zero cell get finite, shrunk-toward-zero estimates. The Fisher
  test runs on the raw integer counts: it's an exact test on counts, and
  scipy's implementation truncates fractional counts to integers anyway, which
  would silently undo the correction.
* Testing thousands of rows at p < 0.01 yields many false positives. q-values
  (Benjamini-Hochberg) bound the expected share of false positives among the
  rows called significant, so filter on q rather than p.

The Fisher test needs scipy: `pip install 'sifti[stats]'`.
"""

from __future__ import annotations

import warnings
from collections.abc import Iterable
from typing import Any, Literal

import numpy as np
import pandas as pd

from ._optional import require
from .poles import all_poles, count_column


def log_odds_ratios(
    data: pd.DataFrame,
    *,
    positive: str = "pos",
    negative: str = "neg",
    reference_positive: str = "ref_pos",
    reference_negative: str = "ref_neg",
    correction: Literal["haldane", "zeros", "none"] = "haldane",
    adjust: Literal["fdr", "none"] = "fdr",
) -> pd.DataFrame:
    """Return a copy of `data` with log_odds, standard_error, p_value, q_value.

    * correction="haldane" adds 0.5 to every cell before taking the log odds;
      "zeros" only for rows with a zero cell; "none" leaves zero-cell rows with
      a missing log odds.
    * adjust="fdr" fills q_value with Benjamini-Hochberg adjusted p-values;
      "none" copies p_value.

    Counts must be non-negative whole numbers. The input is never modified.
    """
    columns = [positive, negative, reference_positive, reference_negative]
    counts = data[columns].to_numpy(dtype=float)
    if (counts < 0).any() or not np.all(np.equal(np.mod(counts, 1), 0)):
        raise ValueError(f"{columns} must hold non-negative whole-number counts")

    has_zero = (counts == 0).any(axis=1)
    if correction == "haldane":
        corrected = counts + 0.5
    elif correction == "zeros":
        corrected = counts + np.where(has_zero, 0.5, 0.0)[:, None]
    elif correction == "none":
        corrected = counts
    else:
        raise ValueError(f"unknown correction {correction!r}")

    target_positive, target_negative, ref_positive, ref_negative = corrected.T
    with np.errstate(divide="ignore", invalid="ignore"):
        log_odds = np.log(target_positive * ref_negative) - np.log(
            target_negative * ref_positive,
        )
        standard_error = np.sqrt((1.0 / corrected).sum(axis=1))
    finite = np.isfinite(log_odds)
    log_odds = np.where(finite, log_odds, np.nan)
    standard_error = np.where(finite, standard_error, np.nan)

    p_values = fisher_exact_p_values(counts.astype(np.int64))
    q_values = benjamini_hochberg(p_values) if adjust == "fdr" else p_values
    return data.assign(
        log_odds=log_odds,
        standard_error=standard_error,
        p_value=p_values,
        q_value=q_values,
    )


# Probabilities within this relative slack of the observed table's count as "at
# least as extreme", so floating-point noise can't split exact ties (scipy does
# the same).
_TIE_TOLERANCE = 1e-7
# Points evaluated per batch; bounds memory for corpora with very common terms.
_BATCH_POINTS = 5_000_000


def fisher_exact_p_values(tables: np.ndarray) -> np.ndarray:
    """Two-sided Fisher exact p-values for rows of [a, b, c, d] integer counts.

    The p-value sums the hypergeometric probabilities of every table with the
    same margins that is no more likely than the observed one. Each table's
    possible values run over at most its positive total (a + c), so for term
    counts the total work is about the number of mentions in both corpora,
    done in vectorized batches. Matches scipy.stats.fisher_exact to within
    about 1e-9 relative.
    """
    special = require("scipy.special", extra="stats")
    tables = np.asarray(tables, dtype=np.int64)
    a, b, c, d = tables.T
    target_total, reference_total, positive_total = a + b, c + d, a + c
    grand_total = target_total + reference_total
    lowest = np.maximum(0, positive_total - reference_total)
    highest = np.minimum(target_total, positive_total)
    support_sizes = highest - lowest + 1

    def log_numerator(successes: np.ndarray, rows: np.ndarray) -> np.ndarray:
        """log of C(target_total, x) * C(reference_total, positive_total - x)."""
        n_target, n_reference = target_total[rows], reference_total[rows]
        n_positive = positive_total[rows]
        return (
            special.gammaln(n_target + 1)
            - special.gammaln(successes + 1)
            - special.gammaln(n_target - successes + 1)
            + special.gammaln(n_reference + 1)
            - special.gammaln(n_positive - successes + 1)
            - special.gammaln(n_reference - n_positive + successes + 1)
        )

    p_values = np.empty(len(tables))
    for rows in _batches(support_sizes, _BATCH_POINTS):
        sizes = support_sizes[rows]
        table_of_point = np.repeat(np.arange(rows.size), sizes)
        offsets = np.arange(sizes.sum()) - np.repeat(np.cumsum(sizes) - sizes, sizes)
        successes = lowest[rows][table_of_point] + offsets

        observed = log_numerator(a[rows], rows)
        relative = log_numerator(successes, rows[table_of_point])
        relative -= observed[table_of_point]
        as_extreme = relative <= np.log1p(_TIE_TOLERANCE)
        # Relative to the observed table, so nothing overflows; points that
        # aren't as extreme contribute zero without being exponentiated.
        tail_sums = np.bincount(
            table_of_point,
            weights=np.exp(np.where(as_extreme, relative, -np.inf)),
            minlength=rows.size,
        )
        log_denominator = (
            special.gammaln(grand_total[rows] + 1)
            - special.gammaln(positive_total[rows] + 1)
            - special.gammaln(grand_total[rows] - positive_total[rows] + 1)
        )
        p_values[rows] = np.minimum(np.exp(observed - log_denominator) * tail_sums, 1.0)
    return p_values


def _batches(sizes: np.ndarray, budget: int) -> list[np.ndarray]:
    """Consecutive row indices grouped so each group's sizes sum to <= budget
    (a single oversized row gets a group of its own)."""
    groups, current, used = [], [], 0
    for row, size in enumerate(sizes):
        if current and used + size > budget:
            groups.append(np.array(current))
            current, used = [], 0
        current.append(row)
        used += int(size)
    if current:
        groups.append(np.array(current))
    return groups


def benjamini_hochberg(p_values: np.ndarray) -> np.ndarray:
    """Benjamini-Hochberg q-values: the smallest false discovery rate at which
    each test would be called significant. Missing p-values stay missing."""
    p_values = np.asarray(p_values, dtype=float)
    q_values = np.full(p_values.shape, np.nan)
    present = np.flatnonzero(~np.isnan(p_values))
    if present.size == 0:
        return q_values
    order = present[np.argsort(p_values[present], kind="stable")]
    ranks = np.arange(1, order.size + 1)
    scaled = p_values[order] * order.size / ranks
    # Each q-value is the minimum of the scaled values at its rank or later.
    monotone = np.minimum.accumulate(scaled[::-1])[::-1]
    q_values[order] = np.minimum(monotone, 1.0)
    return q_values


def significance_stars(p_value: float) -> str:
    """'***' below 0.001, '**' below 0.01, '*' below 0.05, otherwise ''."""
    if p_value != p_value:  # NaN
        return ""
    for threshold, stars in ((0.001, "***"), (0.01, "**"), (0.05, "*")):
        if p_value < threshold:
            return stars
    return ""


# ------------------------------------------------- per-category significance

Comparison = Literal["zero", "rest", "baseline"]


# Each test's columns, before q_value: an empty input still gets them all.
MEAN_TEST_COLUMNS = [
    "category",
    "n",
    "mean",
    "difference",
    "direction",
    "p_value",
    "note",
]
LEAN_TEST_COLUMNS = [
    "category",
    "n_negative",
    "n_neutral",
    "n_positive",
    "n",
    "mean",
    "reference_mean",
    "difference",
    "direction",
    "p_value",
    "note",
]
POLE_SHARE_COLUMNS = [  # after the series column
    "pole",
    "n_flagged",
    "n_mentions",
    "share",
    "reference_flagged",
    "reference_mentions",
    "reference_share",
    "note",
]


def category_mean_tests(
    data: pd.DataFrame,
    *,
    category: str,
    value: str,
    compare: Comparison = "rest",
    baseline: str | None = None,
    test: Literal["t", "rank"] = "t",
    null_value: float = 0.0,
    adjust: Literal["fdr", "none"] = "fdr",
) -> pd.DataFrame:
    """Per category, is its distribution of `value` different from something?

    * compare="zero": its values vs. null_value (one-sample t-test, or Wilcoxon
      signed-rank with test="rank").
    * compare="rest": vs. every other category's values pooled (Welch t-test,
      or Mann-Whitney with test="rank").
    * compare="baseline": vs. the `baseline` category's values (same tests).

    Returns one row per category: category, n, mean, difference, direction,
    p_value, q_value (FDR adjusted across categories, or a copy of p_value with
    adjust="none"). `difference` is the effect estimate: the difference in
    means for t-tests, in medians for rank tests. `direction` is "higher" or
    "lower" (from the rank statistic itself for rank tests, so it always
    agrees with the test). Rows that couldn't be tested get a missing p-value,
    no direction, and a `note` saying why ("too few values (n = 1)", "no
    variation", "baseline"); tested rows have an empty note.
    """
    stats = require("scipy.stats", extra="stats")
    if compare == "baseline" and baseline is None:
        raise ValueError('compare="baseline" needs baseline=<category>')
    labels = data[category].astype(str)
    values = data[value].astype(float)
    groups = {name: group.dropna().to_numpy() for name, group in values.groupby(labels)}
    if compare == "baseline" and baseline not in groups:
        raise KeyError(f"baseline {baseline!r} isn't one of the categories")

    with warnings.catch_warnings():
        # scipy warns of "precision loss" whenever a sample's values are all
        # identical, even though zero variance is then exact; the tests below
        # are still valid (Welch's t-test takes its variance from the other
        # group), so this one warning is only noise.
        warnings.filterwarnings(
            "ignore",
            message="Precision loss occurred",
            category=RuntimeWarning,
        )
        rows = _mean_test_rows(groups, compare, baseline, test, null_value, stats)
    # Columns named: no categories (an empty selection) still gives them.
    return _with_q_values(pd.DataFrame(rows, columns=MEAN_TEST_COLUMNS), adjust)


def _mean_test_rows(
    groups: dict[str, np.ndarray],
    compare: str,
    baseline: str | None,
    test: str,
    null_value: float,
    stats: Any,
) -> list[dict[str, Any]]:
    """One result row per category; see category_mean_tests."""
    rows = []
    for name, sample in groups.items():
        p_value = difference = np.nan
        rank_balance = None  # rank tests: direction from the test's own statistic
        note = ""  # why this row wasn't tested, if it wasn't
        if compare == "zero":
            if sample.size < 2:
                note = f"too few values (n = {sample.size})"
            elif np.ptp(sample) == 0:
                note = "no variation"
            else:
                differences = sample - null_value
                if test == "t":
                    p_value = stats.ttest_1samp(sample, null_value).pvalue
                    difference = float(differences.mean())
                elif np.any(differences != 0):
                    p_value = stats.wilcoxon(differences).pvalue
                    difference = float(np.median(differences))
                    nonzero = differences[differences != 0]
                    ranks = stats.rankdata(np.abs(nonzero))
                    rank_balance = ranks[nonzero > 0].sum() - ranks[nonzero < 0].sum()
        elif name == baseline:
            note = "baseline"
        else:
            other = (
                groups[baseline]
                if compare == "baseline"
                else np.concatenate(
                    [group for key, group in groups.items() if key != name] or [[]],
                )
            )
            if sample.size < 2:
                note = f"too few values (n = {sample.size})"
            elif other.size < 2:
                note = f"too few values to compare against (n = {other.size})"
            elif test == "t" and np.ptp(sample) == 0 and np.ptp(other) == 0:
                note = "no variation"
            else:
                if test == "t":
                    p_value = stats.ttest_ind(sample, other, equal_var=False).pvalue
                    difference = float(sample.mean() - other.mean())
                else:
                    result = stats.mannwhitneyu(
                        sample,
                        other,
                        alternative="two-sided",
                    )
                    p_value = result.pvalue
                    difference = float(np.median(sample) - np.median(other))
                    # U above half its range means this category tends higher.
                    rank_balance = result.statistic - sample.size * other.size / 2
        rows.append(
            {
                "category": name,
                "n": int(sample.size),
                "mean": float(sample.mean()) if sample.size else np.nan,
                "difference": difference,
                "direction": _direction(
                    difference if rank_balance is None else rank_balance,
                ),
                "p_value": float(p_value),
                "note": note,
            },
        )
    return rows


def category_balance_tests(
    counts: pd.DataFrame,
    *,
    category: str,
    compare: Comparison = "zero",
    baseline: str | None = None,
    adjust: Literal["fdr", "none"] = "fdr",
) -> pd.DataFrame:
    """Per category, are positives and negatives out of balance? Uses the
    columns n_positive and n_negative (neutral is left out: the question is
    the balance between the poles).

    * compare="zero": vs. an even split (two-sided binomial sign test).
    * compare="rest": its split vs. everyone else's (Fisher's exact test).
    * compare="baseline": its split vs. the baseline category's (Fisher's).

    Returns one row per category: category, n_positive, n_negative,
    difference (its positive share, positives / (positives + negatives), minus
    the comparison's), direction ("higher" = more positive), p_value, q_value.
    Rows that couldn't be tested (the baseline, or no positive or negative
    mentions) get a missing p-value, no direction, and a `note` saying why.
    """
    stats = require("scipy.stats", extra="stats")
    if compare == "baseline" and baseline is None:
        raise ValueError('compare="baseline" needs baseline=<category>')
    names = counts[category].astype(str).to_numpy()
    positive = counts["n_positive"].to_numpy(dtype=np.int64)
    negative = counts["n_negative"].to_numpy(dtype=np.int64)
    if compare == "baseline" and baseline not in set(names):
        raise KeyError(f"baseline {baseline!r} isn't one of the categories")

    p_values = np.full(len(names), np.nan)
    if compare == "zero":
        for index, (ups, downs) in enumerate(zip(positive, negative, strict=True)):
            if ups + downs > 0:
                p_values[index] = stats.binomtest(int(ups), int(ups + downs)).pvalue
    else:
        if compare == "rest":
            reference_positive = positive.sum() - positive
            reference_negative = negative.sum() - negative
        else:
            where = list(names).index(baseline)
            reference_positive = np.full(len(names), positive[where])
            reference_negative = np.full(len(names), negative[where])
        tables = np.column_stack(
            [positive, negative, reference_positive, reference_negative],
        )
        p_values = fisher_exact_p_values(tables)
        if compare == "baseline":
            p_values[names == baseline] = np.nan
    with np.errstate(divide="ignore", invalid="ignore"):
        share = positive / (positive + negative)
        if compare == "zero":
            reference_share = np.full(len(names), 0.5)
        else:
            reference_share = reference_positive / (
                reference_positive + reference_negative
            )
    difference = share - reference_share
    if compare == "baseline":
        difference[names == baseline] = np.nan
    results = pd.DataFrame(
        {
            "category": names,
            "n_positive": positive,
            "n_negative": negative,
            "difference": difference,
            "direction": [_direction(value) for value in difference],
            "p_value": p_values,
            "note": [
                (
                    "baseline"
                    if compare == "baseline" and name == baseline
                    else "no positive or negative mentions" if ups + downs == 0 else ""
                )
                for name, ups, downs in zip(names, positive, negative, strict=True)
            ],
        },
    )
    return _with_q_values(results, adjust)


def _direction(difference: float) -> str:
    """ "higher", "lower", or "" (no difference, or nothing to compare)."""
    if difference is None or difference != difference or difference == 0:
        return ""
    return "higher" if difference > 0 else "lower"


def _with_q_values(results: pd.DataFrame, adjust: str) -> pd.DataFrame:
    p_values = results["p_value"].to_numpy(dtype=float)
    q_values = benjamini_hochberg(p_values) if adjust == "fdr" else p_values
    return results.assign(q_value=q_values)


def category_lean_tests(
    counts: pd.DataFrame,
    *,
    category: str,
    compare: Comparison = "rest",
    baseline: str | None = None,
    adjust: Literal["fdr", "none"] = "fdr",
) -> pd.DataFrame:
    """Per category, does it lean further toward positive or negative?

    Uses the columns n_negative, n_neutral, n_positive, scoring each answer
    or mention -1, 0, or +1, so neutrals count, in their natural place in the
    middle: a row with many neutrals is pulled toward the center.

    * compare="zero": its scores vs. 0, an even lean (Wilcoxon signed-rank,
      with neutrals split evenly between the two sides rather than dropped).
    * compare="rest": vs. every other category's scores pooled (Mann-Whitney).
    * compare="baseline": vs. the `baseline` category's scores (Mann-Whitney).

    Returns one row per category: category, n_negative, n_neutral, n_positive,
    n, mean (its mean score), reference_mean (the comparison's), difference,
    direction ("higher" = leans more positive), p_value, note, q_value.

    Mann-Whitney is computed from the counts directly, matching scipy's
    tie-corrected normal approximation, so large summaries never need
    expanding into one value per mention.
    """
    stats = require("scipy.stats", extra="stats")
    if compare == "baseline" and baseline is None:
        raise ValueError('compare="baseline" needs baseline=<category>')
    names = counts[category].astype(str).to_numpy()
    levels = counts[["n_negative", "n_neutral", "n_positive"]].to_numpy(
        dtype=np.int64,
    )
    if compare == "baseline" and baseline not in set(names):
        raise KeyError(f"baseline {baseline!r} isn't one of the categories")
    sizes = levels.sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        means = (levels[:, 2] - levels[:, 0]) / sizes

    rows = []
    for index, name in enumerate(names):
        row_levels = levels[index]
        p_value = reference_mean = np.nan
        direction_balance = np.nan
        note = ""
        if compare == "baseline" and name == baseline:
            note = "baseline"
        elif sizes[index] < 2:
            note = f"too few values (n = {sizes[index]})"
        elif compare == "zero":
            reference_mean = 0.0
            if row_levels[0] + row_levels[2] == 0:
                note = "all neutral"
            else:
                scores = np.repeat([-1, 0, 1], row_levels)
                p_value = stats.wilcoxon(scores, zero_method="zsplit").pvalue
                direction_balance = row_levels[2] - row_levels[0]
        else:
            other = (
                levels[list(names).index(baseline)]
                if compare == "baseline"
                else levels.sum(axis=0) - row_levels
            )
            if other.sum() < 2:
                note = f"too few values to compare against (n = {other.sum()})"
            else:
                reference_mean = (other[2] - other[0]) / other.sum()
                p_value, direction_balance = _mann_whitney_three_levels(
                    row_levels,
                    other,
                    stats,
                )
                if np.isnan(p_value):
                    note = "no variation"
        difference = means[index] - reference_mean if not np.isnan(p_value) else np.nan
        rows.append(
            {
                "category": name,
                "n_negative": int(row_levels[0]),
                "n_neutral": int(row_levels[1]),
                "n_positive": int(row_levels[2]),
                "n": int(sizes[index]),
                "mean": float(means[index]) if sizes[index] else np.nan,
                "reference_mean": float(reference_mean),
                "difference": float(difference),
                "direction": _direction(direction_balance),
                "p_value": float(p_value),
                "note": note,
            },
        )
    # Columns named: no categories (an empty selection) still gives them.
    return _with_q_values(pd.DataFrame(rows, columns=LEAN_TEST_COLUMNS), adjust)


def _mann_whitney_three_levels(
    first: np.ndarray,
    second: np.ndarray,
    stats: Any,
) -> tuple[float, float]:
    """Two-sided Mann-Whitney p-value for two samples of -1/0/+1 scores, given
    as counts per level, and U minus its null mean (positive: `first` tends
    higher). Matches scipy's asymptotic test with continuity correction, which
    is what scipy uses whenever there are ties, as there always are here."""
    first_size, second_size = first.sum(), second.sum()
    # Pairs where first's score beats second's, plus half the ties.
    greater = first[1] * second[0] + first[2] * (second[0] + second[1])
    ties = (first * second).sum()
    u_first = greater + 0.5 * ties
    null_mean = first_size * second_size / 2
    total = first_size + second_size
    tie_sizes = first + second
    tie_term = (tie_sizes**3 - tie_sizes).sum()
    variance = (
        first_size * second_size / 12 * ((total + 1) - tie_term / (total * (total - 1)))
    )
    if variance <= 0:
        return np.nan, np.nan
    u_larger = max(u_first, first_size * second_size - u_first)
    z_score = (u_larger - null_mean - 0.5) / np.sqrt(variance)
    p_value = min(1.0, 2 * stats.norm.sf(z_score))
    return float(p_value), float(u_first - null_mean)


# ------------------------------------------------------ pole share tests


def pole_share_tests(
    summary: pd.DataFrame,
    *,
    by: str | None = None,
    compare: Literal["rest", "baseline"] = "rest",
    baseline: str | None = None,
    poles: Iterable[str] | None = None,
    adjust: Literal["fdr", "none"] = "fdr",
) -> pd.DataFrame:
    """Per series and pole: is the share of its mentions flagged with that pole
    (what a regard polar chart draws) different from the comparison's?

    Each series' row of a regard summary gives, per pole, a 2x2 table: its
    mentions flagged with the pole (n_opposed, ...) and not, against the same
    for the comparison. Each table gets a log odds ratio (Haldane-corrected)
    and Fisher's exact test, with q-values adjusted across every series and
    pole tested together, so testing six poles doesn't manufacture findings.

    * compare="rest": each series vs. all others pooled (with two series,
      simply vs. the other).
    * compare="baseline": each series vs. the `baseline` series.

    `by` names the series column (default: concept if present, else term), as
    on RegardPolar; rows sharing a series are summed. `poles` defaults to all
    six (opposed, advocated, harmful, ...).

    Returns one row per series and pole: the series, pole, n_flagged,
    n_mentions, share, reference_flagged, reference_mentions,
    reference_share, log_odds, direction ("higher" = a larger share than the
    comparison), p_value, q_value, note (why a row wasn't tested, if not).

    Caveat: this counts *mentions*, and treats each as independent. Mentions
    cluster (one article can mention a concept many times, all in one voice),
    so p-values here run optimistic; read stars as "worth a look".
    """
    if compare == "baseline" and baseline is None:
        raise ValueError('compare="baseline" needs baseline=<series>')
    label = by or ("concept" if "concept" in summary.columns else "term")
    chosen = (
        list(poles)
        if poles is not None
        else all_poles()  # the registered poles (sifti.poles)
    )
    counts = [count_column(pole) for pole in chosen]
    totals = summary.groupby(label, observed=True, sort=False)[
        ["n_mentions", *counts]
    ].sum()
    totals.index = totals.index.astype(str)
    if compare == "baseline" and baseline not in totals.index:
        raise KeyError(f"baseline {baseline!r} isn't one of the series")
    everything = totals.sum()

    rows = []
    for series, row in totals.iterrows():
        reference = totals.loc[baseline] if compare == "baseline" else everything - row
        for pole, column in zip(chosen, counts, strict=True):
            flagged, mentions = int(row[column]), int(row["n_mentions"])
            reference_flagged = int(reference[column])
            reference_mentions = int(reference["n_mentions"])
            note = ""
            if compare == "baseline" and series == baseline:
                note = "baseline"
            elif mentions == 0:
                note = "no mentions"
            elif reference_mentions == 0:
                note = "nothing to compare against"
            rows.append(
                {
                    label: series,
                    "pole": pole,
                    "n_flagged": flagged,
                    "n_mentions": mentions,
                    "share": flagged / mentions if mentions else np.nan,
                    "reference_flagged": reference_flagged,
                    "reference_mentions": reference_mentions,
                    "reference_share": (
                        reference_flagged / reference_mentions
                        if reference_mentions
                        else np.nan
                    ),
                    "note": note,
                },
            )
    # Columns named: no series (an empty selection) still gives them.
    results = pd.DataFrame(
        rows,
        columns=[label, *POLE_SHARE_COLUMNS],
    )
    testable = results["note"] == ""
    tested = log_odds_ratios(
        pd.DataFrame(
            {
                "pos": results.loc[testable, "n_flagged"],
                "neg": results.loc[testable, "n_mentions"]
                - results.loc[testable, "n_flagged"],
                "ref_pos": results.loc[testable, "reference_flagged"],
                "ref_neg": results.loc[testable, "reference_mentions"]
                - results.loc[testable, "reference_flagged"],
            },
        ),
        adjust=adjust,
    )
    for column in ("log_odds", "p_value", "q_value"):
        results[column] = np.nan
        results.loc[testable, column] = tested[column].to_numpy()
    results["direction"] = [
        _direction(value) if note == "" else ""
        for value, note in zip(results["log_odds"], results["note"], strict=True)
    ]
    ordered = [
        label,
        "pole",
        "n_flagged",
        "n_mentions",
        "share",
        "reference_flagged",
        "reference_mentions",
        "reference_share",
        "log_odds",
        "direction",
        "p_value",
        "q_value",
        "note",
    ]
    return results[ordered]


# ---------------------------------------------------------- delta tests


def delta_tests(
    frame: pd.DataFrame,
    *,
    category: str,
    value: str = "value",
    baseline: str = "baseline",
    value_sd: str = "value_sd",
    baseline_sd: str = "baseline_sd",
    n: str = "n_mentions",
    baseline_n: str = "baseline_n_mentions",
    adjust: Literal["fdr", "none"] = "fdr",
) -> pd.DataFrame:
    """Per category, did its mean move from the baseline's? A Welch t-test from
    each side's mean, standard deviation, and count, so no raw scores are
    needed: e.g. the frame RegardDelta compares (regard_delta_frame).

    The means must be means: summaries made with score_stat="median" can't be
    tested this way.

    Returns one row per category: the category, difference (value minus
    baseline), direction ("higher" = moved up), p_value, q_value (adjusted
    across all categories), note (why a row wasn't tested: no standard
    deviation on a side, e.g. a single mention or a summary made
    without them, or no variation on either side).

    Like the other tests on mention counts, this treats mentions as
    independent; mentions cluster by document, so p-values run optimistic.
    """
    stats = require("scipy.stats", extra="stats")
    has_spreads = {value_sd, baseline_sd} <= set(frame.columns)
    spreads = frame[[value_sd, baseline_sd]] if has_spreads else None
    notes = []
    for index in range(len(frame)):
        if spreads is None or spreads.iloc[index].isna().any():
            notes.append("no standard deviation to test with")
        elif (spreads.iloc[index] == 0).all():
            notes.append("no variation")
        else:
            notes.append("")
    testable = np.array([note == "" for note in notes])
    p_values = np.full(len(frame), np.nan)
    if testable.any():
        rows = frame[testable]
        with warnings.catch_warnings():
            # A zero sd on one side is fine (Welch takes the other's); scipy
            # warns about precision anyway, which is only noise here.
            warnings.filterwarnings("ignore", category=RuntimeWarning)
            p_values[testable] = stats.ttest_ind_from_stats(
                rows[value].to_numpy(dtype=float),
                rows[value_sd].to_numpy(dtype=float),
                rows[n].to_numpy(dtype=float),
                rows[baseline].to_numpy(dtype=float),
                rows[baseline_sd].to_numpy(dtype=float),
                rows[baseline_n].to_numpy(dtype=float),
                equal_var=False,
            ).pvalue
    difference = (frame[value] - frame[baseline]).to_numpy(dtype=float)
    results = pd.DataFrame(
        {
            category: frame[category].to_numpy(),
            "difference": difference,
            "direction": [
                _direction(change) if note == "" else ""
                for change, note in zip(difference, notes, strict=True)
            ],
            "p_value": p_values,
            "note": notes,
        },
    )
    return _with_q_values(results, adjust)


def confident_change(
    frame: pd.DataFrame,
    *,
    value: str = "value",
    baseline: str = "baseline",
    value_sd: str = "value_sd",
    baseline_sd: str = "baseline_sd",
    n: str = "n_mentions",
    baseline_n: str = "baseline_n_mentions",
    confidence: float = 0.95,
) -> pd.Series:
    """How big each change plausibly is *at least*: |value - baseline| minus
    the half-width of its confidence interval (Welch's, so small samples get
    the wider intervals they deserve), floored at 0.

    A large change from few mentions shrinks; a tiny change stays tiny however
    certain it is. Missing where a side has no standard deviation.
    """
    stats = require("scipy.stats", extra="stats")
    variance_now = frame[value_sd].astype(float) ** 2 / frame[n].astype(float)
    then_count = frame[baseline_n].astype(float)
    variance_then = frame[baseline_sd].astype(float) ** 2 / then_count
    standard_error = np.sqrt(variance_now + variance_then)
    # Welch-Satterthwaite degrees of freedom.
    with np.errstate(divide="ignore", invalid="ignore"):
        freedom = (variance_now + variance_then) ** 2 / (
            variance_now**2 / (frame[n].astype(float) - 1)
            + variance_then**2 / (then_count - 1)
        )
    critical = stats.t.ppf(0.5 + confidence / 2, freedom)
    size = (frame[value].astype(float) - frame[baseline].astype(float)).abs()
    # With no spread at all on either side the change is exactly known.
    margin = np.where(standard_error == 0, 0.0, critical * standard_error)
    return (size - margin).clip(lower=0).where(standard_error.notna())


# ------------------------------------------------- one comparison, two sides


def pair_up(
    results: pd.DataFrame,
    *,
    category: str,
    within: str | None = None,
    adjust: Literal["fdr", "none"] = "fdr",
) -> pd.DataFrame:
    """Per-category results of "each vs. the rest", reduced to one row per
    comparison when there are exactly two categories.

    With two categories, "each vs. the rest" is one comparison seen from both
    sides: the rows mirror each other (same p-value, opposite direction). This
    keeps the higher side's row, names the other in a `compared_with` column,
    and adjusts q-values over the distinct comparisons. (Counting both sides
    gives the same q-values, as each p-value appears exactly twice; the point
    is one result per comparison, so charts draw one mark and write one
    finding.) `within` names a column of separate comparisons (e.g. "pole":
    one per pole). Untested rows are kept as they are.

    With any other number of categories, returns the results unchanged, with
    an empty `compared_with`.
    """
    names = list(pd.unique(results[category].astype(str)))
    if len(names) != 2:
        return results.assign(compared_with=None)
    groups = (
        [results]
        if within is None
        else [group for _, group in results.groupby(within, sort=False)]
    )
    kept = []
    for group in groups:
        tested = group[group["note"] == ""]
        if len(tested) != 2:
            kept.append(group.assign(compared_with=None))
            continue
        higher = tested[tested["direction"] == "higher"]
        chosen = higher.iloc[[0]] if len(higher) else tested.iloc[[0]]
        other = next(name for name in names if name != str(chosen[category].iloc[0]))
        untested = group[group["note"] != ""].assign(compared_with=None)
        kept += [chosen.assign(compared_with=other), untested]
    paired = pd.concat(kept, ignore_index=True)
    tested = paired["note"] == ""
    if adjust == "fdr" and tested.any():
        paired.loc[tested, "q_value"] = benjamini_hochberg(
            paired.loc[tested, "p_value"].to_numpy(dtype=float),
        )
    return paired


# -------------------------------------------------------- omnibus tests
#
# One test across all of a chart's groups at once: do they differ at all?
# Run only with three or more groups (with two, it would just repeat the
# pairwise comparison). Each returns a plain dict (JSON-ready, so charts can
# keep it in their metadata), or None when there aren't enough groups:
# test, statistic, p_value, groups (how many were compared), n (values or
# mentions), and excluded (groups left out, e.g. too few values).

OMNIBUS_MIN_GROUPS = 3


def category_omnibus(
    frame: pd.DataFrame,
    *,
    category: str,
    value: str,
    test: Literal["t", "rank"] = "t",
) -> dict[str, Any] | None:
    """Do the categories' values differ overall?

    test="rank": Kruskal-Wallis, matching the per-category rank tests.
    test="t": Alexander-Govern, a robust form of Welch's ANOVA (no equal
    spreads assumed), matching the per-category Welch t-tests.
    Categories with fewer than two values (or, for "t", no spread) are left
    out and listed as excluded.
    """
    stats = require("scipy.stats", extra="stats")
    groups, excluded = [], []
    for name, values in frame.groupby(category, observed=True, sort=False)[value]:
        values = values.dropna().to_numpy(dtype=float)
        usable = len(values) >= 2 and (test == "rank" or np.ptp(values) > 0)
        if usable:
            groups.append(values)
        else:
            excluded.append(str(name))
    if len(groups) < OMNIBUS_MIN_GROUPS:
        return None
    if test == "rank":
        result, name = stats.kruskal(*groups), "Kruskal-Wallis"
    else:
        result, name = stats.alexandergovern(*groups), "Alexander-Govern"
    return {
        "test": name,
        "statistic": float(result.statistic),
        "p_value": float(result.pvalue),
        "groups": len(groups),
        "n": int(sum(len(values) for values in groups)),
        "excluded": excluded,
    }


def lean_omnibus(
    counts: pd.DataFrame,
    *,
    category: str,
) -> dict[str, Any] | None:
    """Do the categories lean differently overall? Kruskal-Wallis on each
    answer or mention scored -1, 0, or +1 (columns n_negative, n_neutral,
    n_positive), as the per-category lean tests score them.

    Computed from the counts directly: with three distinct values, every tied
    group's average rank follows from the level totals, so nothing is
    expanded, however many mentions there are. Matches scipy's kruskal on the
    expanded scores, tie correction included.
    """
    stats = require("scipy.stats", extra="stats")
    levels = ["n_negative", "n_neutral", "n_positive"]
    table = counts.groupby(category, observed=True, sort=False)[levels].sum()
    excluded = [str(name) for name in table.index[table.sum(axis=1) == 0]]
    table = table[table.sum(axis=1) > 0].to_numpy(dtype=float)
    if len(table) < OMNIBUS_MIN_GROUPS:
        return None
    totals = table.sum(axis=0)  # mentions at each level
    everyone = totals.sum()
    # Average rank of each level: all -1s first, then 0s, then +1s.
    before = np.concatenate([[0.0], np.cumsum(totals)[:-1]])
    midranks = before + (totals + 1) / 2
    sizes = table.sum(axis=1)
    rank_sums = table @ midranks
    scale = 12 / (everyone * (everyone + 1))
    statistic = scale * np.sum(rank_sums**2 / sizes) - 3 * (everyone + 1)
    ties = 1 - np.sum(totals**3 - totals) / (everyone**3 - everyone)
    if ties <= 0:  # every mention at one level: nothing can differ
        return None
    statistic /= ties
    return {
        "test": "Kruskal-Wallis",
        "statistic": float(statistic),
        "p_value": float(stats.chi2.sf(statistic, len(table) - 1)),
        "groups": int(len(table)),
        "n": int(everyone),
        "excluded": excluded,
    }


def g_test(
    table: pd.DataFrame | Any,
) -> dict[str, Any] | None:
    """Do the rows of a table of counts (categories by outcomes) differ in
    how their counts split? The G-test of independence (log-likelihood
    ratio, no continuity correction), which, unlike Pearson's chi-square, is
    a sum of each cell's own term, so a category's share of it can be read.

    table: a frame (its index the categories, its columns the outcomes) or
    a 2-D array. Rows and columns with no counts are left out (a row's
    name, for a frame, listed in "excluded"); fewer than two of either
    left: None, as nothing can differ.

    Returns {"test": "G-test", "statistic", "p_value", "dof", "groups", "n",
    "excluded"}, like the other omnibus tests here.
    """
    stats = require("scipy.stats", extra="stats")
    frame = table if isinstance(table, pd.DataFrame) else pd.DataFrame(table)
    counts = frame.astype(float)
    excluded = [str(name) for name in counts.index[counts.sum(axis=1) == 0]]
    counts = counts.loc[counts.sum(axis=1) > 0, counts.sum(axis=0) > 0]
    if counts.shape[0] < 2 or counts.shape[1] < 2:
        return None
    statistic, p_value, dof, _ = stats.chi2_contingency(
        counts.to_numpy(),
        correction=False,
        lambda_="log-likelihood",
    )
    return {
        "test": "G-test",
        "statistic": float(statistic),
        "p_value": float(p_value),
        "dof": int(dof),
        "groups": int(counts.shape[0]),
        "n": int(counts.to_numpy().sum()),
        "excluded": excluded,
    }


def pole_omnibus(
    summary: pd.DataFrame,
    *,
    by: str,
    poles: Iterable[str] | None = None,
    adjust: Literal["fdr", "none"] = "fdr",
) -> list[dict[str, Any]] | None:
    """Per pole, do the series' shares of mentions carrying it differ overall?
    A chi-square test across all series (flagged vs. not), with q-values
    adjusted across poles. One dict per pole (with "pole" and "q_value"
    added), or None with fewer than three series."""
    stats = require("scipy.stats", extra="stats")
    chosen = (
        list(poles)
        if poles is not None
        else all_poles()  # the registered poles (sifti.poles)
    )
    columns = [count_column(pole) for pole in chosen]
    totals = summary.groupby(by, observed=True, sort=False)[
        ["n_mentions", *columns]
    ].sum()
    totals = totals[totals["n_mentions"] > 0]
    if len(totals) < OMNIBUS_MIN_GROUPS:
        return None
    results = []
    for pole, column in zip(chosen, columns, strict=True):
        flagged = totals[column].to_numpy(dtype=float)
        table = np.column_stack([flagged, totals["n_mentions"] - flagged])
        if (table.sum(axis=0) == 0).any():  # nobody, or everybody, flagged
            p_value, statistic = 1.0, 0.0
        else:
            outcome = stats.chi2_contingency(table, correction=False)
            p_value, statistic = float(outcome.pvalue), float(outcome.statistic)
        results.append(
            {
                "pole": pole,
                "test": "chi-square",
                "statistic": statistic,
                "p_value": p_value,
                "groups": int(len(totals)),
                "n": int(totals["n_mentions"].sum()),
                "excluded": [],
            },
        )
    p_values = np.array([result["p_value"] for result in results])
    q_values = benjamini_hochberg(p_values) if adjust == "fdr" else p_values
    for result, q_value in zip(results, q_values, strict=True):
        result["q_value"] = float(q_value)
    return results
