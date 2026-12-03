"""The tally stripe's geometry, labels, and timeline grouping (no drawing)."""

import pandas as pd
import pytest

pytest.importorskip("plotly")  # sifti's charts need plotly

from sifti.tally import stripe_bar_spans, stripe_label, stripe_segments
from sifti.timeline import timeline_stripe_slices

SLICES = pd.DataFrame(
    {
        "name": ["#freeandrew", "#ukraine", "Others (9)"],
        "count": [46, 23, 31],
        "color": ["#1b9e77", "#7570b3", "#8c8c8c"],
    },
)


def test_segments_tile_the_stripe_end_to_end():
    segments = stripe_segments(SLICES)
    assert segments["x0"].iloc[0] == 0
    assert segments["x1"].iloc[-1] == pytest.approx(1)
    starts, ends = list(segments["x0"].iloc[1:]), list(segments["x1"].iloc[:-1])
    assert starts == pytest.approx(ends)  # each segment starts where the last ends
    assert segments["share"].iloc[0] == pytest.approx(0.46)
    assert segments["middle"].iloc[0] == pytest.approx(0.23)


def test_labels_show_what_fits():
    assert stripe_label("#freeandrew", 0.46) == "#freeandrew 46%"
    assert stripe_label("#crimea", 0.08) == "8%"  # too narrow for the name
    assert stripe_label("#lugansk", 0.02) == ""  # too narrow for anything


def test_timeline_stripe_reuses_the_histograms_grouping_exactly():
    dated = pd.DataFrame(
        {"tag": ["a", "a", "b", "Others (2)", "Others (2)", "Others (2)"]},
    )
    order = ["a", "b", "Others (2)", "never-seen"]
    color_map = {"a": "#111111", "b": "#222222", "Others (2)": "#8c8c8c"}
    color_map["never-seen"] = "#333333"
    slices = timeline_stripe_slices(dated, "tag", order, color_map)
    assert slices["name"].tolist() == ["a", "b", "Others (2)"]  # empty dropped
    assert slices["count"].tolist() == [2, 1, 3]
    assert slices["color"].tolist() == ["#111111", "#222222", "#8c8c8c"]


def test_a_size_given_only_to_the_wrapper_becomes_the_charts_size():
    from sifti.style import adopt_graph_size, fit_rows

    adopted = adopt_graph_size({"graph": {"h": 300, "title": "T"}})
    assert adopted["h"] == 300 and "w" not in adopted
    own_size_wins = adopt_graph_size({"h": 200, "graph": {"h": 300}})
    assert own_size_wins["h"] == 200
    assert adopt_graph_size({"graph": True}) == {"graph": True}
    # Row charts lay out for the wrapper's height, not one of their own.
    assert fit_rows({"graph": {"h": 250}}, rows=5, row_height=17)["h"] == 250


def test_the_gap_above_the_stripe_clears_two_line_date_labels():
    from sifti.timeline import DATE_LABEL_SPACE

    two_lines_of_13px_text = 2 * 13 * 1.2
    assert DATE_LABEL_SPACE >= two_lines_of_13px_text


def test_only_the_stripes_outer_ends_are_rounded():
    spans = stripe_bar_spans(stripe_segments(SLICES))
    first, middle, last = spans
    # The first segment runs leftward from its right edge, so plotly rounds
    # its far (left) end, which is the stripe's left end at 0.
    assert first["length"] < 0 and first["base"] + first["length"] == 0
    assert first["rounded"] and last["rounded"] and not middle["rounded"]
    assert last["base"] + last["length"] == pytest.approx(1)


def test_a_single_segment_is_two_seamless_halves_rounded_at_both_ends():
    from sifti.tally import HALF_OVERLAP

    single = stripe_segments(SLICES.head(1))
    left, right = stripe_bar_spans(single)
    # The full stripe, end to end: each half reaches its outer edge.
    assert left["base"] + left["length"] == pytest.approx(0)
    assert right["base"] + right["length"] == pytest.approx(1)
    assert left["rounded"] and right["rounded"]
    # One bar, not two: the halves overlap a sliver, with no border between.
    assert left["base"] - right["base"] == pytest.approx(2 * HALF_OVERLAP)
    assert not left["bordered"] and not right["bordered"]
    several = stripe_bar_spans(stripe_segments(SLICES))
    assert all(span["bordered"] for span in several)  # real segments: separated
