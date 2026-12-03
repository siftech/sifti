"""Findings: sentences, anchors, and collection (no drawing)."""

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("scipy")

pytest.importorskip("plotly")  # sifti's charts need plotly

from sifti.findings import (
    box_findings,
    chart_anchor,
    claim_anchor,
    claim_chart_order,
    collect_findings,
    diverging_findings,
    log_odds_findings,
    record_findings,
)
from sifti.significance import significance_marks
from sifti.stats import category_mean_tests, log_odds_ratios

rng = np.random.default_rng(3)

SCORES = pd.DataFrame(
    {
        "outlet": ["rt"] * 40 + ["bbc"] * 40 + ["dw"] * 40,
        "score": np.concatenate(
            [rng.normal(-0.4, 0.2, 40), rng.normal(0, 0.2, 40), rng.normal(0, 0.2, 40)],
        ),
    },
)


def mean_marks(compare, test="t"):
    return significance_marks(
        compare,
        run_tests=lambda comparison, base: category_mean_tests(
            SCORES,
            category="outlet",
            value="score",
            compare=comparison,
            test=test,
        ),
    )


def rest_findings():
    return box_findings(
        mean_marks("rest"),
        measure="score",
        comparison="the rest",
        compare="rest",
        test="t",
    )


def test_box_findings_read_as_complete_sentences():
    findings = {finding.category: finding for finding in rest_findings()}
    # One strongly negative outlet makes the neutral ones "higher than the
    # rest" too, since the rest includes it: all three are real findings.
    assert {name: found.direction for name, found in findings.items()} == {
        "rt": "lower",
        "bbc": "higher",
        "dw": "higher",
    }
    finding = findings["rt"]
    assert finding.statement.startswith("rt's mean score is lower than the rest (")
    assert "Welch t-test, n = 40, q < 0.001" in finding.statement
    assert finding.statement.endswith(").")
    ranked = box_findings(
        mean_marks("zero", test="rank"),
        measure="score",
        comparison="zero",
        compare="zero",
        test="rank",
    )
    assert ranked[0].statement.startswith("rt's score values tend lower than zero (")


def test_diverging_findings_describe_the_lean():
    from sifti.stats import category_lean_tests

    counts = pd.DataFrame(
        {
            "concept": ["russia", "nato", "eu"],
            "n_negative": [80, 30, 30],
            "n_neutral": [50, 50, 40],
            "n_positive": [20, 30, 30],
        },
    )

    def marks_for(compare):
        return significance_marks(
            compare,
            run_tests=lambda comparison, base: category_lean_tests(
                counts,
                category="concept",
                compare=comparison,
            ),
        )

    (against_zero,) = diverging_findings(
        marks_for("zero"),
        negative_label="Opposed",
        positive_label="Advocated",
        comparison="neutral",
        compare="zero",
    )
    assert against_zero.statement == (
        "russia leans opposed (mean score -0.40 from -1 to +1; "
        "Wilcoxon signed-rank test, n = 150, q < 0.001)."
    )
    rest = {
        finding.category: finding
        for finding in diverging_findings(
            marks_for("rest"),
            negative_label="Opposed",
            positive_label="Advocated",
            comparison="the rest",
            compare="rest",
        )
    }
    assert rest["russia"].statement.startswith(
        "russia leans more opposed than the rest (mean score -0.40 vs. ",
    )
    assert "Mann-Whitney test, n = 150" in rest["russia"].statement


def test_log_odds_findings_name_the_corpus_each_term_leans_toward():
    tables = pd.DataFrame(
        {
            "label": ["sanctions", "ceasefire"],
            "pos": [80, 5],
            "neg": [920, 995],
            "ref_pos": [10, 60],
            "ref_neg": [990, 940],
        },
    )
    findings = log_odds_findings(
        log_odds_ratios(tables),
        category="label",
        name="RT",
        reference_name="BBC",
    )
    statements = {finding.category: finding.statement for finding in findings}
    assert statements["sanctions"].startswith(
        "'sanctions' is more frequent in RT than in BBC (odds ratio",
    )
    assert "more frequent in BBC than in RT" in statements["ceasefire"]


def test_anchors_from_string_and_pattern_matching_ids():
    assert chart_anchor("regard-by-outlet", None) == "sifti-regard-by-outlet"
    assert chart_anchor({"index": 3, "type": "graph"}, None) == "sifti-graph-3"
    assert chart_anchor(None, "Regard by Outlet") == "sifti-regard-by-outlet"
    assert chart_anchor(None, None) is None


def test_title_anchors_are_unique_and_only_while_collecting():
    assert claim_anchor(None, "Regard") is None  # nothing to link from
    assert claim_anchor({"type": "graph", "index": 1}, None) == "sifti-graph-1"
    with collect_findings():
        first = claim_anchor(None, "Regard")
        second = claim_anchor(None, "Regard")
    assert (first, second) == ("sifti-regard", "sifti-regard-2")


def test_collected_findings_are_sorted_strongest_first():
    strong = rest_findings()[0]  # sorted: rt, with the smallest q-value
    weak = replace(strong, category="weak", q_value=0.04)
    with collect_findings() as findings:
        record_findings([weak])
        record_findings([strong])
    assert [finding.category for finding in findings] == ["rt", "weak"]
    record_findings([weak])  # outside the block: goes nowhere, no error


def test_charts_are_numbered_in_page_order_only_while_collecting():
    assert claim_chart_order() is None
    with collect_findings():
        assert [claim_chart_order() for _ in range(3)] == [0, 1, 2]
    with collect_findings():
        assert claim_chart_order() == 0  # each collection starts over


def test_delta_findings_say_which_way_each_mean_moved():
    from sifti.findings import delta_findings
    from sifti.significance import Mark

    frame = pd.DataFrame(
        {
            "concept": ["nato", "eu"],
            "value": [0.25, -0.05],
            "baseline": [0.10, -0.04],
            "n_mentions": [800, 300],
            "baseline_n_mentions": [600, 280],
        },
    )
    marks = {
        "nato": Mark("**", direction="higher", p_value=0.002, q_value=0.004),
        "eu": Mark("", direction="lower", p_value=0.6, q_value=0.6),
    }
    (finding,) = delta_findings(
        frame,
        marks,
        category="concept",
        negative_label="opposed",
        positive_label="advocated",
        measure="mean opposed advocated",
        baseline_name="last year",
    )
    assert finding.kind == "delta" and finding.n == 800
    assert finding.statement == (
        "nato's mean regard moved toward advocated (+0.10 to +0.25; Welch "
        "t-test, n = 800 vs. 600, q < 0.01)."
    )


def test_omnibus_sentences_read_right_either_way():
    from sifti.findings import omnibus_sentence

    result = {"test": "Kruskal-Wallis", "p_value": 0.0004, "groups": 5}
    words = dict(differ="The groups differ overall", same="No overall difference")
    assert omnibus_sentence(result, **words) == (
        "The groups differ overall (Kruskal-Wallis, p < 0.001; 5 groups)."
    )
    quiet = {**result, "p_value": 0.41, "excluded": ["solo"]}
    assert omnibus_sentence(quiet, **words) == (
        "No overall difference (Kruskal-Wallis, p = 0.41; 5 groups; "
        "1 left out with too few values)."
    )
    poles = {"test": "chi-square", "p_value": 0.001, "q_value": 0.003, "groups": 4}
    assert omnibus_sentence(
        poles,
        differ="The series differ overall",
        same="",
        poles=["opposed", "harmful", "aided"],
        unit="series",
    ) == (
        "The series differ overall on opposed, harmful, and aided "
        "(chi-square, q = 0.003; 4 series)."
    )
