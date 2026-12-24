"""Figure styling and chart preferences. Needs plotly; skipped without it."""

import pytest

pytest.importorskip("plotly")

import plotly.graph_objects as go  # noqa: E402

from sifti.style import (
    apply_style,
    prefers_interactive,
    set_emphasis,
    set_interactive,
)
from sifti.theme import DARK, Theme


def test_shared_style_keywords_and_theme_are_applied():
    style = {"h": 300, "title": "Regard", "theme": Theme(app=DARK)}
    figure = apply_style(go.Figure(), style)
    assert figure.layout.height == 300
    assert figure.layout.title.text == "Regard"
    assert figure.layout.template.layout.font.color == DARK.text


def test_interaction_preference_travels_with_the_figure():
    figure = go.Figure()
    assert prefers_interactive(figure)  # charts that don't say are interactive
    set_interactive(figure, False)
    assert not prefers_interactive(figure)
    assert not prefers_interactive(go.Figure(figure))  # survives copying


def test_emphasis_is_asked_for_beside_other_preferences_in_the_meta():
    figure = set_interactive(go.Figure(), True)
    set_emphasis(figure)
    # Beside the interaction preference, not in place of it.
    assert figure.layout.meta["sifti"] == {"interactive": True, "emphasis": True}
    set_emphasis(figure, False)
    assert figure.layout.meta["sifti"]["emphasis"] is False
    assert go.Figure(figure).layout.meta["sifti"]["emphasis"] is False  # copies


def test_empty_polar_input_gives_a_figure_without_traces():
    import pandas as pd

    from sifti.polar import PolarChart

    empty = pd.DataFrame({"pole": [], "share": []})
    assert len(PolarChart(empty, r="share", theta="pole").data) == 0


def test_box_chart_keeps_categories_whole_and_fits_its_width():
    import pandas as pd

    from sifti.basic import BoxChart

    data = pd.DataFrame(
        {
            "outlet": ["Ministry of Foreign Affairs (Russia)"] * 2
            + ["Ministry of Foreign Affairs (Ukraine)"] * 2,
            "score": [0.1, 0.3, -0.2, -0.4],
        },
    )
    figure = BoxChart(data, x="outlet", y="score", max_label_chars=20)
    assert len(set(figure.layout.xaxis.tickvals)) == 2  # not merged by truncation
    assert figure.layout.xaxis.ticktext[0].endswith("…")
    assert figure.layout.width == 45 + 2 * 20


def test_bar_chart_colors_series_by_concept_and_respects_c_overrides():
    import pandas as pd

    from sifti.basic import BarChart
    from sifti.colors import assign_concept_colors

    data = pd.DataFrame({"day": [1, 1], "concept": ["russia", "ukraine"], "n": [3, 4]})
    colors = assign_concept_colors(["russia", "ukraine"])
    figure = BarChart(data, x="day", y="n", color="concept", colors=colors)
    drawn = {trace.name: trace.marker.color for trace in figure.data}
    assert drawn == {"russia": colors["russia"], "ukraine": colors["ukraine"]}
    overridden = BarChart(
        data,
        x="day",
        y="n",
        color="concept",
        c={"russia": "#000000"},
    )
    assert {t.name: t.marker.color for t in overridden.data}["russia"] == "#000000"


def test_diverging_bars_never_hover_negative_and_stack_from_zero():
    import pandas as pd

    from sifti.diverging import DivergingChart

    counts = pd.DataFrame(
        {
            "concept": ["russia"],
            "n_negative": [3],
            "n_neutral": [2],
            "n_positive": [5],
        },
    )
    figure = DivergingChart(counts, category="concept")
    names = [trace.name for trace in figure.data]
    assert names == ["Neutral", "Negative", "Neutral", "Positive"]  # neutral first
    negative = figure.data[1]
    assert negative.x[0] == pytest.approx(-30)  # drawn left of zero...
    assert negative.customdata[0][3] == pytest.approx(30)  # ...hovered as 30%


def test_timeline_folds_rare_categories_but_never_explicit_ones():
    import pandas as pd

    from sifti.theme import STANDARD_DATA, Theme
    from sifti.timeline import TimelineHistogram

    data = pd.DataFrame(
        {
            "published_date": pd.to_datetime(["2026-01-01"] * 4, utc=True),
            "stance": ["Agree", "Agree", "Disagree", "Neutral"],
        },
    )
    figure = TimelineHistogram(
        data,
        color="stance",
        top=0,  # fold everything without an explicit color...
        c=Theme().polarity_colors("Disagree", "Neutral", "Agree"),
        bin="day",
    )
    drawn = {trace.name: trace.marker.color for trace in figure.data}
    assert drawn["Disagree"] == STANDARD_DATA.negative  # ...which these all have
    assert not any(name.startswith("Others") for name in drawn)
    assert list(figure.data[0].width) == [86_400_000]  # one-day bars, in ms


def test_rank_both_mode_draws_magnitudes_colored_by_sign_with_signed_hover():
    import pandas as pd

    from sifti.rank import RankChart
    from sifti.theme import STANDARD_DATA

    data = pd.DataFrame({"name": ["for", "against"], "value": [0.5, -0.8]})
    figure = RankChart(data, mode="both")
    bar = figure.data[0]
    assert list(bar.x) == [0.5, 0.8]  # magnitudes
    assert list(bar.marker.line.color) == [
        STANDARD_DATA.positive,
        STANDARD_DATA.negative,
    ]
    assert bar.marker.color[0] != STANDARD_DATA.positive  # fill tinted for the labels
    assert figure.layout.yaxis.ticklabelposition == "inside"
    assert figure.layout.hovermode == "closest"
    assert bar.customdata[1][1] == -0.8  # hover keeps the sign
    assert figure.layout.xaxis.range[1] == 0.8  # strongest negative not clipped


def test_log_odds_bars_use_corpus_colors_with_a_legend_and_stars():
    import pandas as pd

    from sifti.colors import assign_concept_colors
    from sifti.rank import LogOddsChart

    data = pd.DataFrame(
        {
            "label": ["sanctions", "ceasefire"],
            "pos": [80, 5],
            "neg": [920, 995],
            "ref_pos": [10, 60],
            "ref_neg": [990, 940],
        },
    )
    corpora = assign_concept_colors(["RT", "BBC"])
    figure = LogOddsChart(data, name="RT", reference_name="BBC", colors=corpora)
    bar = figure.data[0]
    # Bars are a pale tint of each corpus color, outlined in the full color.
    assert set(bar.marker.line.color) == {corpora["RT"], corpora["BBC"]}
    assert not set(bar.marker.color) & {corpora["RT"], corpora["BBC"]}
    assert [trace.name for trace in figure.data[1:]] == ["More in BBC", "More in RT"]
    # Significance is sifti's dots (undirected: the bar's side shows the
    # direction), in a column just left of the plot; the labels stay clean.
    labels = figure.layout.yaxis.ticktext
    assert len(labels) == 2 and not any("*" in label for label in labels)
    glyphs = [shape for shape in figure.layout.shapes if shape.type == "path"]
    assert len(glyphs) == 2 and all(shape.xsizemode == "pixel" for shape in glyphs)
    assert all(shape.path.count("M") == 3 for shape in glyphs)  # 3 dots, no triangle
    # Every glyph the same distance left of the plot, whatever its label.
    assert {shape.xanchor for shape in glyphs} == {0}
    assert len({shape.path.split(",")[0] for shape in glyphs}) == 1
    unmarked = LogOddsChart(
        data,
        name="RT",
        reference_name="BBC",
        colors=corpora,
        label_significance=False,
    )
    assert figure.layout.margin.l > unmarked.layout.margin.l  # room for the column
    # Stars in the labels instead, on request ("in": bold labels wrap in <b>).
    starred = LogOddsChart(
        data,
        name="RT",
        reference_name="BBC",
        colors=corpora,
        significance_display="labels",
    )
    assert all("***" in label for label in starred.layout.yaxis.ticktext)
    assert not starred.layout.shapes


def test_delta_chart_draws_few_traces_with_tip_anchored_arrowheads():
    import pandas as pd

    from sifti.delta import DeltaChart
    from sifti.theme import STANDARD_DATA

    data = pd.DataFrame(
        {"name": ["up", "down"], "value": [0.35, 0.10], "ref_value": [0.30, 0.40]},
    )
    figure = DeltaChart(data)
    assert not figure.layout.annotations  # no per-row annotations: they're slow
    lines = [trace for trace in figure.data if trace.mode == "lines"]
    assert len(lines) == 2  # one shaft trace per direction, not one per row
    heads = {
        trace.name: trace
        for trace in figure.data
        if trace.name in ("increase", "decrease")
    }
    # Plotly's tip-anchored "arrow" symbol, pointing along the change.
    assert heads["increase"].marker.symbol == "arrow"
    assert (heads["increase"].marker.angle, heads["decrease"].marker.angle) == (90, -90)
    assert list(heads["increase"].x) == [0.35]  # placed at the value itself
    assert heads["increase"].text[0] == "+0.05"  # the change, not the new value
    assert heads["decrease"].marker.color == STANDARD_DATA.negative
    # Plotly draws the first category at the bottom, so "down" (the highest
    # baseline) ends up on top.
    assert list(figure.layout.yaxis.categoryarray) == ["up", "down"]


def test_delta_chart_stays_a_handful_of_traces_at_scale():
    import pandas as pd

    from sifti.delta import DeltaChart

    rows = 1000
    data = pd.DataFrame(
        {
            "name": [f"term {index}" for index in range(rows)],
            "value": [(index % 7) / 10 for index in range(rows)],
            "ref_value": [0.3] * rows,
        },
    )
    figure = DeltaChart(data)
    assert len(figure.data) <= 5 and not figure.layout.annotations


def test_delta_chart_labels_every_row_and_leaves_room_for_labels():
    import pandas as pd

    from sifti.delta import DeltaChart

    names = [f"concept {index}" for index in range(40)]  # tight rows
    data = pd.DataFrame(
        {
            "name": names,
            "value": [index / 100 for index in range(40)],
            "ref_value": [0.2] * 40,
        },
    )
    figure = DeltaChart(data, nonzero=False)
    assert set(figure.layout.yaxis.tickvals) == set(names)  # none skipped
    low, high = figure.layout.xaxis.range
    assert low < 0.0 and high > 0.39  # beyond the arrows, for the labels


def test_rank_chart_keeps_edge_labels_and_x_ticks_in_short_rows():
    import pandas as pd

    from sifti.rank import RankChart

    data = pd.DataFrame({"name": list("abcde"), "value": [5, 4, 3, 2, 1]})
    figure = RankChart(data, bar_height=16)
    assert figure.layout.yaxis.ticklabeloverflow == "allow"
    margin = figure.layout.margin
    assert margin.b >= 24
    assert figure.layout.height == 5 * 16 + margin.t + margin.b


def test_rank_ticks_use_round_steps_and_outlines_are_optional():
    import pandas as pd

    from sifti.rank import RankChart

    data = pd.DataFrame({"name": ["a", "b"], "value": [0.3296, 0.12]})
    figure = RankChart(data)
    assert figure.layout.xaxis.dtick is None  # no more range / 4
    assert figure.layout.xaxis.nticks == 5
    plain = RankChart(data, outline=False)
    assert plain.data[0].marker.line.width == 0


def test_tally_pie_is_an_interactive_readable_donut_and_hides_single_slices():
    import plotly.graph_objects as go

    from sifti.style import prefers_interactive
    from sifti.tally import TallyPie

    figure = TallyPie({"rt": 50, "bbc": 30, "tass": 20})
    pie = figure.data[0]
    assert pie.hole == 0.5 and pie.sort is False
    assert figure.layout.uniformtext.mode == "hide"
    assert (figure.layout.height, figure.layout.width) == (120, 120)
    assert prefers_interactive(figure)  # hover on by default
    static = TallyPie({"rt": 50, "bbc": 30}, interactive=False)
    assert not prefers_interactive(static)
    assert len(TallyPie({"rt": 5}).data) == 0  # one category: empty state
    assert len(TallyPie({"rt": 5}, min_categories=1).data) == 1
    assert isinstance(figure, go.Figure)


def test_timeline_stripe_sits_in_its_own_row_with_the_same_colors():
    import pandas as pd

    from sifti.timeline import TimelineHistogram

    data = pd.DataFrame(
        {
            "published_date": pd.to_datetime(
                ["2026-01-01", "2026-01-02", "2026-01-02", "2026-01-09"],
                utc=True,
            ),
            "tag": ["a", "a", "b", "c"],
        },
    )
    figure = TimelineHistogram(data, color="tag", stripe=True, barmode="group")
    bar_colors = {
        trace.name: trace.marker.color
        for trace in figure.data
        if trace.type == "bar" and trace.offsetgroup != "tally-stripe"
    }
    stripe = [trace for trace in figure.data if trace.offsetgroup == "tally-stripe"]
    assert {trace.marker.color for trace in stripe} == set(bar_colors.values())
    assert all(trace.xaxis == "x2" for trace in stripe)  # its own row
    # Explicit bases and one offset group: barmode="group" can't shift them.
    assert all(trace.base is not None for trace in stripe)
    assert stripe[0].marker.cornerradius > 0 and stripe[-1].marker.cornerradius > 0
    assert figure.layout.xaxis2.showticklabels is False
    assert figure.layout.legend.title.text == ""  # no raw column name
    # bin="auto": an eight-day span gets day bins (bars one day wide).
    assert set(figure.data[0].width) == {86_400_000}


def test_tally_bar_is_a_single_full_width_stripe():
    from sifti.tally import TallyBar

    figure = TallyBar({"a": 50, "b": 30, "c": 20})
    segments = [trace for trace in figure.data if trace.type == "bar"]
    assert len(segments) == 3
    assert segments[0].base[0] + segments[0].x[0] == pytest.approx(0)  # left end
    assert segments[-1].base[0] + segments[-1].x[0] == pytest.approx(1)  # right end
    assert figure.layout.height == 36


def test_stripe_row_clears_the_date_labels_and_keeps_its_height():
    import pandas as pd

    from sifti.timeline import DATE_LABEL_SPACE, TimelineHistogram

    data = pd.DataFrame(
        {
            "published_date": pd.to_datetime(["2026-01-01", "2026-01-09"], utc=True),
            "tag": ["a", "b"],
        },
    )
    figure = TimelineHistogram(data, color="tag", stripe=True, h=400)
    margin = figure.layout.margin
    plot_height = 400 - margin.t - margin.b
    timeline_bottom = figure.layout.yaxis.domain[0] * plot_height
    stripe_top = figure.layout.yaxis2.domain[1] * plot_height
    stripe_bottom = figure.layout.yaxis2.domain[0] * plot_height
    assert timeline_bottom - stripe_top >= DATE_LABEL_SPACE  # room for the dates
    assert stripe_top - stripe_bottom == pytest.approx(32, abs=1)  # 32px stripe


def test_box_and_diverging_charts_star_their_category_labels():
    import numpy as np
    import pandas as pd

    from sifti.basic import SIGNIFICANCE_COLUMN_SPACE, SIGNIFICANCE_ROW_SPACE, BoxChart
    from sifti.diverging import DivergingChart
    from sifti.glyphs import glyph_path

    rng = np.random.default_rng(3)
    scores = pd.DataFrame(
        {
            "outlet": ["rt"] * 40 + ["bbc"] * 40,
            "score": np.concatenate(
                [rng.normal(-0.4, 0.2, 40), rng.normal(0, 0.2, 40)],
            ),
        },
    )
    # Default: sifti's glyph between the axis and each label; labels clean.
    box = BoxChart(scores, x="outlet", y="score", significance="zero")
    labels = dict(
        zip(box.layout.xaxis.tickvals, box.layout.xaxis.ticktext, strict=True)
    )
    assert labels["rt"] == "rt"
    (glyph,) = [s for s in box.layout.shapes if s.type == "path"]  # rt only
    assert (glyph.xanchor, glyph.yanchor, glyph.yref) == ("rt", 0, "paper")
    assert glyph.path == glyph_path(3, "lower", dy=-SIGNIFICANCE_ROW_SPACE / 2)
    assert box.layout.xaxis.ticklen == SIGNIFICANCE_ROW_SPACE  # room under the axis
    (hover,) = box.layout.annotations
    assert "q = " in hover.hovertext and hover.x == "rt"
    # Stars in the labels instead, without arrows.
    in_labels = BoxChart(
        scores,
        x="outlet",
        y="score",
        significance="zero",
        significance_display="labels",
    )
    labels = dict(
        zip(
            in_labels.layout.xaxis.tickvals,
            in_labels.layout.xaxis.ticktext,
            strict=True,
        )
    )
    assert labels["rt"] == "rt ***" and not in_labels.layout.annotations
    counts = pd.DataFrame(
        {
            "concept": ["russia", "nato"],
            "n_negative": [80, 30],
            "n_neutral": [50, 50],
            "n_positive": [20, 30],
        },
    )
    diverging = DivergingChart(counts, category="concept", significance="zero")
    # The zero line is a shape too; glyphs are the path shapes.
    (glyph,) = [s for s in diverging.layout.shapes if s.type == "path"]
    assert (glyph.xanchor, glyph.yanchor, glyph.xref) == (0, "russia", "paper")
    assert glyph.path == glyph_path(3, "lower", dx=-SIGNIFICANCE_COLUMN_SPACE / 2)
    assert diverging.layout.yaxis.ticklen == SIGNIFICANCE_COLUMN_SPACE


def test_box_marks_show_untested_categories_and_the_baseline():
    import numpy as np
    import pandas as pd

    from sifti.basic import BoxChart

    rng = np.random.default_rng(5)
    scores = pd.DataFrame(
        {
            "outlet": ["rt"] * 30 + ["bbc"] * 30 + ["tiny"],
            "score": np.concatenate(
                [rng.normal(-0.4, 0.2, 30), rng.normal(0, 0.2, 30), [0.1]],
            ),
        },
    )
    figure = BoxChart(
        scores,
        x="outlet",
        y="score",
        significance="baseline",
        baseline="bbc",
    )
    texts = {}
    for annotation in figure.layout.annotations:
        texts.setdefault(annotation.x, []).append(annotation)
    assert [piece.text for piece in texts["bbc"]] == ["ref"]
    (tiny,) = texts["tiny"]
    assert tiny.text == "–" and "too few values" in tiny.hovertext
    assert [shape.xanchor for shape in figure.layout.shapes] == ["rt"]  # its glyph
    hidden = BoxChart(
        scores,
        x="outlet",
        y="score",
        significance="baseline",
        baseline="bbc",
        show_untested=False,
    )
    assert {annotation.x for annotation in hidden.layout.annotations} == {"rt"}


def test_charts_record_findings_on_their_figures():
    import numpy as np
    import pandas as pd

    from sifti.basic import BoxChart
    from sifti.findings import findings_of
    from sifti.rank import LogOddsChart

    rng = np.random.default_rng(3)
    scores = pd.DataFrame(
        {
            "outlet": ["rt"] * 40 + ["bbc"] * 40,
            "score": np.concatenate(
                [rng.normal(-0.4, 0.2, 40), rng.normal(0, 0.2, 40)],
            ),
        },
    )
    (finding,) = findings_of(
        BoxChart(scores, x="outlet", y="score", significance="zero"),
    )
    assert finding.kind == "box" and "rt's mean score is lower than zero" in (
        finding.statement
    )
    assert findings_of(BoxChart(scores, x="outlet", y="score")) == []  # no tests
    many_terms = pd.DataFrame(
        {
            "label": [f"term{index}" for index in range(30)],
            "pos": [200 - index * 5 for index in range(30)],
            "neg": [10_000] * 30,
            "ref_pos": [5] * 30,
            "ref_neg": [10_000] * 30,
        },
    )
    shown = LogOddsChart(many_terms, top=4)
    assert len(findings_of(shown)) <= 4  # only the terms the chart draws


def test_histogram_keeps_time_span_selection_and_can_hide_dates():
    import pandas as pd

    from sifti.timeline import TimelineHistogram

    data = pd.DataFrame(
        {
            "published_date": pd.to_datetime(["2026-01-01", "2026-01-05"], utc=True),
            "tag": ["a", "b"],
        },
    )
    figure = TimelineHistogram(data, color="tag")
    assert figure.layout.selectdirection == "h"
    with_dates = TimelineHistogram(data, color="tag", stripe=True)
    without = TimelineHistogram(data, color="tag", stripe=True, show_dates=False)
    assert without.layout.xaxis.showticklabels is False
    assert without.layout.height < with_dates.layout.height  # no date-label gap


def test_density_payload_stays_small_however_many_rows():
    import numpy as np
    import pandas as pd

    from sifti.timeline import TimelineDensity

    rng = np.random.default_rng(0)
    rows = 200_000
    data = pd.DataFrame(
        {
            "published_date": pd.Timestamp("2014-01-01", tz="UTC")
            + pd.to_timedelta(rng.integers(0, 900, rows), unit="D"),
            "score": rng.uniform(-1, 1, rows),
        },
    )
    # Linear emphasis, so the map's z holds raw counts to add up (the default,
    # "sqrt", colors their square roots).
    figure = TimelineDensity(data, value="score", emphasis="linear")
    assert len(figure.to_json()) < 500_000  # raw points would be ~7 MB
    counted = np.asarray(figure.data[0].z)[1:-1, 1:-1]  # inside the edge copies
    assert int(counted.sum()) == rows  # every row counted


def test_pole_labels_move_to_the_edges_when_there_is_no_neutral_line():
    import pandas as pd

    from sifti.timeline import TimelineDensity

    data = pd.DataFrame(
        {
            "published_date": pd.to_datetime(["2026-01-01", "2026-01-05"], utc=True),
            "intensity": [0.2, 0.8],
        },
    )
    figure = TimelineDensity(
        data,
        value="intensity",
        value_range=(0, 1),
        pole_labels=("Low", "High"),
        inner_title="Intensity",
    )
    labels = {note.text: note for note in figure.layout.annotations}
    high, low = labels["▲ High"], labels["▼ Low"]
    assert (high.y, high.yanchor, low.y, low.yanchor) == (1, "top", 0, "bottom")
    assert high.xanchor == "right"  # the title holds the top-left corner


def test_density_axis_and_selection_stay_within_the_corpus():
    import pandas as pd

    from sifti.timeline import TimelineDensity

    data = pd.DataFrame(
        {
            "published_date": pd.to_datetime(
                ["2014-01-20", "2014-06-15", "2016-03-10"],
                utc=True,
            ),
            "score": [-0.5, 0.2, 0.4],
        },
    )
    figure = TimelineDensity(data, value="score", bin="month")
    start, end = (pd.Timestamp(bound) for bound in figure.layout.xaxis.range)
    assert start == pd.Timestamp("2014-01-20", tz="UTC")  # not Jan 1
    assert end == pd.Timestamp("2016-03-10", tz="UTC")  # not Apr 1
    (catcher,) = [trace for trace in figure.data if trace.name == "selection"]
    assert [pd.Timestamp(stamp) for stamp in catcher.x] == [start, end]
    pinned = TimelineDensity(
        data,
        value="score",
        time_range=["2014-01-01", "2016-12-31"],
    )
    assert list(pinned.layout.xaxis.range) == ["2014-01-01", "2016-12-31"]


def test_rank_delta_and_bar_charts_shorten_long_labels():
    import pandas as pd

    from sifti.basic import BarChart
    from sifti.delta import DeltaChart
    from sifti.rank import LogOddsChart, RankChart

    long_name = "Ministry of Foreign Affairs of the Russian Federation"
    ranked = RankChart(
        pd.DataFrame({"name": [long_name, "NATO"], "value": [3, 2]}),
        category="name",
        value="value",
        max_label_chars=12,
    )
    assert "Ministry of…" in ranked.layout.yaxis.ticktext
    assert long_name in str(ranked.data[0].customdata)  # hover keeps it whole
    terms = pd.DataFrame(
        {
            "label": ["internationalization", "ceasefire"],
            "pos": [80, 5],
            "neg": [920, 995],
            "ref_pos": [10, 60],
            "ref_neg": [990, 940],
        },
    )
    odds = LogOddsChart(
        terms,
        name="RT",
        reference_name="BBC",
        max_label_chars=8,
        significance_display="labels",
    )
    shortened = [label for label in odds.layout.yaxis.ticktext if "…" in label]
    assert shortened and all("***" in label for label in shortened)  # stars kept
    delta = DeltaChart(
        pd.DataFrame(
            {"name": [long_name, "NATO"], "value": [0.3, 0.1], "ref_value": [0.1, 0.2]},
        ),
        max_label_chars=12,
    )
    assert "Ministry of…" in delta.layout.yaxis.ticktext
    bars = BarChart(
        pd.DataFrame({"outlet": [long_name, "NATO"], "count": [5, 3]}),
        x="outlet",
        y="count",
        max_label_chars=12,
    )
    assert "Ministry of…" in bars.layout.xaxis.ticktext


def test_polarity_histogram_stacks_in_the_order_the_colors_were_given():
    import pandas as pd

    from sifti.theme import Theme
    from sifti.timeline import TimelineHistogram

    # Neutral is the most frequent, but the stack keeps the given order.
    mentions = pd.DataFrame(
        {
            "published_date": pd.to_datetime(["2026-01-01"] * 6, utc=True),
            "polarity": ["Neutral"] * 4 + ["Advocated", "Opposed"],
        },
    )
    colors = Theme().polarity_colors("Opposed", "Neutral", "Advocated")
    figure = TimelineHistogram(mentions, color="polarity", c=colors)
    stacked = [trace.name for trace in figure.data]
    assert stacked == ["Opposed", "Neutral", "Advocated"]  # bottom to top
    assert [trace.marker.color for trace in figure.data] == list(colors.values())


def test_rank_bars_take_any_color_form():
    from sifti.rank import RankChart

    figure = RankChart({"rt": 3, "bbc": 2}, c="rgb(99, 110, 250)")
    assert set(figure.data[0].marker.line.color) == {"rgb(99, 110, 250)"}


def test_log_odds_sides_take_colors_directly():
    import pandas as pd

    from sifti.rank import LogOddsChart

    terms = pd.DataFrame(
        {
            "label": ["sanctions", "ceasefire"],
            "pos": [80, 5],
            "neg": [920, 995],
            "ref_pos": [10, 60],
            "ref_neg": [990, 940],
        },
    )
    figure = LogOddsChart(
        terms,
        name="RT",
        reference_name="BBC",
        side_colors=("#d6604d", "rgb(67, 147, 195)"),  # (reference, target)
    )
    outlines = dict(
        zip(figure.data[0].y, figure.data[0].marker.line.color, strict=True)
    )
    assert outlines["sanctions"] == "rgb(67, 147, 195)"  # more in RT: target
    assert outlines["ceasefire"] == "#d6604d"  # more in BBC: reference
    # Legend swatches, like bars, are tinted fills with full-color outlines.
    legend = {trace.name: trace.marker.line.color for trace in figure.data[1:]}
    assert legend["More in RT"] == "rgb(67, 147, 195)"  # the legend follows


def test_log_odds_legend_can_be_hidden_or_reworded():
    import pandas as pd

    from sifti.rank import LogOddsChart

    terms = pd.DataFrame(
        {
            "label": ["sanctions", "ceasefire"],
            "pos": [80, 5],
            "neg": [920, 995],
            "ref_pos": [10, 60],
            "ref_neg": [990, 940],
        },
    )
    shown = LogOddsChart(terms, name="RT", reference_name="BBC")
    hidden = LogOddsChart(terms, name="RT", reference_name="BBC", show_legend=False)
    assert hidden.layout.showlegend is False and len(hidden.data) == 1
    assert hidden.layout.margin.t < shown.layout.margin.t  # its room released
    reworded = LogOddsChart(
        terms,
        name="RT",
        reference_name="BBC",
        side_labels=("BBC-leaning", "RT-leaning"),
    )
    assert [trace.name for trace in reworded.data[1:]] == ["BBC-leaning", "RT-leaning"]
    with pytest.raises(TypeError, match="sets mode itself"):
        LogOddsChart(terms, mode="top")


def test_opacity_fades_delta_arrows_but_not_their_value_labels():
    import pandas as pd

    from sifti.delta import DeltaChart

    figure = DeltaChart(
        pd.DataFrame(
            {"name": ["rt", "bbc"], "value": [0.3, 0.1], "ref_value": [0.1, 0.2]},
        ),
        opacity=0.5,
    )
    for trace in figure.data:
        if trace.mode == "lines":
            assert trace.opacity == 0.5  # the shafts fade
        elif "text" in (trace.mode or ""):
            assert trace.opacity is None  # labels at full strength
            assert trace.marker.opacity == 0.5  # the arrowheads fade


def test_log_odds_chart_hover_shows_counts_line_by_line():
    import pandas as pd

    from sifti.rank import LogOddsChart

    terms = pd.DataFrame(
        {
            "label": ["sanctions", "ceasefire"],
            "pos": [80, 5],
            "neg": [920, 995],
            "ref_pos": [0, 60],
            "ref_neg": [1000, 940],
        },
    )
    figure = LogOddsChart(terms, name="RT", reference_name="BBC")
    details = {row[0]: row[2] for row in figure.data[0].customdata}
    assert "BBC: 0 of 1,000" in details["sanctions"].split("<br>")


def test_polar_range_follows_the_snap_setting():
    import pandas as pd

    from sifti.polar import PolarChart

    data = pd.DataFrame(
        {"pole": ["opposed", "advocated", "blamed"], "share": [0.26, 0.22, 0.18]},
    )
    tenths = PolarChart(data, r="share", theta="pole")
    assert list(tenths.layout.polar.radialaxis.range) == [0, 0.3]
    quarters = PolarChart(data, r="share", theta="pole", snap="quarters")
    assert list(quarters.layout.polar.radialaxis.range) == [0, 0.5]


def test_tally_pie_fades_its_slices_but_not_its_labels():
    from sifti.tally import TallyPie
    from sifti.theme import Theme, mix

    pie = TallyPie({"rt": 5, "bbc": 3}, opacity=0.5)
    slices = pie.data[0]
    assert slices.opacity is None  # the trace, and so its labels, stay crisp
    assert all(color.endswith(",0.5)") for color in slices.marker.colors)
    # Each label is re-picked against its slice as it will appear: the full
    # color blended into the page.
    theme = Theme()
    full = TallyPie({"rt": 5, "bbc": 3}).data[0].marker.colors
    faded = TallyPie({"rt": 5, "bbc": 3}, opacity=0.2).data[0]
    expected = [
        theme.readable_text_on(mix(color, theme.app.background, 0.8)) for color in full
    ]
    assert list(faded.insidetextfont.color) == expected


def test_delta_rows_fill_the_height_without_padding_that_grows_with_rows():
    import pandas as pd

    from sifti.delta import DeltaChart

    for rows in (5, 50):
        data = pd.DataFrame(
            {
                "name": [f"term {index}" for index in range(rows)],
                "value": [0.4] * rows,
                "ref_value": [0.3] * rows,
            },
        )
        figure = DeltaChart(data)
        # Category positions run 0..rows-1; half a row of room at each end.
        assert list(figure.layout.yaxis.range) == [-0.5, rows - 0.5]


def test_charts_record_an_omnibus_result_with_three_or_more_groups():
    import numpy as np
    import pandas as pd

    from sifti.basic import BoxChart
    from sifti.findings import findings_of, omnibus_of

    rng = np.random.default_rng(5)
    scores = pd.DataFrame(
        {
            "outlet": np.repeat(["rt", "bbc", "dw"], 40),
            "score": np.concatenate(
                [
                    rng.normal(-0.4, 0.2, 40),
                    rng.normal(0.3, 0.2, 40),
                    rng.normal(0, 0.2, 40),
                ],
            ),
        },
    )
    figure = BoxChart(scores, x="outlet", y="score", significance="rest")
    overall = omnibus_of(figure)
    assert overall["groups"] == 3 and overall["p_value"] < 0.001
    assert overall["statement"].startswith("The groups differ overall in score")
    assert any(finding.kind == "omnibus" for finding in findings_of(figure))
    two = BoxChart(
        scores[scores["outlet"] != "dw"],
        x="outlet",
        y="score",
        significance="rest",
    )
    assert omnibus_of(two) is None  # with two, it would repeat the pairwise test
    assert omnibus_of(BoxChart(scores, x="outlet", y="score")) is None  # not asked


def test_log_odds_and_delta_payloads_follow_their_sides():
    import pandas as pd

    from sifti.clicks import PAYLOAD_KEY
    from sifti.delta import DeltaChart
    from sifti.rank import LogOddsChart

    terms = pd.DataFrame(
        {
            "label": ["sanctions", "ceasefire"],
            "pos": [80, 5],
            "neg": [920, 995],
            "ref_pos": [10, 60],
            "ref_neg": [990, 940],
        },
    )
    figure = LogOddsChart(
        terms,
        name="Current Context",
        reference_name="Rest of Corpus",
        side_payload={
            "Current Context": {"subset": "current"},
            "Rest of Corpus": {"subset": "rest"},
        },
    )
    bar = figure.data[0]
    by_term = {row[0]: row[-1][PAYLOAD_KEY] for row in bar.customdata}
    assert by_term == {
        "sanctions": {"subset": "current"},  # leans toward Current Context
        "ceasefire": {"subset": "rest"},
    }
    with pytest.raises(ValueError, match="names no side"):
        LogOddsChart(terms, name="A", reference_name="B", side_payload={"C": 1})
    with pytest.raises(ValueError, match="not both"):
        LogOddsChart(
            terms,
            side_payload={"Target": 1},
            click_payload={"sanctions": 2},
        )

    moves = pd.DataFrame(
        {"name": ["a", "b"], "value": [0.5, 0.1], "ref_value": [0.2, 0.3]},
    )
    delta = DeltaChart(
        moves,
        category="name",
        value="value",
        baseline="ref_value",
        name="Current Context",
        baseline_name="Rest of Corpus",
        side_payload={"Current Context": "arrow", "Rest of Corpus": "dot"},
    )
    clickable = [trace for trace in delta.data if trace.customdata is not None]
    payloads = [
        {row[-1][PAYLOAD_KEY] for row in trace.customdata} for trace in clickable
    ]
    assert payloads[:-1] == [{"arrow"}] * (len(clickable) - 1)  # arrowheads
    assert payloads[-1] == {"dot"}  # baseline dots


def timeline_documents():
    import pandas as pd

    return pd.DataFrame(
        {
            "published_date": pd.to_datetime(
                ["2014-08-01", "2014-08-02", "2014-08-03", "2014-08-04"],
                utc=True,
            ),
            "outlet": ["RT", "BBC", "RT", "DW"],
            "hashtags": [["ukraine", "nato"], ["nato"], ["food"], None],
        },
    )


def test_members_show_exactly_those_values_in_order():
    from sifti.timeline import TimelineHistogram

    figure = TimelineHistogram(
        timeline_documents(),
        color="outlet",
        members=["BBC", "RT"],
        bin="day",
    )
    assert [trace.name for trace in figure.data] == ["BBC", "RT"]  # as given
    assert sum(sum(trace.y) for trace in figure.data) == 3  # DW isn't counted
    with pytest.raises(ValueError, match="not both"):
        TimelineHistogram(
            timeline_documents(),
            color="outlet",
            members=["RT"],
            top=2,
        )


def test_list_columns_count_each_member_a_row_lists():
    from sifti.timeline import TimelineHistogram

    tagged = TimelineHistogram(
        timeline_documents(),
        color="hashtags",
        members=["ukraine", "nato"],
        bin="day",
    )
    counts = {trace.name: sum(trace.y) for trace in tagged.data}
    assert counts == {"ukraine": 1, "nato": 2}  # one document counts under both
    assert "listing it" in tagged.data[0].hovertemplate
    common = TimelineHistogram(
        timeline_documents(),
        color="hashtags",
        top=1,
        bin="day",
    )
    assert [trace.name for trace in common.data] == ["nato"]  # no "Others"
    striped = TimelineHistogram(
        timeline_documents(),
        color="hashtags",
        members=["ukraine", "nato"],
        stripe=True,
    )
    stripe_hovers = [
        trace.hovertemplate
        for trace in striped.data
        if trace.hovertemplate and " occurrences (" in trace.hovertemplate
    ]
    assert len(stripe_hovers) == 2  # each member's share of occurrences, said so


def test_histogram_legends_list_the_most_frequent_first():
    from sifti.timeline import TimelineHistogram

    figure = TimelineHistogram(
        timeline_documents(),
        color="hashtags",
        members=["ukraine", "nato"],  # stacked in this order...
        bin="day",
    )
    by_rank = sorted(figure.data, key=lambda trace: trace.legendrank)
    # ...but listed by count.
    assert [trace.name for trace in by_rank] == ["nato", "ukraine"]
    assert [trace.name for trace in figure.data] == ["ukraine", "nato"]


def test_scatter_charts_fit_a_line_per_series_and_facet():
    from sifti.basic import ScatterChart

    data = {
        "x": [1, 2, 3, 1, 2, 3, 1, 2, 3, 1, 2, 3],
        "y": [1, 2, 3, 3, 2, 1, 2, 4, 6, 6, 4, 2],
        "outlet": ["a", "a", "a", "b", "b", "b"] * 2,
        "year": [2023] * 6 + [2024] * 6,
    }
    figure = ScatterChart(
        data,
        x="x",
        y="y",
        color="outlet",
        facet_col="year",
        trendline=True,
        mode="lines+markers",
    )
    points = [trace for trace in figure.data if trace.hoverinfo != "skip"]
    trends = [trace for trace in figure.data if trace.hoverinfo == "skip"]
    assert len(points) == 4 and len(trends) == 4  # per color, per facet
    for point in points:  # each trend matches its series' color and facet
        trend = next(
            line
            for line in trends
            if line.name == f"{point.name} trend" and line.xaxis == point.xaxis
        )
        assert trend.line.color == point.marker.color
        assert trend.mode == "lines"  # mode= changes the points only
        assert point.mode == "lines+markers"
    first = points[0]
    assert list(first.customdata[0])[:3] == [1, 1, first.name]  # x, y, color


def test_scatter_charts_wrap_for_dash_and_pass_other_trendlines_on():
    pytest.importorskip("dash")
    from sifti.basic import ScatterChart

    graph = ScatterChart(
        {"x": [1, 2], "y": [3, 4]},
        x="x",
        y="y",
        graph=True,
        h=200,
    )
    assert type(graph).__name__ in ("Div", "Graph") or hasattr(graph, "children")
    plain = ScatterChart({"x": [1, 2, 3], "y": [3, 4, 6]}, x="x", y="y")
    assert len(plain.data) == 1  # no trendline unless asked


def test_polar_labels_sit_on_their_spokes_however_wide_the_figure_is_drawn():
    """Tangent labels at the circle's center, shifted out in pixels along
    their spokes, as the marks are: a chart filling a wide panel scattered
    its side labels when they were fractions of a width assumed square
    (Scott, 2026-12-21: only the top one, "Russia", sat right)."""
    import pandas as pd

    from sifti.polar import PolarChart

    poles = ["Russia", "Europe", "Trade", "Energy", "Ukraine"]
    data = pd.DataFrame({"pole": poles, "share": [0.3, 0.2, 0.25, 0.1, 0.15]})
    figure = PolarChart(data, r="share", theta="pole")
    labels = {
        note.text: note for note in figure.layout.annotations if note.text in poles
    }
    assert set(labels) == set(poles)
    for note in labels.values():
        # Anchored at the center, in the plot area's own terms, never a
        # fraction of its width.
        assert (note.xref, note.yref, note.x, note.y) == ("paper", "paper", 0.5, 0.5)
    # Every label the same distance out, along its own spoke.
    distances = {
        round((note.xshift**2 + note.yshift**2) ** 0.5, 6) for note in labels.values()
    }
    assert len(distances) == 1
    assert labels["Russia"].xshift == pytest.approx(0, abs=1e-9)
    assert labels["Russia"].yshift > 0
    assert labels["Europe"].xshift > 0  # clockwise from the top


def test_density_defaults_lift_sparse_regions_and_join_the_strips_to_the_map():
    """Square-root emphasis by default (raw counts left most of a map at the
    scale's dark end), and the volume strip and marginal column touch the
    map unless a gap is asked for."""
    import numpy as np
    import pandas as pd

    from sifti.timeline import TimelineDensity

    rng = np.random.default_rng(1)
    rows = 400
    data = pd.DataFrame(
        {
            "published_date": pd.Timestamp("2014-01-01", tz="UTC")
            + pd.to_timedelta(rng.integers(0, 120, rows), unit="D"),
            "score": rng.uniform(-1, 1, rows),
        },
    )
    figure = TimelineDensity(data, value="score", volume=True, marginal=True)
    raw = TimelineDensity(data, value="score", emphasis="linear")
    counted = np.asarray(raw.data[0].z, dtype=float)
    assert np.allclose(np.asarray(figure.data[0].z, dtype=float), np.sqrt(counted))
    assert figure.layout.yaxis.domain[1] == figure.layout.yaxis2.domain[0]
    assert figure.layout.xaxis.domain[1] == figure.layout.xaxis2.domain[0]
    apart = TimelineDensity(
        data,
        value="score",
        volume=True,
        volume_gap=0.03,
        marginal=True,
        marginal_gap=0.01,
    )
    assert apart.layout.yaxis2.domain[0] - apart.layout.yaxis.domain[1] == (
        pytest.approx(0.03)
    )
    assert apart.layout.xaxis2.domain[0] - apart.layout.xaxis.domain[1] == (
        pytest.approx(0.01)
    )
