"""Polar charts: a generic PolarChart, and RegardPolar for regard poles.

RegardPolar shows, per category (concept, term, campaign, ...), the share of its
mentions carrying each regard pole. Positive poles sit on one side of the circle
and negative poles on the other, with labels tinted blue and red, while the marks
are colored by category (color means one thing per chart; labels aren't marks).
"""

from __future__ import annotations

import math
import warnings
from collections.abc import Mapping, Sequence
from typing import Any, Literal, Unpack

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from .basic import draw_significance
from .clicks import ClickPayload, with_payloads
from .colors import (
    ConceptColors,
    assign_concept_colors,
    current_concept_colors,
    explicit_colors,
)
from .glyphs import GLYPH_HEIGHT, GLYPH_WIDTH
from .significance import Mark
from .style import (
    DEFAULT_HEIGHT,
    StyleKwargs,
    adopt_graph_size,
    apply_style,
    resolve_margin,
    with_automatic_margin,
)
from .theme import Theme, current_theme, with_alpha

# Positive poles first, then negative, so each half of the circle reads as one sign.
DEFAULT_POLAR_POLES: tuple[str, ...] = (
    "aided",
    "advocated",
    "helpful",
    "victimized",
    "opposed",
    "harmful",
)

# The radial axis rounds up to the first of these, so similar charts share scales.
NICE_RADII: tuple[float, ...] = (0.25, 0.5, 0.75, 1.0)


def snapped_radius(largest_value: float, snap: float | str = 0.1) -> float:
    """The largest value rounded up to the next `snap` step (0.26 -> 0.3 with
    0.1), or to the next nice radius with snap="quarters". Never zero, so an
    empty chart still has a circle."""
    if snap == "quarters":
        return nice_radius(largest_value)
    if not isinstance(snap, (int, float)) or snap <= 0:
        raise ValueError(f'snap must be a positive step or "quarters"; got {snap!r}')
    # A whisker of tolerance, so 0.3 stays 0.3 despite floating-point error.
    steps = max(1, math.ceil(largest_value / snap - 1e-9))
    return round(steps * snap, 10)


def nice_radius(largest_value: float, radii: Sequence[float] = NICE_RADII) -> float:
    """The smallest "nice" radius that fits `largest_value`.

    Values beyond every nice radius (e.g. raw counts) are returned unrounded,
    so nothing is ever clipped.
    """
    return next((radius for radius in radii if largest_value <= radius), largest_value)


def tangent_angle(degrees_clockwise_from_top: float) -> float:
    """Plotly textangle that sets a label along the circle at this position,
    flipped on the lower half so no label reads upside down."""
    angle = degrees_clockwise_from_top % 360
    if angle <= 90:
        return angle
    if angle >= 270:
        return angle - 360
    return angle - 180


def polar_label_offsets(
    angles: Sequence[float],
    *,
    ring_radius: float,
    gap: float,
) -> list[tuple[float, float]]:
    """Pixel offsets from the polar circle's center, just outside the circle,
    for labels at `angles` (degrees clockwise from the top): (right, up).

    In pixels, from the center (the plot area's middle, wherever the circle
    is inscribed), so a label sits on its spoke however wide the figure is
    drawn. A chart filling a panel is often much wider than tall, and its
    width isn't known when the figure is built: fractions of the plot area's
    width (polar_label_positions) put every label but the top and bottom
    one off to the sides.
    """
    distance = ring_radius + gap
    return [
        (
            distance * math.sin(math.radians(angle)),
            distance * math.cos(math.radians(angle)),  # up is positive
        )
        for angle in angles
    ]


def polar_label_positions(
    angles: Sequence[float],
    *,
    width: int,
    height: int,
    margin: Mapping[str, int],
    gap: float,
) -> list[tuple[float, float]]:
    """Paper coordinates just outside the polar circle for labels at `angles`
    (degrees clockwise from the top), for a figure drawn exactly `width`
    wide.

    Deprecated (since 0.42.2; goes in 0.44.0): a figure filling its panel
    isn't drawn at a width known in advance, and then every label but the
    top and bottom one lands off to the side. Use polar_label_offsets,
    pixels from the center.
    """
    warnings.warn(
        "polar_label_positions is deprecated and goes in sifti 0.44.0: it's "
        "right only for a figure drawn at exactly `width`; use "
        "polar_label_offsets (pixel offsets from the circle's center).",
        DeprecationWarning,
        stacklevel=2,
    )
    plot_width = max(width - margin["l"] - margin["r"], 1)
    plot_height = max(height - margin["t"] - margin["b"], 1)
    label_radius = min(plot_width, plot_height) / 2 + gap
    positions = []
    for angle in angles:
        radians = np.radians(angle)
        positions.append(
            (
                0.5 + label_radius * np.sin(radians) / plot_width,
                0.5 + label_radius * np.cos(radians) / plot_height,
            ),
        )
    return positions


def _ring_radius(style: Mapping[str, Any], margin: Mapping[str, int]) -> float:
    """The polar circle's radius in pixels: half the plot area's shorter side.
    A figure without a set width fills its panel, which is taken to be at
    least as wide as the chart is tall (so the height decides), as panels
    are; give `w` for a chart narrower than its height."""
    height = style["h"] if isinstance(style.get("h"), int) else DEFAULT_HEIGHT
    width = style["w"] if isinstance(style.get("w"), int) else height
    return (
        min(
            max(width - margin["l"] - margin["r"], 1),
            max(height - margin["t"] - margin["b"], 1),
        )
        / 2
    )


def PolarChart(
    data: pd.DataFrame,
    *,
    r: str,
    theta: str,
    color: str | None = None,
    mode: Literal["area", "bars"] = "area",
    grid: Literal["between", "on"] = "between",
    label_orientation: Literal["tangent", "horizontal"] = "tangent",
    label_size: int = 12,
    label_gap: float | None = None,
    range_r: tuple[float, float] | None = None,
    percent: bool = False,
    colors: ConceptColors | None = None,
    theta_labels: Mapping[str, str] | None = None,
    theta_label_colors: Mapping[str, str] | None = None,
    max_bar_width: float = 20,
    spacing_ratio: float = 0.5,
    show_legend: bool = True,
    snap: float | Literal["quarters"] = 0.1,
    marks: Mapping[tuple[str, str], Mark] | None = None,
    marks_compared_with: str | None = None,
    click_payload: ClickPayload | None = None,
    **style: Unpack[StyleKwargs],
) -> go.Figure:
    """A polar chart of long-form `data`: one angle per `theta` value, one series
    per `color` value, radius from `r`.

    * mode="area": a filled outline per series. mode="bars": grouped bars, each
      group centered on its angle.
    * grid="between" draws the angular grid lines between categories, dividing
      the circle into one wedge per category; "on" draws them through each
      category instead.
    * label_orientation="tangent" sets category labels along the circle,
      which needs far less margin than "horizontal". Tangent placement is
      computed from the chart's size, so pass h and w (a square is assumed
      otherwise).
    * label_gap is the distance in pixels between the circle and its labels
      (default 1.5 x label_size), for either orientation.
    * Margins are sized to fit the labels and their gap; `margin` overrides
      only the sides it names (e.g. margin={"t": 4}).
    * percent=True scales values *and* the axis range by 100 and adds "%".
    * range_r defaults to (0, the largest value rounded up to the next `snap`
      step): 0.1 by default, so bars around 26% get a 30% circle and fill
      most of it; snap="quarters" for 25/50/75/100% steps; or any step.
    * theta_labels / theta_label_colors rename and tint the category labels.
    * show_legend=False hides the legend naming the series, e.g. for a page
      of charts sharing one explanation.
    * marks={(series, category): Mark} draws sifti's significance dots just
      inside the outer ring, at that category's angle (above that series' bar
      with mode="bars"), in the series' color; undirected, since the chart
      already shows which way each series differs. RegardPolar fills these in
      with significance="rest" or "baseline". marks_compared_with names the
      comparison in hover ("the rest", a baseline series).
    * c={series: color} sets series colors by name (like plotly's
      color_discrete_map); unnamed series get concept colors. A single color
      in `c` colors every series.

    Click data: [series, theta] (click_values reads it);
    click_payload: the app's own data per category, handed back by
    click_payload(click_data), the series being the category.

    Arguments: r: the column of values, the radius; theta: the column of categories, one
    angle each; mode: "area" (a filled outline per series) or "bars" (grouped bars on
    each angle); grid: "between" draws the angular grid lines between categories, one
    wedge each, "on" through them; label_orientation: "tangent" sets the category labels
    along the circle (less margin), "horizontal" level; label_gap: the distance between
    the circle and its labels, in pixels (default: 1.5 times label_size); range_r: the
    radius's range, (low, high) (default: 0 to the largest value, rounded up to the next
    `snap`); theta_labels: names to show instead of the categories, by category;
    theta_label_colors: the category labels' colors, by category; max_bar_width: the
    widest a bar gets, in degrees; spacing_ratio: how much of each category's wedge its
    bars fill; snap: the step the radius rounds up to (0.1, or "quarters" for 25, 50,
    75, 100%); marks_compared_with: what significance marks compare against, named in
    hover ("the rest", a baseline series).
    """
    theme = current_theme(style.get("theme"))
    style = adopt_graph_size(style)  # tangent labels are placed in pixels
    angles = list(pd.unique(data[theta]))
    series_names = list(pd.unique(data[color])) if color else [None]
    if not angles:
        return apply_style(go.Figure(), style)  # WebGraph shows an empty state

    # Colors named in `c` come first; concept colors cover the rest.
    chosen = explicit_colors(style)
    single = style.get("c") if isinstance(style.get("c"), str) else None
    series_colors = current_concept_colors(colors) or assign_concept_colors(
        [name for name in series_names if name is not None and str(name) not in chosen],
        theme=theme,
    )
    scale = 100 if percent else 1
    step = 360 / len(angles)
    # Angles are numeric degrees, clockwise from the top, so bars can be
    # offset within each group and labels placed by position.
    base_angle = {value: index * step for index, value in enumerate(angles)}
    bar_width = min(max_bar_width, spacing_ratio * step / len(series_names))
    largest = float((data[r] * scale).max()) if len(data) else 0.0
    radial_range = (
        [bound * scale for bound in range_r]
        if range_r is not None
        else [0, snapped_radius(largest / scale, snap) * scale]
    )

    figure = go.Figure()
    if grid == "between":
        # Spokes at the category boundaries, added first so data draws on top.
        for index in range(len(angles)):
            boundary = index * step + step / 2
            figure.add_trace(
                go.Scatterpolar(
                    r=radial_range,
                    theta=[boundary, boundary],
                    mode="lines",
                    line={"color": theme.app.grid, "width": 1},
                    hoverinfo="skip",
                    showlegend=False,
                ),
            )

    if mode == "bars":
        # Bars sit at distinct angles, so nothing would stack anyway; overlay
        # makes sure of it, should two ever share an angle.
        figure.update_polars(barmode="overlay")
    color_of_series: dict[str, str] = {}
    for series_index, name in enumerate(series_names):
        rows = data if name is None else data[data[color] == name]
        series_color = (
            (single or theme.data.others)
            if name is None
            else (chosen.get(str(name)) or single or series_colors.color_of(str(name)))
        )
        color_of_series[str(name)] = series_color
        radii = (rows[r] * scale).tolist()
        labels = rows[theta].tolist()
        series_label = "" if name is None else str(name)
        hover = (
            "%{customdata[0]}<br>%{customdata[1]}: %{r:.0f}"
            + ("%" if percent else "")
            + "<extra></extra>"
        )
        if mode == "bars":
            # Grouped bars, which plotly's polar charts can't do themselves
            # (their barmode is only "stack" or "overlay"): each series gets
            # its own angle, offsets running symmetrically around the pole's.
            offset = (series_index - (len(series_names) - 1) / 2) * bar_width
            figure.add_trace(
                go.Barpolar(
                    r=radii,
                    theta=[base_angle[label] + offset for label in labels],
                    width=bar_width,
                    name=series_label,
                    marker_color=series_color,
                    opacity=0.8,
                    customdata=with_payloads(
                        [[series_label, label] for label in labels],
                        [series_label] * len(labels),
                        click_payload,
                    ),
                    hovertemplate=hover,
                ),
            )
        else:
            # Repeat the first point so the outline closes. Markers at the
            # vertices, hovered as points: a filled outline without markers
            # defaults to hovering its whole fill, which sends no click data,
            # so clicks would never reach a callback.
            figure.add_trace(
                go.Scatterpolar(
                    r=radii + radii[:1],
                    theta=[base_angle[label] for label in labels + labels[:1]],
                    mode="lines+markers",
                    hoveron="points",
                    marker={"color": series_color, "size": 6},
                    fill="toself",
                    name=series_label,
                    line={"color": series_color, "width": 2},
                    fillcolor=with_alpha(series_color, 0.25),
                    customdata=with_payloads(
                        [[series_label, label] for label in labels + labels[:1]],
                        [series_label] * (len(labels) + 1),
                        click_payload,
                    ),
                    hovertemplate=hover,
                ),
            )

    gap = label_size * 1.5 if label_gap is None else label_gap
    label_texts = [(theta_labels or {}).get(value, str(value)) for value in angles]
    label_tints = [(theta_label_colors or {}).get(value) for value in angles]
    # Room for the labels; a caller's `margin` overrides only the sides it names.
    style = with_automatic_margin(
        style,
        _label_margin(
            label_texts,
            orientation=label_orientation,
            label_size=label_size,
            gap=gap,
            titled=bool(style.get("title")),
        ),
    )
    margin = resolve_margin(style)

    angular_axis: dict[str, Any] = {
        "rotation": 90,  # first category at the top
        "direction": "clockwise",
        "tickmode": "array",
        "tickvals": [base_angle[value] for value in angles],
        "showgrid": grid == "on",
        "showline": True,
    }
    if label_orientation == "horizontal":
        angular_axis.update(
            ticktext=[
                f'<span style="color:{tint}">{text}</span>' if tint else text
                for text, tint in zip(label_texts, label_tints, strict=True)
            ],
            tickfont={"size": label_size, "color": theme.app.text},
            # Plotly sets labels off the circle by the tick length, so invisible
            # ticks of length `gap` push horizontal labels out.
            ticks="outside",
            ticklen=gap,
            tickcolor="rgba(0,0,0,0)",
        )
    else:
        angular_axis["showticklabels"] = False
        offsets = polar_label_offsets(
            list(base_angle.values()),
            ring_radius=_ring_radius(style, margin),
            gap=gap,
        )
        for text, tint, (right, up), angle in zip(
            label_texts,
            label_tints,
            offsets,
            base_angle.values(),
            strict=True,
        ):
            # At the circle's center (the plot area's middle), shifted out in
            # pixels along its spoke, as the marks are: right however wide
            # the figure is drawn.
            figure.add_annotation(
                text=text,
                x=0.5,
                y=0.5,
                xref="paper",
                yref="paper",
                xshift=right,
                yshift=up,
                xanchor="center",
                yanchor="middle",
                textangle=tangent_angle(angle),
                showarrow=False,
                font={"size": label_size, "color": tint or theme.app.text},
            )

    if marks:
        _add_polar_marks(
            figure,
            marks,
            series_names=[str(name) for name in series_names],
            angles=base_angle,
            bar_width=bar_width if mode == "bars" else None,
            colors=color_of_series,
            ring_radius=_ring_radius(style, margin),
            compared_with=marks_compared_with,
            theme=theme,
        )

    figure.update_layout(
        # A legend only names several series, and only if wanted.
        showlegend=show_legend and len(series_names) > 1,
        # In the top-left corner, which the circle leaves empty, so the legend
        # never changes the plot area that label positions were computed for.
        legend={
            # Vertical, overriding the template's horizontal top legend, which
            # would stretch across the circle.
            "orientation": "v",
            "x": 0,
            "y": 1,
            "xanchor": "left",
            "yanchor": "top",
            "xref": "container",
            "yref": "container",
            "font": {"size": max(label_size - 2, 8)},
        },
        polar={
            "angularaxis": angular_axis,
            "radialaxis": {
                "range": radial_range,
                "ticksuffix": "%" if percent else "",
                "nticks": 6,
                "showline": True,
                # Along a boundary spoke, not across a category's center.
                "angle": 90 - step / 2 if grid == "between" else 90,
            },
        },
    )
    return apply_style(figure, style)


def _add_polar_marks(
    figure: go.Figure,
    marks: Mapping[tuple[str, str], Mark],
    *,
    series_names: list[str],
    angles: Mapping[Any, float],
    bar_width: float | None,
    colors: Mapping[str, str],
    ring_radius: float,
    compared_with: str | None,
    theme: Theme,
) -> None:
    """Significance dots just inside the polar chart's outer ring, one set per
    significant (series, category), in the series' color. Undirected: the
    bars and areas already show which way each series differs.

    Anchored at the circle's center (the plot area's middle) and offset in
    pixels along each glyph's angle, so they sit exactly on the ring however
    the figure is sized. With bars, a glyph takes its series' bar offset, so
    it sits above that bar; with areas, series sharing a category spread one
    glyph apart along the ring.
    """
    # Center the glyph just inside the ring, clear of the labels outside it.
    distance = max(ring_radius - GLYPH_HEIGHT / 2 - 3, 0)
    spread_degrees = math.degrees((GLYPH_WIDTH + 2) / distance) if distance else 0
    for series_index, name in enumerate(series_names):
        step = bar_width if bar_width is not None else spread_degrees
        offset = (series_index - (len(series_names) - 1) / 2) * step
        for category, base in angles.items():
            mark = marks.get((name, str(category)))
            if mark is None:
                continue
            angle = math.radians(base + offset)  # clockwise from the top
            draw_significance(
                figure,
                mark,
                x=0.5,
                y=0.5,
                xref="paper",
                yref="paper",
                dx=distance * math.sin(angle),
                dy=distance * math.cos(angle),  # up is positive
                # Dots alone: the bar already shows direction, and an upright
                # triangle reads oddly on a ring of bars pointing every way.
                show_direction=False,
                show_untested=False,
                compared_with=compared_with,
                theme=theme,
                color=colors.get(name),
            )


def _label_margin(
    label_texts: Sequence[str],
    *,
    orientation: str,
    label_size: int,
    gap: float,
    titled: bool,
) -> dict[str, int]:
    """Margins that leave room for the category labels around the circle.

    Every side needs the gap plus about one line of text (tangent labels lie
    along the circle). Horizontal labels at the left and right need room for
    their full width instead, estimated from the longest label.
    """
    line = round(gap + label_size * 0.6 + 6)  # gap, half a line, breathing room
    if orientation == "tangent":
        sides = vertical = line
    else:
        longest = max((len(text) for text in label_texts), default=0)
        sides = round(gap + longest * label_size * 0.6 + 8)
        vertical = line
    title_space = 30 if titled else 0
    return {"l": sides, "r": sides, "t": vertical + title_space, "b": vertical}
