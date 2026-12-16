"""Log-odds ratios, Fisher p-values, and Benjamini-Hochberg q-values."""

import math

import numpy as np
import pandas as pd
import pytest

from sifti.stats import (
    benjamini_hochberg,
    fisher_exact_p_values,
    log_odds_ratios,
    significance_stars,
)

stats = pytest.importorskip("scipy.stats")

TABLES = pd.DataFrame(
    {
        "label": ["even", "one-sided", "rare"],
        "pos": [10, 3, 1],
        "neg": [20, 0, 50],
        "ref_pos": [10, 10, 1],
        "ref_neg": [20, 20, 50],
    },
)


def test_log_odds_use_corrected_counts_but_p_values_use_raw_counts():
    scored = log_odds_ratios(TABLES, adjust="none").set_index("label")
    # Haldane: (3.5 * 20.5) / (0.5 * 10.5), finite despite the zero cell.
    assert scored.loc["one-sided", "log_odds"] == pytest.approx(
        math.log((3.5 * 20.5) / (0.5 * 10.5)),
    )
    raw_p = stats.fisher_exact([[3, 0], [10, 20]]).pvalue
    assert scored.loc["one-sided", "p_value"] == pytest.approx(raw_p)
    assert scored.loc["even", "log_odds"] == pytest.approx(0.0)


def test_zero_cells_without_correction_are_missing_not_zero():
    scored = log_odds_ratios(TABLES, correction="none").set_index("label")
    assert np.isnan(scored.loc["one-sided", "log_odds"])  # not silently 0
    zeros_only = log_odds_ratios(TABLES, correction="zeros").set_index("label")
    assert zeros_only.loc["even", "log_odds"] == pytest.approx(0.0)  # untouched
    assert np.isfinite(zeros_only.loc["one-sided", "log_odds"])


def test_input_is_never_modified():
    before = TABLES.copy()
    log_odds_ratios(TABLES)
    log_odds_ratios(TABLES)
    pd.testing.assert_frame_equal(TABLES, before)


def test_counts_must_be_whole_numbers():
    with pytest.raises(ValueError, match="whole-number counts"):
        log_odds_ratios(TABLES.assign(pos=[10.5, 3, 1]))


def test_benjamini_hochberg_matches_a_worked_example():
    # Sorted: .005 .01 .03 .04 -> scaled by 4/rank: .02 .02 .04 .04
    q_values = benjamini_hochberg(np.array([0.01, 0.04, 0.03, 0.005]))
    assert list(q_values) == pytest.approx([0.02, 0.04, 0.04, 0.02])
    with_missing = benjamini_hochberg(np.array([0.01, np.nan]))
    assert with_missing[0] == pytest.approx(0.01) and np.isnan(with_missing[1])


def test_many_null_tests_mostly_fail_fdr_but_pass_raw_p():
    # 1,000 tests with uniform (null) p-values: ~10 pass p < 0.01 by chance,
    # but essentially none survive the false-discovery-rate adjustment.
    p_values = (np.arange(1000) + 0.5) / 1000
    assert (p_values < 0.01).sum() == 10
    assert (benjamini_hochberg(p_values) < 0.01).sum() == 0


def test_stars():
    assert [significance_stars(p) for p in (0.0005, 0.005, 0.03, 0.2)] == [
        "***",
        "**",
        "*",
        "",
    ]


def test_vectorized_fisher_matches_scipy_on_varied_tables():
    rng = np.random.default_rng(7)
    random_tables = rng.integers(0, 60, size=(300, 4))
    special_tables = np.array(
        [
            [0, 0, 0, 0],  # empty margins: nothing to test
            [5, 5, 5, 5],  # exact tie with its mirror image
            [0, 10, 10, 0],  # as extreme as possible
            [3, 0, 10, 20],  # zero cell
            [57_353, 442_647, 41_210, 458_790],  # very common term, big corpora
        ],
    )
    tables = np.vstack([random_tables, special_tables])
    fast = fisher_exact_p_values(tables)
    expected = np.array(
        [
            stats.fisher_exact([[row[0], row[1]], [row[2], row[3]]]).pvalue
            for row in tables
        ],
    )
    meaningful = expected > 1e-12  # below that, both are effectively zero
    assert np.allclose(fast[meaningful], expected[meaningful], rtol=1e-6)
    assert ((fast < 0.01) == (expected < 0.01)).all()


def test_delta_tests_match_welch_on_the_raw_scores():
    stats = pytest.importorskip("scipy.stats")
    from sifti.stats import delta_tests

    rng = np.random.default_rng(2)
    now, then = rng.normal(0.25, 0.3, 80), rng.normal(0.1, 0.25, 60)
    frame = pd.DataFrame(
        {
            "concept": ["nato", "single", "flat"],
            "value": [now.mean(), 0.3, 0.2],
            "baseline": [then.mean(), 0.1, 0.2],
            "value_sd": [now.std(ddof=1), np.nan, 0.0],  # one mention; no spread
            "baseline_sd": [then.std(ddof=1), 0.2, 0.0],
            "n_mentions": [80, 1, 10],
            "baseline_n_mentions": [60, 40, 10],
        },
    )
    results = delta_tests(frame, category="concept", adjust="none").set_index(
        "concept",
    )
    expected = stats.ttest_ind(now, then, equal_var=False).pvalue
    assert results.loc["nato", "p_value"] == pytest.approx(expected)
    assert results.loc["nato", "direction"] == "higher"
    assert results.loc["single", "note"] == "no standard deviation to test with"
    assert results.loc["flat", "note"] == "no variation"
    assert results.loc[["single", "flat"], "p_value"].isna().all()


def test_confident_change_is_the_near_edge_of_welchs_interval():
    stats = pytest.importorskip("scipy.stats")
    from sifti.stats import confident_change

    rng = np.random.default_rng(3)
    now, then = rng.normal(0.3, 0.3, 40), rng.normal(0.1, 0.3, 30)
    frame = pd.DataFrame(
        {
            "value": [now.mean(), 0.45, 0.2],
            "baseline": [then.mean(), 0.0, 0.1],
            "value_sd": [now.std(ddof=1), 0.35, np.nan],
            "baseline_sd": [then.std(ddof=1), 0.35, 0.2],
            "n_mentions": [40, 6, 1],
            "baseline_n_mentions": [30, 6, 10],
        },
    )
    sizes = confident_change(frame)
    interval = stats.ttest_ind(now, then, equal_var=False).confidence_interval(0.95)
    assert sizes.iloc[0] == pytest.approx(interval.low)
    assert sizes.iloc[1] == 0  # a big swing from 6 mentions: plausibly no change
    assert np.isnan(sizes.iloc[2])  # no standard deviation on one side


def test_three_or_more_categories_are_left_as_they_are():
    from sifti.stats import pair_up

    results = pd.DataFrame(
        {
            "category": ["rt", "bbc", "dw"],
            "direction": ["lower", "higher", "higher"],
            "p_value": [0.001, 0.01, 0.03],
            "q_value": [0.003, 0.015, 0.03],
            "note": ["", "", ""],
        },
    )
    unchanged = pair_up(results, category="category")
    assert len(unchanged) == 3 and unchanged["compared_with"].isna().all()


def test_category_omnibus_matches_scipy_and_needs_three_groups():
    stats = pytest.importorskip("scipy.stats")
    from sifti.stats import category_omnibus

    rng = np.random.default_rng(4)
    groups = {"rt": rng.normal(-0.3, 0.3, 40), "bbc": rng.normal(0.1, 0.2, 35)}
    groups["dw"] = rng.normal(0.0, 0.5, 30)
    frame = pd.DataFrame(
        {
            "outlet": np.repeat(list(groups) + ["solo"], [40, 35, 30, 1]),
            "score": np.concatenate([*groups.values(), [0.9]]),
        },
    )
    ranked = category_omnibus(frame, category="outlet", value="score", test="rank")
    assert ranked["p_value"] == pytest.approx(stats.kruskal(*groups.values()).pvalue)
    assert ranked["excluded"] == ["solo"] and ranked["groups"] == 3  # one value
    robust = category_omnibus(frame, category="outlet", value="score", test="t")
    expected = stats.alexandergovern(*groups.values()).pvalue
    assert robust["p_value"] == pytest.approx(expected)
    two = frame[frame["outlet"].isin(["rt", "bbc"])]
    assert category_omnibus(two, category="outlet", value="score") is None


def test_lean_omnibus_from_counts_matches_kruskal_on_expanded_scores():
    stats = pytest.importorskip("scipy.stats")
    from sifti.stats import lean_omnibus

    levels = np.array([[40, 30, 10], [12, 50, 30], [20, 25, 22]])
    counts = pd.DataFrame(
        {
            "outlet": ["rt", "bbc", "dw", "cnn"],
            "n_negative": [*levels[:, 0], 0],
            "n_neutral": [*levels[:, 1], 0],
            "n_positive": [*levels[:, 2], 0],
        },
    )
    ours = lean_omnibus(counts, category="outlet")
    expanded = [np.repeat([-1, 0, 1], row) for row in levels]
    reference = stats.kruskal(*expanded)
    assert ours["statistic"] == pytest.approx(reference.statistic)
    assert ours["p_value"] == pytest.approx(reference.pvalue)
    assert ours["excluded"] == ["cnn"]  # no answers at all
    assert lean_omnibus(counts.iloc[:2], category="outlet") is None


def test_the_g_test_sums_each_cells_log_likelihood_term():
    from sifti.stats import g_test

    table = pd.DataFrame(
        [[10, 5, 85], [30, 2, 68], [0, 0, 0]],
        index=["GB", "RU", "FR"],
        columns=["agree", "disagree", "not_found"],
    )
    result = g_test(table)
    # By hand: G = 2 Σ O ln(O / E), over the two countries with counts.
    observed = table.loc[["GB", "RU"]].to_numpy(dtype=float)
    expected = observed.sum(axis=1, keepdims=True) * observed.sum(axis=0) / 200
    by_hand = 2 * float(np.sum(observed * np.log(observed / expected)))
    assert result["statistic"] == pytest.approx(by_hand)
    assert result["p_value"] == pytest.approx(stats.chi2.sf(by_hand, 2))
    assert (result["test"], result["dof"], result["groups"], result["n"]) == (
        "G-test",
        2,
        2,
        200,
    )
    assert result["excluded"] == ["FR"]  # no counts: left out, and named


def test_the_g_test_needs_two_rows_and_two_columns_with_counts():
    from sifti.stats import g_test

    assert g_test([[3, 4, 5]]) is None  # one category: nothing to compare
    assert g_test([[3, 0], [4, 0]]) is None  # one outcome only
    result = g_test(np.array([[3, 0, 9], [8, 0, 1]]))  # an empty column dropped
    assert result["dof"] == 1
