"""Key events on time charts (sifti.events): read, numbered by date, drawn
only within a chart's dates, as lines (instants) or bands (spans), each
with a numbered marker and an entry in a key beneath."""

import pandas as pd
import pytest

from sifti.events import EVENT_AXIS, add_key_events, key_events, within
from sifti.theme import current_theme

EVENTS = [
    {"date": "2022-04-03", "label": "Bucha reported", "note": "Images published"},
    {"date": "2022-02-24", "label": "Invasion begins"},
    {"date": "2022-08-29", "end": "2022-10-01", "label": "Kharkiv counteroffensive"},
    {"date": "2014-03-18", "label": "Crimea annexed"},
    {"label": "No date: left out"},
]


def test_events_are_read_sorted_by_date_and_numbered():
    read = key_events(EVENTS)
    assert [event.label for event in read] == [
        "Crimea annexed",
        "Invasion begins",
        "Bucha reported",
        "Kharkiv counteroffensive",
    ]
    assert [event.number for event in read] == [1, 2, 3, 4]
    assert read[2].note == "Images published" and read[2].end is None
    assert read[3].when == "Aug 29, 2022 – Oct 1, 2022"
    assert read[1].when == "Feb 24, 2022"
    # An end before its date: an instant. The old {date, text} still reads.
    (backwards,) = key_events([{"date": "2022-05-02", "end": "2022-05-01"}])
    assert backwards.end is None and backwards.label == "2022-05-02"
    (old,) = key_events([{"date": "2022-05-02", "text": "Old style"}])
    assert old.label == "Old style"
    assert key_events(None) == []


def test_only_events_within_a_charts_dates_are_shown():
    read = key_events(EVENTS)
    shown = within(read, "2022-03-01", "2022-09-15")
    # Crimea (2014) and the invasion (before March) aren't; the span
    # overlapping the end is.
    assert [event.label for event in shown] == [
        "Bucha reported",
        "Kharkiv counteroffensive",
    ]
    assert within(read, "2023-01-01", "2023-12-31") == []
    # A chart's axis in UTC reads the same.
    utc = pd.Timestamp("2022-03-01", tz="UTC"), pd.Timestamp("2022-09-15", tz="UTC")
    assert within(read, *utc) == shown


def figure():
    go = pytest.importorskip("plotly.graph_objects")
    return go.Figure()


def test_drawn_as_lines_and_bands_with_markers_and_a_key_beneath():
    drawn = figure()
    shown = add_key_events(
        drawn,
        EVENTS,
        span=["2022-03-01", "2022-09-15"],
        theme=current_theme(),
    )
    assert [event.number for event in shown] == [3, 4]  # numbers kept by date
    keyed = [trace for trace in drawn.data if trace.showlegend]
    assert [trace.name for trace in keyed] == [
        "3 Bucha reported (Apr 3, 2022)",
        "4 Kharkiv counteroffensive (Aug 29, 2022 – Oct 1, 2022)",
    ]
    assert all(trace.legend == "legend2" for trace in drawn.data)
    assert all(trace.yaxis == f"y{EVENT_AXIS}" for trace in drawn.data)
    assert "Images published" in keyed[0].hovertext[0]
    band = next(trace for trace in drawn.data if trace.fill == "toself")
    # The span cut at the chart's last day.
    assert pd.Timestamp(max(band.x)) == pd.Timestamp("2022-09-15")
    line = next(
        trace for trace in drawn.data if trace.mode == "lines" and trace.fill is None
    )
    assert list(line.y) == [0, 1] and line.hoverinfo == "skip"
    # One group per event: its key entry hides its line or band too.
    assert {trace.legendgroup for trace in drawn.data} == {
        "key-event-3",
        "key-event-4",
    }
    # As plain data: plotly keeps a range as a tuple, and every legend2
    # property reads as present on its own objects.
    layout = drawn.to_dict()["layout"]
    assert list(layout[f"yaxis{EVENT_AXIS}"]["range"]) == [0, 1]
    assert layout["legend2"]["title"]["text"] == "Key events"


def test_nothing_is_drawn_without_events_or_outside_the_chart():
    for events, span in (
        ([], ["2022-01-01", "2022-12-31"]),
        (None, ["2022-01-01", "2022-12-31"]),
        (EVENTS, ["2030-01-01", "2030-12-31"]),
    ):
        drawn = figure()
        assert add_key_events(drawn, events, span=span, theme=current_theme()) == []
        assert list(drawn.data) == []


def test_timeline_charts_take_events():
    pytest.importorskip("plotly")
    from sifti.timeline import TimelineHistogram

    data = pd.DataFrame(
        {"published_date": pd.date_range("2022-02-01", periods=120, freq="D")},
    )
    drawn = TimelineHistogram(data, events=EVENTS)
    keyed = [
        trace.name
        for trace in drawn.data
        if trace.legend == "legend2" and trace.showlegend
    ]
    # Feb 1 to May 31: the invasion and Bucha; not Crimea, nor the span.
    assert keyed == [
        "2 Invasion begins (Feb 24, 2022)",
        "3 Bucha reported (Apr 3, 2022)",
    ]


def test_a_chart_stacked_above_another_can_leave_the_key_to_it():
    drawn = figure()
    shown = add_key_events(
        drawn,
        EVENTS,
        span=["2022-03-01", "2022-09-15"],
        theme=current_theme(),
        key=False,
    )
    assert len(shown) == 2 and drawn.data  # drawn, with markers' hover
    assert not any(trace.showlegend for trace in drawn.data)
    assert "legend2" not in drawn.to_dict()["layout"]
