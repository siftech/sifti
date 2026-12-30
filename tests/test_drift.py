"""Drift charts (sifti.drift): the geometry worked out apart from plotly,
on six months of made-up coverage: two poles, four ribbons, a burst, and a
week when nothing was collected."""

import numpy as np
import pandas as pd
import pytest

from sifti.drift import (
    BAND,
    INTERACTIONS_MOST,
    POLE_REACH,
    RIBBON_MOST,
    drift_geometry,
    gap_days,
    smooth,
    span_of_interest,
    window,
    wrap_label,
)

START = pd.Timestamp("2026-01-01")
DAYS = 182
OUTAGE = range(70, 77)  # a week with nothing collected


def sample(seed: int = 7) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Six months: a top pole (state media, about a sixth of what's
    collected) and the rest; four ribbons: one leaning top all along, one
    leaning bottom, one bursting late (and spreading to the bottom), one
    that's over by March."""
    generator = np.random.default_rng(seed)
    dates = pd.date_range(START, periods=DAYS, freq="D")
    collected = generator.poisson(120, DAYS).astype(float)
    collected[list(OUTAGE)] = 0
    top_total = np.round(collected / 6)
    bottom_total = collected - top_total
    ribbons = []
    shapes = {
        "rebate": ("Sanctions hurt Europe more than Russia", 0.10, 0.02, None),
        "talks": ("Ceasefire talks are serious", 0.01, 0.05, None),
        "shelling": ("Shelling near Easthaven was staged", 0.0, 0.0, 150),
        "grain": ("The grain corridor will reopen", 0.03, 0.03, -1),
    }
    for identity, (label, top_rate, bottom_rate, burst) in shapes.items():
        days = np.arange(DAYS)
        top_rates = np.full(DAYS, top_rate)
        bottom_rates = np.full(DAYS, bottom_rate)
        if burst is not None and burst > 0:
            # Starts on the top side, spreads to the bottom a week later.
            top_rates = 0.25 * np.exp(-0.5 * ((days - burst) / 6) ** 2)
            bottom_rates = 0.08 * np.exp(-0.5 * ((days - burst - 7) / 9) ** 2)
        if burst == -1:
            top_rates = np.where(days < 60, top_rates, 0)
            bottom_rates = np.where(days < 60, bottom_rates, 0)
        top_hits = generator.binomial(top_total.astype(int), top_rates)
        bottom_hits = generator.binomial(bottom_total.astype(int), bottom_rates)
        hits = top_hits + bottom_hits
        weights = generator.gamma(2, 40 if identity == "shelling" else 10, DAYS)
        ribbons.append(
            pd.DataFrame(
                {
                    "date": dates,
                    "ribbon": identity,
                    "label": label,
                    "top_hits": top_hits,
                    "top_total": top_total,
                    "bottom_hits": bottom_hits,
                    "bottom_total": bottom_total,
                    "hits": hits,
                    "total": collected,
                    "hits_interactions": hits * weights,
                    "total_interactions": collected * 15,
                    "faded": identity == "grain",
                },
            ),
        )
    engaged_top = sum(frame["top_hits"] for frame in ribbons)
    engaged_bottom = sum(frame["bottom_hits"] for frame in ribbons)
    days = pd.DataFrame(
        {
            "date": dates,
            "collected": collected,
            "top_total": top_total,
            "top_engaged": np.minimum(engaged_top, top_total),
            "bottom_total": bottom_total,
            "bottom_engaged": np.minimum(engaged_bottom, bottom_total),
            "collected_interactions": collected * 15,
            "top_total_interactions": top_total * 15,
            "top_engaged_interactions": np.minimum(engaged_top, top_total) * 30,
            "bottom_total_interactions": bottom_total * 15,
            "bottom_engaged_interactions": np.minimum(engaged_bottom, bottom_total)
            * 20,
        },
    )
    return days, pd.concat(ribbons, ignore_index=True)


COLORS = {
    "rebate": "#c26201",
    "talks": "#0a46a2",
    "shelling": "#da1d69",
    "grain": "#505114",
}


def geometry(**options):
    days, ribbons = sample()
    return drift_geometry(
        days,
        ribbons,
        top_label="Northland state media",
        bottom_label="everyone else",
        top_color="#123436",
        bottom_color="#4f6567",
        colors=COLORS,
        **options,
    )


def by_id(drawn):
    return {shape.ribbon: shape for shape in drawn.ribbons}


def test_smoothing_keeps_level_series_level_up_to_the_ends():
    # Renormalized at the ends: a constant stays constant, edges included.
    assert np.allclose(smooth(np.full(30, 4.0), 3), 4.0)
    # A missing day takes its neighbors' mean rather than pulling them down.
    holed = np.full(30, 4.0)
    holed[10] = np.nan
    assert np.allclose(smooth(holed, 2), 4.0)
    # About the count in reach: mean x window.
    spike = np.zeros(41)
    spike[20] = 10
    assert smooth(spike, 2)[20] * window(2) == pytest.approx(10, rel=0.01)


def test_two_or_more_empty_days_are_a_gap_one_is_just_quiet():
    collected = np.array([5, 0, 5, 0, 0, 0, 5, 0, 0])
    assert gap_days(collected).tolist() == [
        False,
        False,
        False,
        True,
        True,
        True,
        False,
        True,
        True,
    ]


def test_ribbons_lean_toward_the_pole_they_are_more_common_in():
    shapes = by_id(geometry())
    middle = DAYS // 3
    assert shapes["rebate"].center[middle] > 0.3  # top: 10% against 2%
    # Bottom: 1% against 5% (a top pole of about 20 a day finds the 1%
    # only now and then, so its height wanders).
    assert shapes["talks"].center[middle] < -0.1
    # Rates, not counts: the bottom pole is five times the top's size, yet
    # a claim as common on both sides sits near the middle.
    assert abs(shapes["grain"].center[30]) < 0.25
    for shape in shapes.values():
        drawn = shape.center[np.isfinite(shape.center)]
        assert (np.abs(drawn) <= BAND + 1e-9).all()


def test_a_burst_starts_on_one_side_and_drifts_to_the_middle():
    shelling = by_id(geometry())["shelling"]
    assert shelling.center[148] > shelling.center[162]  # spreading down
    assert np.isnan(shelling.center[20])  # not yet raised: not drawn
    # Its thickness peaks with the burst.
    assert 145 <= shelling.peak <= 160


def test_nothing_is_drawn_in_a_gap_and_gaps_are_reported():
    drawn = geometry()
    (start, end), *_ = drawn.gaps
    assert start == START + pd.Timedelta(days=OUTAGE[0])
    assert end == START + pd.Timedelta(days=OUTAGE[-1] + 1)
    for shape in drawn.ribbons:
        assert np.isnan(shape.center[list(OUTAGE)]).all()
    for pole in drawn.poles.values():
        assert np.isnan(pole.values[list(OUTAGE)]).all()
    assert (drawn.collected[list(OUTAGE)] == 0).all()


def test_thickness_and_poles_share_their_scales():
    drawn = geometry()
    thickest = max(
        np.nanmax(shape.upper - shape.lower)
        for shape in drawn.ribbons
        if np.isfinite(shape.center).any()
    )
    assert thickest == pytest.approx(RIBBON_MOST)
    reaches = [np.nanmax(pole.reach) for pole in drawn.poles.values()]
    assert max(reaches) == pytest.approx(POLE_REACH)


def test_proportion_is_per_thousand_collected_count_is_per_day():
    proportion = by_id(geometry())["rebate"]
    count = by_id(geometry(measure="count"))["rebate"]
    middle = DAYS // 3
    # About 3.3% of what's collected (10% of a sixth, 2% of the rest)...
    assert 25 < proportion.value[middle] < 45
    # ...of about 120 a day: three or four documents.
    assert 2 < count.value[middle] < 6


def test_faded_ribbons_and_thin_stretches():
    shapes = by_id(geometry())
    assert shapes["grain"].faded and not shapes["rebate"].faded
    # The top pole's 20 a day is thick enough for a 7-day window.
    assert not shapes["rebate"].thin[DAYS // 3]
    thin = by_id(geometry(min_documents=1000))["rebate"]
    assert thin.thin[DAYS // 3]


def test_emphasized_ribbons_are_outlined_and_starred_not_recolored():
    pytest.importorskip("plotly")
    from sifti.drift import EMPHASIS_GLYPH, EMPHASIS_WIDTH, DriftChart

    days, ribbons = sample()
    marked = ribbons.assign(emphasized=ribbons["ribbon"] == "rebate")
    shapes = by_id(geometry())
    assert not shapes["rebate"].emphasized
    figure = DriftChart(days, marked, top_label="state media", bottom_label="rest")
    legend = [trace for trace in figure.data if trace.showlegend]
    rebate = next(trace for trace in legend if "Sanctions hurt" in trace.name)
    talks = next(trace for trace in legend if "Ceasefire" in trace.name)
    assert rebate.name.startswith(f"<b>{EMPHASIS_GLYPH} 1 · ")
    assert rebate.line.width == EMPHASIS_WIDTH and talks.line.width == 0
    plain = DriftChart(days, ribbons, top_label="state media", bottom_label="rest")
    same = next(
        trace
        for trace in plain.data
        if trace.showlegend and "Sanctions hurt" in trace.name
    )
    assert rebate.fillcolor == same.fillcolor  # its own color, unchanged
    labels = [annotation.text for annotation in figure.layout.annotations]
    assert any(text.startswith(f"<b>{EMPHASIS_GLYPH} 1 ") for text in labels)


def test_impact_mode_splits_ribbons_at_their_centers():
    shapes = by_id(geometry(impact=True))
    shelling = shapes["shelling"]
    at = shelling.peak
    assert shelling.upper[at] == pytest.approx(shelling.center[at])
    assert shelling.interactions_upper[at] > shelling.center[at]
    assert shelling.lower[at] < shelling.center[at]
    # Viral: its interactions outweigh its documents, on their one scale,
    # within the cap.
    above = shelling.interactions_upper[at] - shelling.center[at]
    below = shelling.center[at] - shelling.lower[at]
    assert above > below
    assert above <= INTERACTIONS_MOST / 2 + 1e-9
    # Interactions need their columns.
    days, ribbons = sample()
    with pytest.raises(ValueError, match="hits_interactions"):
        drift_geometry(
            days,
            ribbons.drop(columns=["hits_interactions"]),
            top_label="t",
            bottom_label="b",
            top_color="#000000",
            bottom_color="#777777",
            colors={},
            impact=True,
        )


def test_labels_at_the_right_edge_never_overlap():
    drawn = geometry()
    labeled = dict(drawn.right_labels)
    assert set(labeled) == {"rebate", "talks", "shelling"}  # grain ended
    places = sorted(labeled.values())
    assert all(b - a >= 0.17 - 1e-9 for a, b in zip(places, places[1:], strict=False))
    assert by_id(drawn)["grain"].peak < 60  # its key, at its peak


def test_long_labels_wrap_to_two_lines_and_say_they_were_cut():
    text = "Sanctions on Northland's banks hurt Europe's exporters far more"
    wrapped = wrap_label(text)
    lines = wrapped.split("<br>")
    assert len(lines) == 2 and lines[-1].endswith("…")
    assert wrap_label("Short") == "Short"


def test_the_chart_draws_with_plotly():
    pytest.importorskip("plotly")
    from sifti.drift import DriftChart

    days, ribbons = sample()
    figure = DriftChart(
        days,
        ribbons,
        top_label="Northland state media",
        bottom_label="everyone else",
        events=[{"date": "2026-04-28", "text": "Shelling reported"}],
        impact=True,
    )
    names = [
        trace.name
        for trace in figure.data
        if trace.showlegend and trace.legend != "legend2"
    ]
    assert names[0].startswith("1 · Sanctions hurt Europe")
    assert len(names) == 4
    texts = [annotation.text for annotation in figure.layout.annotations]
    assert any("Northland state media" in text for text in texts)
    # The event, in the key beneath (sifti.events), not on the plot.
    keyed = [
        trace.name
        for trace in figure.data
        if trace.legend == "legend2" and trace.showlegend
    ]
    assert keyed == ["1 Shelling reported (Apr 28, 2026)"]
    assert "Shelling reported" not in texts
    # A click on a ribbon reads its identity (its hover line's click data).
    clicked = {
        trace.customdata[0][0] for trace in figure.data if trace.customdata is not None
    }
    assert clicked == set(ribbons["ribbon"].astype(str))


def test_the_legend_sits_above_the_plot_clear_of_the_dates():
    """Below the plot, the legend ran into the collection strip's dates (the
    gallery's pictures showed it); above, where the template puts every
    chart's legend, with room kept for it."""
    pytest.importorskip("plotly")
    from sifti.drift import DriftChart
    from sifti.style import LEGEND_SPACE

    days, ribbons = sample()
    figure = DriftChart(days, ribbons, top_label="state media", bottom_label="rest")
    template = figure.layout.template.layout.legend
    # The chart leaves the legend where the template puts it: on the top edge.
    assert figure.layout.legend.y is None and figure.layout.legend.yanchor is None
    assert (template.y, template.yanchor) == (1.0, "bottom")
    without = DriftChart(days, ribbons.iloc[0:0], top_label="a", bottom_label="b")
    assert figure.layout.margin.t == without.layout.margin.t + LEGEND_SPACE


def test_borders_set_the_drift_apart_from_the_legend_strip_and_dates():
    """A line in the page's text color along the ceiling and the floor, and
    one between the collection strip's bars and its dates (Scott: they ran
    together), each spanning the data alone, not the labels' room beyond."""
    pytest.importorskip("plotly")
    from sifti.drift import DriftChart
    from sifti.theme import DARK, LIGHT, Theme, use_theme

    days, ribbons = sample()
    for app in (LIGHT, DARK):
        with use_theme(Theme(app=app)):
            figure = DriftChart(days, ribbons, top_label="a", bottom_label="b")
        # The data's days: the strip's bars, one a day.
        strip = next(trace for trace in figure.data if trace.type == "bar")
        dates = pd.DatetimeIndex(pd.to_datetime(list(strip.x)))
        borders = [
            shape
            for shape in figure.layout.shapes
            if shape.type == "line"
            and shape.y0 == shape.y1
            and shape.line.color == app.text
        ]
        ceiling_and_floor = {shape.y0: shape for shape in borders if shape.y0 != 0}
        assert set(ceiling_and_floor) == {1, -1}, app.name
        for shape in ceiling_and_floor.values():
            assert pd.Timestamp(shape.x0) == dates[0]
            assert pd.Timestamp(shape.x1) == dates[-1]
        (foot,) = [shape for shape in borders if shape.y0 == 0]
        assert foot.yref.startswith("y2")  # the strip's, under its bars
        assert pd.Timestamp(foot.x0) < dates[0] and pd.Timestamp(foot.x1) > dates[-1]
        assert pd.Timestamp(foot.x1) - pd.Timestamp(foot.x0) < (
            dates[-1] - dates[0] + pd.Timedelta(days=2)
        )


def test_the_date_axis_ends_where_the_data_does():
    """Left to Plotly, the axis ran on past the last day, with ticks (a "May
    2026" after the data ended) and the dashed middle line; now it spans
    the data, half a day past each end for the strip's outer bars."""
    pytest.importorskip("plotly")
    from sifti.drift import DriftChart

    days, ribbons = sample()
    figure = DriftChart(days, ribbons, top_label="a", bottom_label="b")
    strip = next(trace for trace in figure.data if trace.type == "bar")
    dates = pd.to_datetime(list(strip.x))
    half_day = pd.Timedelta(hours=12)
    for axis in (figure.layout.xaxis, figure.layout.xaxis2):
        start, end = (pd.Timestamp(value) for value in axis.range)
        assert (start, end) == (dates.min() - half_day, dates.max() + half_day)


def test_the_drift_chart_asks_for_emphasis_and_names_labels_for_their_ribbons():
    """sifti.js fades the other ribbons as one is hovered (by trace, legend
    entry, or label): the chart asks in its meta, and each label (the
    right-edge ones and the peak keys) carries its ribbon's legend group."""
    pytest.importorskip("plotly")
    from sifti.drift import DriftChart

    days, ribbons = sample()
    figure = DriftChart(days, ribbons, top_label="a", bottom_label="b")
    assert figure.layout.meta["sifti"]["emphasis"] is True
    groups = {trace.legendgroup for trace in figure.data if trace.legendgroup}
    named = [note for note in figure.layout.annotations if note.name]
    assert named and {note.name for note in named} <= groups
    for note in named:
        key = note.name.removeprefix("ribbon-")
        assert note.text.startswith(f"<b>{key}</b>")  # its own ribbon's label


def with_strays(days: pd.DataFrame) -> pd.DataFrame:
    """The sample's days with two stray documents far outside them: one a
    year early, one five months late (each a sliver beyond a long gap)."""
    strays = pd.DataFrame(
        {
            "date": [START - pd.Timedelta(days=365), START + pd.Timedelta(days=330)],
            "collected": [1.0, 1.0],
        },
    )
    return pd.concat([strays.iloc[:1], days, strays.iloc[1:]], ignore_index=True)


def test_the_span_of_interest_trims_thin_stretches_beyond_gaps_at_either_end():
    days, _ = sample()
    first, last = span_of_interest(with_strays(days))
    assert first == START and last == START + pd.Timedelta(days=DAYS - 1)
    # The week-long outage inside isn't trimmed: what's on either side of it
    # holds far more than 1% of the documents.
    assert span_of_interest(days) == (first, last)
    # Nothing thin enough at either end: every day.
    every = span_of_interest(with_strays(days), least_share=0)
    assert every[0] == START - pd.Timedelta(days=365)
    assert span_of_interest(days.iloc[0:0]) is None


def test_a_span_draws_its_days_smoothed_over_every_day_and_scaled_to_them():
    whole = geometry()
    span = (START + pd.Timedelta(days=100), START + pd.Timedelta(days=170))
    cut = geometry(span=span)
    assert cut.dates[0] == span[0] and cut.dates[-1] == span[1]
    assert len(cut.dates) == 71 and len(cut.collected) == 71
    for shape in cut.ribbons:
        assert len(shape.center) == len(shape.upper) == len(shape.thin) == 71
    # Heights smoothed over every day: the same as the whole chart's there.
    shelling = by_id(cut)["shelling"]
    whole_shelling = by_id(whole)["shelling"]
    assert np.allclose(
        shelling.center,
        whole_shelling.center[100:171],
        equal_nan=True,
    )
    # Thicknesses scaled to what's drawn: the thickest within it reaches the
    # most a ribbon may (the burst, at day 150, is inside).
    widest = max(
        float(np.nanmax(shape.upper - shape.lower))
        for shape in cut.ribbons
        if np.isfinite(shape.center).any()
    )
    assert widest == pytest.approx(RIBBON_MOST)
    assert not cut.gaps  # the outage (days 70 to 76) is outside the span
    assert geometry(span=(START - pd.Timedelta(days=900), None)).dates.equals(
        whole.dates,
    )
