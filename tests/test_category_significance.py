"""Per-category significance tests and the stars charts show for them."""

import numpy as np
import pandas as pd
import pytest

stats = pytest.importorskip("scipy.stats")

from sifti.stats import category_balance_tests, category_mean_tests

rng = np.random.default_rng(3)

SCORES = pd.DataFrame(
    {
        "outlet": ["rt"] * 40 + ["bbc"] * 40 + ["dw"] * 40,
        "score": np.concatenate(
            [
                rng.normal(-0.4, 0.2, 40),  # clearly negative
                rng.normal(0.0, 0.2, 40),  # neutral
                rng.normal(0.05, 0.2, 40),  # about neutral
            ],
        ),
    },
)


def by_outlet(results):
    return results.set_index("category")


def mean_tests(**options):
    return by_outlet(
        category_mean_tests(SCORES, category="outlet", value="score", **options),
    )


def test_zero_comparison_matches_one_sample_tests():
    results = mean_tests(compare="zero")
    rt = SCORES.loc[SCORES["outlet"] == "rt", "score"]
    expected = stats.ttest_1samp(rt, 0).pvalue
    assert results.loc["rt", "p_value"] == pytest.approx(expected)
    ranked = mean_tests(compare="zero", test="rank")
    assert ranked.loc["rt", "p_value"] == pytest.approx(stats.wilcoxon(rt).pvalue)


def test_rest_comparison_pools_every_other_category():
    results = mean_tests()
    rt = SCORES.loc[SCORES["outlet"] == "rt", "score"]
    others = SCORES.loc[SCORES["outlet"] != "rt", "score"]
    expected = stats.ttest_ind(rt, others, equal_var=False).pvalue
    assert results.loc["rt", "p_value"] == pytest.approx(expected)
    assert results.loc["rt", "q_value"] >= results.loc["rt", "p_value"]  # adjusted


def test_baseline_comparison_and_its_requirements():
    results = mean_tests(compare="baseline", baseline="bbc")
    assert np.isnan(results.loc["bbc", "p_value"])  # nothing to compare itself to
    assert results.loc["rt", "p_value"] < 0.001
    with pytest.raises(ValueError, match="needs baseline"):
        mean_tests(compare="baseline")
    with pytest.raises(KeyError, match="isn't one of the categories"):
        mean_tests(compare="baseline", baseline="cnn")


COUNTS = pd.DataFrame(
    {
        "concept": ["russia", "ukraine", "nato"],
        "n_negative": [80, 20, 30],
        "n_neutral": [50, 50, 50],
        "n_positive": [20, 80, 30],
    },
)


def test_directions_follow_the_difference_and_the_rank_statistic():
    for test in ("t", "rank"):
        for compare in ("zero", "rest"):
            results = mean_tests(compare=compare, test=test)
            assert results.loc["rt", "direction"] == "lower", (test, compare)
            assert results.loc["rt", "difference"] < 0
    balance = by_outlet(category_balance_tests(COUNTS, category="concept"))
    assert balance.loc["ukraine", "direction"] == "higher"  # 80% positive
    assert balance.loc["russia", "difference"] == pytest.approx(0.2 - 0.5)
    assert balance.loc["nato", "direction"] == ""  # exactly even


def test_balance_against_an_even_split_is_a_sign_test():
    results = by_outlet(category_balance_tests(COUNTS, category="concept"))
    assert results.loc["russia", "p_value"] == pytest.approx(
        stats.binomtest(20, 100).pvalue,
    )
    assert results.loc["nato", "p_value"] == pytest.approx(1.0)  # 30 vs 30


def test_balance_against_the_rest_is_fishers_exact_test():
    results = by_outlet(
        category_balance_tests(COUNTS, category="concept", compare="rest"),
    )
    expected = stats.fisher_exact([[20, 80], [80 + 30, 20 + 30]]).pvalue
    assert results.loc["russia", "p_value"] == pytest.approx(expected, rel=1e-6)


plotly = pytest.importorskip("plotly")

from sifti.significance import significance_marks, with_stars


def test_marks_from_comparisons_or_your_own_p_values():
    def run(compare, baseline):
        return category_balance_tests(
            COUNTS,
            category="concept",
            compare=compare,
            baseline=baseline,
        )

    marks = significance_marks("zero", run_tests=run)
    assert (marks["russia"].stars, marks["russia"].direction) == ("***", "lower")
    assert marks["russia"].level == 3 and marks["nato"].level == 0
    hover = marks["russia"].hover("zero").split("<br>")
    assert "lower than zero" in hover and "••• = q < 0.001" in hover  # with a key
    own_p_values = {"russia": 0.02, "Others": 0.0001}
    own = significance_marks(
        own_p_values,
        run_tests=run,
        untested={"Others": "pooled categories aren't tested"},
    )
    assert (own["russia"].stars, own["russia"].direction) == ("*", "")  # no arrow
    assert not own["Others"].tested  # its p-value is overridden: never marked
    # A frame with a direction column (your own tests) gets arrows too.
    frame = pd.DataFrame(
        {"category": ["ukraine"], "p_value": [0.001], "direction": ["higher"]},
    )
    from_frame = significance_marks(frame, run_tests=run, stars_by="p")
    assert (from_frame["ukraine"].direction, from_frame["ukraine"].level) == (
        "higher",
        2,
    )
    assert "•• = p < 0.01" in from_frame["ukraine"].hover(None).split("<br>")
    assert significance_marks(None, run_tests=run) == {}
    with pytest.raises(ValueError, match="significance must be"):
        significance_marks("everything", run_tests=run)
    assert with_stars("russia", "**") == "russia **"
    assert with_stars("nato", "") == "nato"


def test_untested_rows_say_why():
    data = pd.DataFrame(
        {
            "outlet": ["rt", "rt", "rt", "bbc", "tass", "tass"],
            "score": [-0.5, -0.4, -0.6, 0.1, 0.2, 0.2],
        },
    )
    results = by_outlet(category_mean_tests(data, category="outlet", value="score"))
    assert results.loc["bbc", "note"] == "too few values (n = 1)"
    assert np.isnan(results.loc["bbc", "p_value"])
    assert results.loc["rt", "note"] == ""  # tested
    against_zero = by_outlet(
        category_mean_tests(data, category="outlet", value="score", compare="zero"),
    )
    assert against_zero.loc["tass", "note"] == "no variation"
    with_baseline = by_outlet(
        category_mean_tests(
            data,
            category="outlet",
            value="score",
            compare="baseline",
            baseline="rt",
        ),
    )
    assert with_baseline.loc["rt", "note"] == "baseline"
    silent = COUNTS.assign(n_negative=[80, 20, 0], n_positive=[20, 80, 0])
    balance = by_outlet(category_balance_tests(silent, category="concept"))
    assert balance.loc["nato", "note"] == "no positive or negative mentions"


class RecordingFigure:
    """Stands in for a plotly figure, recording what gets drawn on it."""

    def __init__(self):
        self.shapes, self.annotations = [], []

    def add_shape(self, **options):
        self.shapes.append(options)

    def add_annotation(self, **options):
        self.annotations.append(options)


def draw(mark, **options):
    from sifti.basic import draw_significance
    from sifti.theme import Theme

    figure = RecordingFigure()
    drawn = draw_significance(
        figure,
        mark,
        x="russia",
        y=0,
        xref="x",
        yref="paper",
        theme=Theme(),
        compared_with="the rest",
        **options,
    )
    return drawn, figure


def test_significant_results_get_the_glyph_with_hover():
    from sifti.glyphs import glyph_path
    from sifti.significance import Mark

    significant = Mark("***", direction="lower", p_value=0.0001, q_value=0.0004)
    drawn, figure = draw(significant, dy=-8)
    (shape,) = figure.shapes
    assert drawn and shape["path"] == glyph_path(3, "lower", dy=-8)
    assert shape["fillrule"] == "evenodd"  # the dots are holes
    (hover,) = figure.annotations
    assert "lower than the rest" in hover["hovertext"]
    # Without direction, the dots alone.
    _, plain = draw(significant, show_direction=False)
    assert plain.shapes[0]["path"] == glyph_path(3, None)


def test_placeholders_tell_untested_from_baseline():
    from sifti.significance import Mark
    from sifti.theme import Theme

    untested = Mark("", note="too few values (n = 1)")
    baseline = Mark("", note="baseline")
    quiet = Mark("", p_value=0.4, q_value=0.6)  # tested, not significant
    assert (untested.placeholder(), baseline.placeholder()) == ("–", "ref")
    assert untested.placeholder_hover() == "not tested: too few values (n = 1)"
    assert "reference" in baseline.placeholder_hover()
    drawn, figure = draw(untested)
    (placeholder,) = figure.annotations
    assert drawn and not figure.shapes
    assert placeholder["text"] == "–"
    assert placeholder["font"]["color"] == Theme().app.muted_text
    hidden, nothing_drawn = draw(untested, show_untested=False)
    assert not hidden and not nothing_drawn.annotations
    nothing, empty = draw(quiet)
    assert not nothing and not empty.shapes and not empty.annotations


LEAN_COUNTS = pd.DataFrame(
    {
        "concept": ["russia", "ukraine", "nato", "eu"],
        "n_negative": [80, 20, 0, 30],
        "n_neutral": [50, 50, 120, 40],
        "n_positive": [20, 80, 0, 30],
    },
)


def expanded(row):
    """One -1/0/+1 score per answer, as the lean test treats the counts."""
    levels = [row["n_negative"], row["n_neutral"], row["n_positive"]]
    return np.repeat([-1, 0, 1], levels)


def test_lean_against_the_rest_matches_mann_whitney_on_expanded_scores():
    from sifti.stats import category_lean_tests

    results = by_outlet(category_lean_tests(LEAN_COUNTS, category="concept"))
    rows = LEAN_COUNTS.set_index("concept")
    russia = expanded(rows.loc["russia"])
    others = np.concatenate(
        [expanded(rows.loc[name]) for name in ("ukraine", "nato", "eu")],
    )
    expected = stats.mannwhitneyu(russia, others).pvalue
    assert results.loc["russia", "p_value"] == pytest.approx(expected, rel=1e-9)
    assert results.loc["russia", "direction"] == "lower"
    assert results.loc["russia", "mean"] == pytest.approx((20 - 80) / 150)


def test_lean_against_zero_counts_neutrals_rather_than_dropping_them():
    from sifti.stats import category_lean_tests

    results = by_outlet(
        category_lean_tests(LEAN_COUNTS, category="concept", compare="zero"),
    )
    expected = stats.wilcoxon(
        expanded(LEAN_COUNTS.set_index("concept").loc["ukraine"]),
        zero_method="zsplit",
    ).pvalue
    assert results.loc["ukraine", "p_value"] == pytest.approx(expected)
    assert results.loc["ukraine", "direction"] == "higher"
    assert results.loc["nato", "note"] == "all neutral"  # nothing to lean with


def test_neutral_heavy_rows_are_pulled_toward_the_middle():
    from sifti.stats import category_lean_tests

    # Same 3:1 positive-to-negative split, but one row is mostly neutral: the
    # balance test (neutrals ignored) can't tell them apart; the lean can.
    counts = pd.DataFrame(
        {
            "concept": ["committed", "lukewarm", "others"],
            "n_negative": [25, 25, 100],
            "n_neutral": [0, 400, 100],
            "n_positive": [75, 75, 100],
        },
    )
    lean = by_outlet(category_lean_tests(counts, category="concept"))
    assert lean.loc["committed", "mean"] > lean.loc["lukewarm", "mean"]
    balance = by_outlet(category_balance_tests(counts, category="concept"))
    assert balance.loc["committed", "difference"] == pytest.approx(
        balance.loc["lukewarm", "difference"],
        abs=0.05,
    )


def test_two_categories_against_the_rest_get_one_mark_naming_the_other():
    from sifti.significance import Mark

    two = SCORES[SCORES["outlet"].isin(["rt", "bbc"])]
    marks = significance_marks(
        "rest",
        run_tests=lambda compare, base: category_mean_tests(
            two,
            category="outlet",
            value="score",
            compare=compare,
        ),
    )
    (only,) = [name for name, mark in marks.items() if mark.level]
    assert only == "bbc" and marks["bbc"].compared_with == "rt"
    hover = marks["bbc"].hover("the rest").split("<br>")
    assert hover[0] == "bbc is higher"  # one comparison: which one is higher
    unpaired = Mark("**", direction="higher", p_value=0.002, q_value=0.004)
    assert unpaired.hover("the rest").split("<br>")[0] == "higher than the rest"
    assert "rt" not in marks  # its mirror image isn't marked again
