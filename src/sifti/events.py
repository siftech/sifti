"""Key events on time charts: landmarks (an invasion, an election, a report)
drawn on a chart's dates, so what changes around them can be read against
them. DriftChart, TimelineHistogram, and TimelineDensity take them as
`events=`, a list of mappings:

    {"date": "2022-02-24", "label": "Invasion begins"}
    {"date": "2022-08-29", "end": "2022-10-01", "label": "Kharkiv counteroffensive",
     "note": "Ukraine retakes most of Kharkiv oblast"}

How they're drawn:

- An event without `end` is an instant: a dotted line across the plot. One
  with `end` is a span: a faint band from its date to its end.
- Each has a small numbered marker on a lane at the foot of the plot (on a
  span, at its middle), numbered by date; hovering it says its label, its
  dates, and its note.
- Their labels are in a key of their own beneath the chart ("Key events",
  plotly's second legend), never on the plot, so they can't crowd it or the
  chart's own legend above. Clicking an entry hides or shows its event.
  Charts stacked as one (timelines sharing a time axis) can key them under
  the last alone (key=False on the others: markers still say them on hover).
- Only events within the chart's dates are drawn (a span, if it overlaps
  them, cut to them), and none at all for none given.
- One quiet color for all (the theme's muted text by default), so they never
  compete with the data's colors.

The events ride on an axis of their own (0 to 1 up the plot, hidden),
overlaying the chart's, so they span the plot whatever its values.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import pandas as pd

from .i18n import tr
from .theme import with_alpha

EVENT_AXIS = 98  # the events' own y axis (yaxis98), overlaying the chart's
LANE = 0.035  # the markers' height up the plot (0 to 1)
MARKER_SIZE = 15
BAND_OPACITY = 0.12
KEY_Y = -0.14  # the key's top, below the plot (a share of the plot's height)


@dataclass(frozen=True)
class KeyEvent:
    """An event, read: its number (by date, from 1), first day, last day (None
    for an instant), label, and note."""

    number: int
    date: pd.Timestamp
    end: pd.Timestamp | None
    label: str
    note: str = ""

    @property
    def when(self) -> str:
        """Its dates, as the key and hover say them ("Feb 24, 2022", or
        "Aug 29, 2022 – Oct 1, 2022")."""
        if self.end is None:
            return _said(self.date)
        return f"{_said(self.date)} – {_said(self.end)}"


def _said(day: pd.Timestamp) -> str:
    """A day as "Feb 24, 2022" (on every platform: no %-d)."""
    return f"{day:%b} {day.day}, {day.year}"


def _day(value: Any) -> pd.Timestamp:
    """A date as a day, without a time zone (charts' axes may be in UTC)."""
    stamp = pd.Timestamp(value)
    if stamp.tzinfo is not None:
        stamp = stamp.tz_convert(None)
    return stamp.normalize()


def key_events(events: Sequence[Mapping[str, Any]] | None) -> list[KeyEvent]:
    """Events as given (date, end, label or text, note), read, sorted by
    date, and numbered. An event without a readable date is left out; an end
    before its date makes it an instant."""
    read = []
    for event in events or ():
        try:
            date = _day(event["date"])
        except (KeyError, TypeError, ValueError):
            continue
        end = None
        if event.get("end") not in (None, ""):
            try:
                end = _day(event["end"])
            except (TypeError, ValueError):
                end = None
        if end is not None and end <= date:
            end = None
        label = str(event.get("label") or event.get("text") or "").strip()
        read.append((date, end, label or date.strftime("%Y-%m-%d"), event))
    read.sort(key=lambda found: found[0])
    return [
        KeyEvent(
            number=number,
            date=date,
            end=end,
            label=label,
            note=str(event.get("note") or "").strip(),
        )
        for number, (date, end, label, event) in enumerate(read, start=1)
    ]


def within(events: list[KeyEvent], first: Any, last: Any) -> list[KeyEvent]:
    """The events on a chart's dates (first to last, inclusive): an instant
    on them, a span overlapping them."""
    low, high = _day(first), _day(last)
    return [
        event
        for event in events
        if (event.end or event.date) >= low and event.date <= high
    ]


def add_key_events(
    figure: Any,
    events: Sequence[Mapping[str, Any]] | None,
    *,
    span: Sequence[Any],
    theme: Any,
    color: str | None = None,
    xaxis: str = "x",
    yaxis: str = "y",
    key: bool = True,
    key_y: float = KEY_Y,
) -> list[KeyEvent]:
    """The events within span (the chart's first and last dates) drawn on
    figure, over its xaxis and yaxis (the plot's), with their key beneath
    (key=False: none, for a chart stacked above another that keys them):
    see the module's notes. Returns those drawn."""
    if not events or len(span) != 2:
        return []
    shown = within(key_events(events), span[0], span[1])
    if not shown:
        return []
    low, high = _day(span[0]), _day(span[1])
    color = color or theme.app.muted_text
    axis = f"y{EVENT_AXIS}"
    layout: dict[str, Any] = {
        f"yaxis{EVENT_AXIS}": {
            "overlaying": yaxis,
            "range": [0, 1],
            "visible": False,
            "fixedrange": True,
        },
    }
    if key:
        layout["legend2"] = {
            "title": {"text": tr("Key events")},
            "orientation": "h",
            "x": 0,
            "xanchor": "left",
            "y": key_y,
            "yanchor": "top",
            "font": {"size": 11, "color": theme.app.text},
            "bgcolor": "rgba(0,0,0,0)",
            "itemclick": "toggle",
            "itemdoubleclick": "toggleothers",
        }
    figure.update_layout(layout)
    import plotly.graph_objects as go  # sifti[charts]

    for event in shown:
        group = f"key-event-{event.number}"
        common = {
            "xaxis": xaxis,
            "yaxis": axis,
            "legend": "legend2",
            "legendgroup": group,
        }
        if event.end is None:
            middle = event.date
            figure.add_trace(
                go.Scatter(
                    x=[event.date, event.date],
                    y=[0, 1],
                    mode="lines",
                    line={"color": color, "width": 1, "dash": "dot"},
                    hoverinfo="skip",  # the marker says it
                    showlegend=False,
                    **common,
                ),
            )
        else:
            first, last = max(event.date, low), min(event.end, high)
            middle = first + (last - first) / 2
            figure.add_trace(
                go.Scatter(
                    x=[first, last, last, first, first],
                    y=[0, 0, 1, 1, 0],
                    mode="lines",
                    fill="toself",
                    fillcolor=with_alpha(color, BAND_OPACITY),
                    line={"width": 0},
                    hoverinfo="skip",
                    showlegend=False,
                    **common,
                ),
            )
        hover = f"<b>{event.label}</b><br>{event.when}"
        if event.note:
            hover += f"<br>{event.note}"
        figure.add_trace(
            go.Scatter(
                x=[middle],
                y=[LANE],
                mode="markers+text",
                marker={
                    "size": MARKER_SIZE,
                    "color": color,
                    "line": {"width": 1, "color": theme.app.background},
                },
                text=[str(event.number)],
                textfont={"size": 9, "color": theme.app.background},
                textposition="middle center",
                name=f"{event.number} {event.label} ({event.when})",
                hovertext=[hover],
                hoverinfo="text",
                showlegend=key,
                **common,
            ),
        )
    return shown
