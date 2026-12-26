"""Effect planes: two effects against the rest, one point per (series, item)."""

import math

import pandas as pd
import pytest

pytest.importorskip("plotly")

from sifti.effects import (  # noqa: E402
    LABELS,
    EffectPlane,
    floor_symbol,
    labeled_points,
    point_sizes,
)
from sifti.theme import LIGHT, Theme  # noqa: E402


def topics():
    """Two topics, by country: Russia's outlets raise topic A far more than
    the rest, and lean its way (both effects survive); the rest are noise.
    Topic B's US effects are missing (too few scored), and its RU reach is a
    floor (the sweep stopped)."""
    return pd.DataFrame(
        {
            "topic": ["A", "A", "A", "B", "B", "B"],
            "country": ["RU", "GB", "US", "RU", "GB", "US"],
            "lean": [1.4, -0.2, -0.3, 0.1, 0.0, None],
            "reach": [0.9, -0.1, -0.4, 0.5, -0.2, 0.1],
            "engaged": [40, 10, 5, 20, 8, 2],
            "lean_significant": [True, False, False, False, False, False],
            "reach_significant": [True, False, False, False, False, False],
            "reach_floor": [False, False, False, True, False, False],
        },
    )


def plane(**options):
    return EffectPlane(
        topics(),
        x="lean",
        y="reach",
        item="country",
        series="topic",
        size="engaged",
        x_significant="lean_significant",
        y_significant="reach_significant",
        y_floor="reach_floor",
        theme=Theme(app=LIGHT),
        **options,
    )


def test_sizes_grow_by_area_from_eight_pixels():
    small, quarter, largest = point_sizes([0, 25, 100])
    assert small == 8 and largest == 8 + 26
    assert quarter == pytest.approx(8 + 26 * math.sqrt(0.25))  # half the growth
    assert point_sizes([None, float("nan"), -3]) == [8, 8, 8]
    assert point_sizes([]) == []


def test_floors_are_triangles_pointing_where_the_value_could_go():
    assert floor_symbol(False, False, True) == "circle"
    assert floor_symbol(False, True, True) == "triangle-up"
    assert floor_symbol(True, False, False) == "triangle-right-open"
    assert floor_symbol(True, True, True) == "triangle-ne"


def test_labels_go_to_the_significant_points_first_then_the_largest():
    frame = pd.DataFrame({"x": [0.1, 2.0, -0.5, 0.0], "y": [0.0, 0.1, 1.5, 0.0]})
    significant = pd.Series([False, True, True, False])
    sizes = [30, 10, 12, 20]
    assert labeled_points(
        frame,
        x="x",
        y="y",
        significant=significant,
        sizes=sizes,
        limit=3,
    ) == {
        1,
        2,
        0,
    }  # both significant, then the largest of the rest
    assert labeled_points(
        frame,
        x="x",
        y="y",
        significant=significant,
        sizes=sizes,
        limit=1,
    ) == {
        1
    }  # the strongest effect wins the one label
    assert LABELS == 14


def test_a_point_is_filled_when_it_survives_and_hollow_when_it_doesnt():
    figure = plane()
    topic_a, topic_b = figure.data
    assert (topic_a.name, topic_b.name) == ("A", "B")
    assert list(topic_a.marker.symbol) == ["circle", "circle-open", "circle-open"]
    # Filled: translucent; hollow: the solid color (an open symbol's outline).
    fill, hollow, _ = topic_a.marker.color
    assert fill.startswith("rgba(") and fill.endswith(",0.45)")
    assert hollow.startswith("#") and topic_a.marker.line.color == hollow
    # Topic B: RU's reach is a floor; US had no lean, so it isn't drawn.
    assert list(topic_b.marker.symbol) == ["triangle-up-open", "circle-open"]
    assert list(topic_b.customdata) == [["RU", "B"], ["GB", "B"]]


def test_hover_says_what_survives_and_what_is_at_least():
    topic_a, topic_b = plane(x_title="Lean", y_title="Reach").data
    russia = topic_a.hovertext[0]
    assert "<b>RU · A</b>" in russia
    assert "Lean: +1.40 (significant)" in russia
    assert "engaged: 40" in russia
    assert "Reach: at least +0.50" in topic_b.hovertext[0]


def test_labels_fit_the_limit_and_sizes_follow_the_size_column():
    topic_a, topic_b = plane(labels=2).data
    shown = [text for trace in (topic_a, topic_b) for text in trace.text if text]
    assert shown == ["RU", "RU"]  # the significant one, then the largest left
    assert topic_a.marker.size[0] == pytest.approx(8 + 26)  # the largest count


def test_effect_axes_are_symmetric_around_their_lines():
    figure = plane(x_line_label="leans like the rest")
    assert list(figure.layout.xaxis.range) == [
        pytest.approx(-1.61),
        pytest.approx(1.61),
    ]
    assert list(figure.layout.yaxis.range) == [
        pytest.approx(-1.035),
        pytest.approx(1.035),
    ]
    small = topics().assign(lean=0.1, reach=-0.2)
    figure = EffectPlane(small, x="lean", y="reach", item="country")
    assert list(figure.layout.yaxis.range) == [-1.0, 1.0]  # never narrower than ±1
    figure = plane(x_line_label="leans like the rest")
    vertical, horizontal = figure.layout.shapes
    assert vertical.x0 == 0
    # Plotly draws a line's label as a layout annotation of its own, not as
    # part of the shape; the unlabeled horizontal line adds none.
    (label,) = figure.layout.annotations
    assert label.text == "leans like the rest"


def test_reference_lines_are_solid_and_the_top_label_stays_inside_the_plot():
    """Above the plot, the vertical line's label shared the legend's strip
    and overlapped its entries; dashed, the lines looked unfinished."""
    figure = plane(x_line_label="leans like the rest", y_line_label="reaches")
    for line in figure.layout.shapes:
        assert line.line.dash is None  # solid
        assert line.line.width == 1.5
    top, right = figure.layout.annotations
    assert top.text == "leans like the rest"
    # At the plot's top edge, hanging down into it, right of the line.
    assert (top.yref, top.y, top.yanchor) == ("y domain", 1, "top")
    assert (top.xref, top.x, top.xanchor) == ("x", 0, "left")
    # Inside the plot's right end, just above the horizontal line, reading
    # across: turned along the edge, outside the plot, a long label was cut
    # off by the right margin.
    assert (right.xref, right.x, right.xanchor) == ("x domain", 1, "right")
    assert (right.yref, right.y, right.yanchor) == ("y", 0, "bottom")
    assert right.textangle is None


def test_shares_are_percentages_with_lines_where_the_caller_puts_them():
    shares = topics().assign(lean=[0.9, 0.4, 0.3, 0.6, 0.5, 0.5])
    figure = EffectPlane(
        shares,
        x="lean",
        y="reach",
        item="country",
        percent=True,
        x_line=0.5,
        y_line=None,
    )
    assert figure.layout.xaxis.tickformat == ".0%"
    (line,) = figure.layout.shapes  # the vertical only
    assert line.x0 == 0.5
    (points,) = figure.data  # no series: one trace, no legend
    assert points.showlegend is False and len(points.x) == 6
    assert "lean: 90%" in points.hovertext[0]


def test_emphasized_series_are_ringed_starred_and_named_first():
    from sifti.effects import EMPHASIS_GLYPH, EMPHASIS_LINE

    figure = plane(emphasized={"B"}, labels=1)
    topic_a, topic_b = figure.data
    assert topic_b.name == f"{EMPHASIS_GLYPH} B" and topic_a.name == "A"
    # B's points: ringed in the text's color, heavier; A's as ever.
    assert list(topic_b.marker.line.width) == [EMPHASIS_LINE, EMPHASIS_LINE]
    assert len(set(topic_b.marker.line.color)) == 1
    assert topic_a.marker.line.width == 1.5
    # One label to give: B's, ahead of A's significant RU.
    labeled = [text for text in [*topic_a.text, *topic_b.text] if text]
    assert labeled == [f"<b>{EMPHASIS_GLYPH} RU</b>"]
    # Colors stay the series' own.
    assert topic_b.marker.color == plane().data[1].marker.color


def test_without_series_emphasis_marks_items():
    import pandas as pd

    from sifti.effects import EffectPlane

    data = pd.DataFrame({"x": [1.0, -1.0], "y": [0.5, 0.2], "item": ["RU", "GB"]})
    (points,) = EffectPlane(data, x="x", y="y", item="item", emphasized=["GB"]).data
    assert "GB" in points.text[1] and points.text[1].startswith("<b>")
    assert not points.text[0].startswith("<b>")
