"""Effect planes: two effects, each measured against the rest, one point per
(series, item). Which categories bring something up more than the others,
and, when they do, lean one way more than the others?

    EffectPlane(
        frame,
        x="lean",                # an effect against the rest: a log odds ratio
        y="reach",
        item="country",          # each point's label
        series="topic",          # colored by
        size="engaged",          # area
        x_significant="lean_significant",
        y_significant="reach_significant",
        y_floor="reach_floor",   # values that are lower bounds
        x_line_label="leans like the rest",
        y_line_label="reaches it like the rest",
    )

How a point reads:

- Where it sits: right of the vertical line, more x than the rest; above the
  horizontal line, more y. Effects are symmetric around 0 (a log odds ratio
  of 0 is "like the rest"), so the axes are too.
- Its size: the size column, by area (diameter 8 + 26 * sqrt(v / max)), so a
  point twice the count looks twice as big, not four times.
- Filled, if its effect survives correction on either axis; hollow, if on
  neither (the effect may be noise). Fills are translucent (0.45), so
  overlapping points both show.
- A triangle instead of a circle: a floor (the true value is at least this
  much), pointing the way it could go: up for y, right for x, up-right for
  both.
- Labeled: the significant points first (strongest effect first), then the
  largest, `labels` in all (14), so the chart names what matters without
  turning into a word cloud.
- Emphasized: the series (or, without a series column, the items) the
  caller marks (those the person pinned, say) are drawn bold: each point
  ringed in the page's text color, its label bold, starred, and named
  ahead of the rest, its legend entry starred. Weight and a glyph, never a
  color, so the series' colors keep meaning what they mean.

percent=True draws shares rather than effects (raw values on both axes, as
percentages), with the lines wherever the caller puts them (x_line, y_line:
a share of 0.5 on one axis, the overall share on the other, say).

Click data: [item, series] (series omitted without a series column).
"""

from __future__ import annotations

import math
from collections.abc import Collection, Sequence
from typing import Any, Unpack

import pandas as pd
import plotly.graph_objects as go

from .colors import ConceptColors, assign_concept_colors, current_concept_colors
from .i18n import tr
from .style import StyleKwargs, apply_style, with_legend_space
from .theme import current_theme, with_alpha

SMALLEST = 8  # a point's diameter at the smallest size, in pixels
LARGEST_GROWTH = 26  # how much more the largest point's diameter is
UNSIZED = 12  # every point's diameter, without a size column
FILL_OPACITY = 0.45
LABELS = 14  # points labeled, at most
EMPHASIS_LINE = 2.5  # an emphasized point's ring, in pixels (others' are 1.5)
EMPHASIS_GLYPH = "★"  # before an emphasized point's label and legend entry
AXIS_ROOM = 1.15  # an effects axis reaches this far past its farthest point
REFERENCE_LINE_WIDTH = 1.5  # px: the lines at even odds, solid


def point_sizes(values: Sequence[float] | pd.Series) -> list[float]:
    """Marker diameters for a size column, by area: 8 pixels plus up to 26,
    by the square root of each value's share of the largest. Missing or
    non-positive values get the smallest size."""
    numbers = [
        float(value) if value is not None and value == value else 0.0
        for value in values
    ]
    largest = max(numbers, default=0.0)
    if largest <= 0:
        return [float(SMALLEST)] * len(numbers)
    return [
        SMALLEST + LARGEST_GROWTH * math.sqrt(max(value, 0.0) / largest)
        for value in numbers
    ]


def floor_symbol(x_floor: bool, y_floor: bool, filled: bool) -> str:
    """A point's plotly symbol: a circle, or for a floor a triangle pointing
    the way the true value could go (up for y, right for x, up-right for
    both); hollow ("-open") unless it's filled."""
    if x_floor and y_floor:
        shape = "triangle-ne"
    elif y_floor:
        shape = "triangle-up"
    elif x_floor:
        shape = "triangle-right"
    else:
        shape = "circle"
    return shape if filled else f"{shape}-open"


def labeled_points(
    frame: pd.DataFrame,
    *,
    x: str,
    y: str,
    significant: pd.Series,
    sizes: Sequence[float],
    limit: int = LABELS,
    first: pd.Series | None = None,
) -> set[Any]:
    """The index labels of the points to name: the significant ones first,
    strongest effect first, then the largest, `limit` in all; points
    marked in `first` (emphasized ones) ahead of all, in the same order."""
    strength = frame[[x, y]].abs().max(axis=1)
    order = pd.DataFrame(
        {
            "first": (
                first.astype(bool)
                if first is not None
                else pd.Series(False, index=frame.index)
            ),
            "significant": significant.astype(bool),
            "strength": strength,
            "size": list(sizes),
        },
        index=frame.index,
    )
    pieces = []
    for part in (order[order["first"]], order[~order["first"]]):
        pieces.append(
            part[part["significant"]].sort_values("strength", ascending=False),
        )
        pieces.append(part[~part["significant"]].sort_values("size", ascending=False))
    ranked = pd.concat(pieces)
    return set(ranked.index[: max(limit, 0)])


def EffectPlane(  # noqa: N802  (a chart, as sifti's others)
    data: pd.DataFrame,
    *,
    x: str,
    y: str,
    item: str,
    series: str | None = None,
    size: str | None = None,
    x_significant: str | None = None,
    y_significant: str | None = None,
    x_floor: str | None = None,
    y_floor: str | None = None,
    hover: Sequence[str] = (),
    x_title: str | None = None,
    y_title: str | None = None,
    size_title: str | None = None,
    x_line: float | None = 0.0,
    y_line: float | None = 0.0,
    x_line_label: str | None = None,
    y_line_label: str | None = None,
    percent: bool = False,
    labels: int = LABELS,
    legend_title: str | None = None,
    colors: ConceptColors | None = None,
    emphasized: Collection[Any] = (),
    **style: Unpack[StyleKwargs],
) -> go.Figure:
    """Two effects of each (series, item), against the rest, as a plane (see
    the module's notes).

    data: one row per point. x, y: its two effects (or, with percent=True,
    shares). item: its label. series: what colors it (a legend entry each).
    size: what sizes it. x_significant, y_significant: boolean columns,
    whether each effect survives correction (a point is filled if either
    does). x_floor, y_floor: boolean columns, whether each value is a lower
    bound. hover: more columns for each point's hover text. emphasized:
    series values (or, without a series, items) to draw bold (see the
    module's notes).

    x_line, y_line: where the reference lines cross each axis (0, "like the
    rest", for effects; None for none), solid lines labeled x_line_label
    (inside the plot's top, right of the vertical line) and y_line_label
    (inside the plot's right end, just above the horizontal one). Rows missing x or y aren't drawn.

    Arguments: x_line_label: the label inside the plot's top, beside the vertical
    line (x at zero);
    y_line_label: the label inside the plot's right end, just above the
    horizontal line (y at zero).
    """
    theme = current_theme(style.get("theme"))
    frame = data.dropna(subset=[x, y]).copy()
    if series is not None:
        frame[series] = frame[series].astype(str)

    def flags(column: str | None) -> pd.Series:
        if column is None:
            return pd.Series(False, index=frame.index)
        return frame[column].fillna(False).astype(bool)

    x_marked, y_marked = flags(x_significant), flags(y_significant)
    significant = x_marked | y_marked
    x_floors, y_floors = flags(x_floor), flags(y_floor)
    sizes = (
        point_sizes(frame[size]) if size is not None else [float(UNSIZED)] * len(frame)
    )
    frame["_sifti_size"] = sizes
    marked = {str(value) for value in emphasized}
    bold = frame[series if series is not None else item].astype(str).isin(marked)
    named = labeled_points(
        frame,
        x=x,
        y=y,
        significant=significant,
        sizes=sizes,
        limit=labels,
        first=bold,
    )
    groups = (
        [(name, frame[frame[series] == name]) for name in pd.unique(frame[series])]
        if series is not None
        else [(None, frame)]
    )
    palette = _palette([name for name, _ in groups if name is not None], colors, theme)
    figure = go.Figure()
    for name, rows in groups:
        color = palette.get(name, theme.app.marks)
        filled = significant.loc[rows.index]
        figure.add_trace(
            go.Scatter(
                x=rows[x],
                y=rows[y],
                mode="markers+text",
                name=(
                    ""
                    if name is None
                    else f"{EMPHASIS_GLYPH} {name}" if name in marked else name
                ),
                text=[
                    _label(label, bold[index]) if index in named else ""
                    for index, label in zip(rows.index, rows[item], strict=True)
                ],
                textposition="top center",
                textfont={"size": 11, "color": theme.app.text},
                marker={
                    "size": list(rows["_sifti_size"]),
                    "symbol": [
                        floor_symbol(x_floors[index], y_floors[index], filled[index])
                        for index in rows.index
                    ],
                    # Filled: translucent, so overlaps show; hollow: an
                    # outline in the solid color (plotly draws an open
                    # symbol's outline in its color).
                    "color": [
                        with_alpha(color, FILL_OPACITY) if filled[index] else color
                        for index in rows.index
                    ],
                    "line": _ring(color, bold.loc[rows.index], theme.app.text),
                },
                customdata=(
                    [[label, name] for label in rows[item]]
                    if name is not None
                    else [[label] for label in rows[item]]
                ),
                hovertext=[
                    _hover(
                        rows.loc[index],
                        x=x,
                        y=y,
                        item=item,
                        series=series,
                        size=size,
                        hover=hover,
                        titles=(x_title or x, y_title or y, size_title or size),
                        marked=(x_marked[index], y_marked[index]),
                        floors=(x_floors[index], y_floors[index]),
                        percent=percent,
                    )
                    for index in rows.index
                ],
                hoverinfo="text",
                showlegend=name is not None,
            ),
        )
    _reference_lines(
        figure,
        theme,
        x_line=x_line,
        y_line=y_line,
        x_line_label=x_line_label,
        y_line_label=y_line_label,
    )
    figure.update_layout(
        xaxis=_axis(frame[x], x_title, percent, x_line),
        yaxis=_axis(frame[y], y_title, percent, y_line),
        showlegend=series is not None,
        legend={"title": {"text": legend_title or ""}},
    )
    return apply_style(figure, with_legend_space(style, series is not None))


def _ring(color: str, bold: pd.Series, ink: str) -> dict[str, Any]:
    """A series' points' outlines: in its color, 1.5 px; emphasized points
    ringed in `ink` (the page's text color), heavier, point by point."""
    if not bold.any():
        return {"color": color, "width": 1.5}
    return {
        "color": [ink if marked else color for marked in bold],
        "width": [EMPHASIS_LINE if marked else 1.5 for marked in bold],
    }


def _label(label: Any, emphasized: bool) -> str:
    """A point's label: bold and starred when emphasized."""
    return f"<b>{EMPHASIS_GLYPH} {label}</b>" if emphasized else str(label)


def _palette(
    names: list[str],
    colors: ConceptColors | None,
    theme: Any,
) -> dict[str, str]:
    """Each series' color: the screen's concept colors, else assigned."""
    if not names:
        return {}
    assigned = current_concept_colors(colors) or assign_concept_colors(
        names,
        theme=theme,
    )
    return assigned.for_plotly(names)


def _axis(
    values: pd.Series,
    title: str | None,
    percent: bool,
    line: float | None,
) -> dict[str, Any]:
    """An axis: shares as percentages, 0 to 100%; effects symmetric around
    their line (0), with room past the farthest point."""
    axis: dict[str, Any] = {"title": {"text": title or ""}, "zeroline": False}
    if percent:
        axis.update(tickformat=".0%", range=[-0.02, 1.02])
        return axis
    center = line or 0.0
    reach = max((abs(float(value) - center) for value in values), default=0.0)
    reach = max(reach * AXIS_ROOM, 1.0)  # never narrower than ±1
    axis["range"] = [center - reach, center + reach]
    return axis


def _reference_lines(
    figure: go.Figure,
    theme: Any,
    *,
    x_line: float | None,
    y_line: float | None,
    x_line_label: str | None,
    y_line_label: str | None,
) -> None:
    """The lines a point is read against: solid and a little heavy, in the
    theme's muted text color, since every point is read by which side of
    them it falls on (dashed, they looked unfinished). The vertical line's
    label sits just inside the plot's top edge, right of the line: above the
    plot it shared the strip where the legend goes, and overlapped it. The
    horizontal line's label sits just above the line at the plot's right end,
    reading across: turned to run up the plot's right edge, outside it, a
    long label ("reaches it like the rest") was cut off by the margin.

    The labels are annotations placed here, anchor by anchor, rather than
    through add_vline's annotation_position, so where they go is written in
    sifti and can be tested.
    """
    line = {"color": theme.app.muted_text, "width": REFERENCE_LINE_WIDTH}
    font = {"color": theme.app.muted_text, "size": 11}
    if x_line is not None:
        figure.add_vline(x=x_line, line=line)
        if x_line_label:  # no label, no annotation (an empty one takes a hover)
            figure.add_annotation(
                text=x_line_label,
                font=font,
                showarrow=False,
                x=x_line,
                xref="x",
                xanchor="left",
                xshift=4,  # clear of the line
                y=1,
                yref="y domain",
                yanchor="top",
            )
    if y_line is not None:
        figure.add_hline(y=y_line, line=line)
        if y_line_label:
            figure.add_annotation(
                text=y_line_label,
                font=font,
                showarrow=False,
                x=1,
                xref="x domain",
                xanchor="right",
                xshift=-4,  # clear of the plot's edge
                y=y_line,
                yref="y",
                yanchor="bottom",
                yshift=2,  # clear of the line
            )


def _hover(
    row: pd.Series,
    *,
    x: str,
    y: str,
    item: str,
    series: str | None,
    size: str | None,
    hover: Sequence[str],
    titles: tuple[str, str, str | None],
    marked: tuple[bool, bool],
    floors: tuple[bool, bool],
    percent: bool,
) -> str:
    """A point's hover text: what it is, then each effect (marked when it
    survives correction, "at least" when it's a floor), its size, and any
    more columns asked for."""
    heading = str(row[item]) if series is None else f"{row[item]} · {row[series]}"
    lines = [f"<b>{heading}</b>"]
    for column, title, survives, floor in (
        (x, titles[0], marked[0], floors[0]),
        (y, titles[1], marked[1], floors[1]),
    ):
        value = float(row[column])
        shown = f"{value:.0%}" if percent else f"{value:+.2f}"
        if floor:
            shown = tr("at least {value}", value=shown)
        note = f" ({tr('significant')})" if survives else ""
        lines.append(f"{title}: {shown}{note}")
    if size is not None:
        lines.append(f"{titles[2]}: {row[size]:,.0f}")
    for column in hover:
        lines.append(f"{column}: {row[column]}")
    return "<br>".join(lines)


__all__ = [
    "LABELS",
    "EffectPlane",
    "floor_symbol",
    "labeled_points",
    "point_sizes",
]
