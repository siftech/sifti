"""PointCloudChart: points at given coordinates, as a space, a terrain, or flat.

    PointCloudChart(points, z="z")  # space: three coordinates
    PointCloudChart(points, height="occurrences", color="occurrences", stems=True)

One row per point, at coordinates the caller gives: real ones (longitude,
latitude, elevation), or a projection of high-dimensional data (embeddings,
features: sifti.projection makes them, and their axes, which have no units,
are best hidden with axes=False).

* space: x, y, and z are all coordinates.
* terrain: x and y place each point; height is a measure of it (virality,
  frequency, generality), on a flattened scene, so it reads as elevation.
  stems drop lines to the floor so heights read in perspective; coloring by
  the height too (color=height) makes them read twice over.
* flat: x and y only.

links draw lines between related points (strong agreement, say).
"""

from __future__ import annotations

import textwrap
from collections.abc import Collection, Mapping, Sequence
from typing import Any, Unpack

import numpy as np
import pandas as pd

from .i18n import tr
from .style import StyleKwargs, apply_style
from .theme import Theme, contrast_ratio, current_theme
from .values import format_value

# Plotly's Plasma, from its darkest stop to its lightest.
PLASMA = (
    "#0d0887",
    "#46039f",
    "#7201a8",
    "#9c179e",
    "#bd3786",
    "#d8576b",
    "#ed7953",
    "#fb9f3a",
    "#fdca26",
    "#f0f921",
)
# Scale stops below this contrast with the page are trimmed from its ends:
# the points that matter most (often the tallest) mustn't fade into the page.
SCALE_CONTRAST = 1.5
# Hover labels wrap at this many characters.
LABEL_WIDTH = 40
# Over this many categories, the legend is hidden (it would be a wall).
LEGEND_LIMIT = 20
EMPHASIS_SIZE = 14  # an emphasized point's mark, in pixels
EMPHASIS_GLYPH = "★"  # before an emphasized point's label
EMPHASIZED_WORDS = 32  # characters of an emphasized point's label shown


def PointCloudChart(
    data: pd.DataFrame,
    *,
    x: str = "x",
    y: str = "y",
    z: str | None = None,
    height: str | None = None,
    color: str | None = None,
    continuous: bool | None = None,
    noise: Any = None,
    color_title: str | None = None,
    height_title: str | None = None,
    label: str | None = None,
    hover: Sequence[str] = (),
    point_id: str | None = None,
    size: str | None = None,
    marker_size: float = 4,
    hover_in_color: bool = True,
    stems: bool | float | Sequence[Any] | None = None,
    links: Sequence[tuple[Any, Any]] | pd.DataFrame | None = None,
    log_height: bool = False,
    axes: bool = True,
    flatten: float = 0.25,
    zoom: float = 1.0,
    lock_camera: bool = True,
    emphasized: Collection[Any] = (),
    theme: Theme | None = None,
    **style: Unpack[StyleKwargs],
) -> Any:
    """Points of `data`, drawn as a space (z given), a terrain (height
    given), or a flat map (neither).

    color: a column. Numbers are drawn on the theme's sequential scale
    (trimmed at whichever end fades into the page); anything else, or numbers
    with continuous=False, as categories in the theme's colors, in order.
    noise: the category value meaning "in no category" (-1 for HDBSCAN's
    clusters), drawn last, in the theme's "others" gray; giving it implies
    categories.
    label: hover text (wrapped); hover: more columns shown in it.
    point_id: the column naming points, for links, stems, and click data
    (default: row positions).
    size: a column scaling markers (else marker_size for all).
    hover_in_color: hover cards in their points' colors, with text that
    reads on them, so it's clear which point is under the pointer (False:
    the theme's neutral cards).
    stems (terrain): True for every point above the lowest, a number for
    points at least that high, or ids.
    links: pairs of ids, or a frame with source and target columns.
    log_height: a log scale for long-tailed heights (virality, say).
    axes: show the axes; False for coordinates without units (projections).
    A terrain's height axis is always shown.
    flatten: the terrain's height relative to its width. zoom: the camera's
    distance (smaller is closer). lock_camera: keep the user's view across
    updates. emphasized: ids of points to draw bold (those the person
    pinned, say): marked in the page's text color (a ring, an open diamond
    in a space or terrain, a star on a flat map) and labeled, starred, with
    their label's first words; weight and a glyph, never a color.

    Click data: [id, color value].

    Arguments: z: a third coordinate's column, drawing a space; height: a column of
    heights, drawing a terrain; continuous: whether `color`'s values are a scale
    (default: when they're numbers); marker_size: every marker's size, without `size`;
    stems: in a terrain, lines down to the floor: True for every point above the lowest,
    a number for points at least that high, or ids.
    """
    import plotly.graph_objects as go

    active = current_theme(theme)
    frame = data.reset_index(drop=True)
    mode = "terrain" if height else ("space" if z else "flat")
    ids = frame[point_id].tolist() if point_id else list(range(len(frame)))
    vertical = height or z
    if continuous is None:
        # Numbers are continuous, unless they're categories with a noise value.
        continuous = bool(
            color and noise is None and pd.api.types.is_numeric_dtype(frame[color])
        )
    is_continuous = continuous
    texts = hover_texts(
        frame,
        label=label,
        hover=hover,
        height=height,
        height_title=height_title,
    )
    sizes = marker_sizes(frame[size]) if size else marker_size
    figure = go.Figure()
    three_d = mode != "flat"
    Points = go.Scatter3d if three_d else go.Scattergl

    def coordinates(rows: Any) -> dict[str, Any]:
        found = {"x": frame.loc[rows, x], "y": frame.loc[rows, y]}
        if three_d:
            found["z"] = frame.loc[rows, vertical]
        return found

    if color and not is_continuous:
        groups = category_groups(frame[color], noise)
        colors = category_colors(groups, active, noise)
        show_legend = len(groups) <= LEGEND_LIMIT
        for value, rows in groups.items():
            figure.add_trace(
                Points(
                    **coordinates(rows),
                    mode="markers",
                    name=(tr("noise") if _is_noise(value, noise) else str(value)),
                    marker={
                        "color": colors[value],
                        "size": _pick(sizes, rows),
                        "line": {"width": 0},
                    },
                    text=[texts[row] for row in rows],
                    customdata=[[ids[row], value] for row in rows],
                    hovertemplate="%{text}<extra></extra>",
                    showlegend=show_legend,
                    **(
                        {"hoverlabel": hover_label([colors[value]], active)}
                        if hover_in_color
                        else {}
                    ),
                ),
            )
    else:
        rows = list(range(len(frame)))
        marker: dict[str, Any] = {"size": sizes, "line": {"width": 0}}
        styled: dict[str, Any] = {}
        if color:
            scale = readable_scale(active)
            marker.update(
                color=frame[color],
                colorscale=scale,
                colorbar={"title": {"text": color_title or color}},
            )
            if hover_in_color:
                fills = scale_colors(frame[color], scale, active.app.surface)
                styled["hoverlabel"] = hover_label(fills, active)
        figure.add_trace(
            Points(
                **coordinates(rows),
                mode="markers",
                marker=marker,
                text=texts,
                customdata=[
                    [ids[row], frame[color].iloc[row] if color else None]
                    for row in rows
                ],
                hovertemplate="%{text}<extra></extra>",
                showlegend=False,
                **styled,
            ),
        )
    line_color = active.app.muted_text
    if mode == "terrain" and stems is not None and stems is not False:
        chosen = stem_rows(frame[height], stems, ids)
        floor = _floor(frame[height], log_height)
        downward = [(row, None) for row in chosen]
        segment = segments(frame, x, y, height, downward, floor)
        figure.add_trace(
            go.Scatter3d(
                **segment,
                mode="lines",
                line={"color": line_color, "width": 1},
                hoverinfo="skip",
                showlegend=False,
            ),
        )
    if links is not None:
        pairs = link_rows(links, ids)
        segment = segments(frame, x, y, vertical if three_d else None, pairs)
        Lines = go.Scatter3d if three_d else go.Scattergl
        figure.add_trace(
            Lines(
                **segment,
                mode="lines",
                line={"color": line_color, "width": 1},
                hoverinfo="skip",
                showlegend=False,
            ),
        )
    marked = {str(each) for each in emphasized}
    bold = [row for row, identity in enumerate(ids) if str(identity) in marked]
    if bold:
        ink = active.app.text
        names = frame[label] if label else None
        figure.add_trace(
            Points(
                **coordinates(bold),
                mode="markers+text",
                marker={
                    "symbol": "diamond-open" if three_d else "star-open",
                    "size": EMPHASIS_SIZE,
                    "color": ink,
                    "line": {"color": ink, "width": 2},
                },
                text=[
                    (
                        f"{EMPHASIS_GLYPH} {short_label(names.iloc[row])}"
                        if names is not None
                        else EMPHASIS_GLYPH
                    )
                    for row in bold
                ],
                textposition="top center",
                textfont={"color": ink, "size": 11},
                hovertext=[texts[row] for row in bold],
                hoverinfo="text",
                customdata=[
                    [ids[row], frame[color].iloc[row] if color else None]
                    for row in bold
                ],
                showlegend=False,
            ),
        )
    figure.update_layout(
        **layout(
            mode,
            active,
            height_title or height,
            log_height,
            flatten,
            zoom,
            lock_camera,
            axes=axes,
            titles=(x, y, z),
        ),
    )
    return apply_style(figure, style)


# ------------------------------------------------- the decisions, testable


def short_label(text: Any, limit: int = EMPHASIZED_WORDS) -> str:
    """A label's first words, at most `limit` characters, cut at a word."""
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rsplit(" ", 1)[0] + "…"


def readable_scale(
    theme: Theme | None = None,
    minimum: float = SCALE_CONTRAST,
) -> list[list[Any]]:
    """The theme's sequential scale as plotly stops, trimmed at whichever end
    contrasts less than `minimum` with the page: Plasma's pale yellow on white,
    its near-black blue on black. At least two stops are kept."""
    active = current_theme(theme)
    stops = _scale_colors(active.data.sequential)
    background = active.app.background
    while len(stops) > 2 and contrast_ratio(stops[-1], background) < minimum:
        stops = stops[:-1]
    while len(stops) > 2 and contrast_ratio(stops[0], background) < minimum:
        stops = stops[1:]
    last = len(stops) - 1
    return [[index / last, stop] for index, stop in enumerate(stops)]


def category_groups(
    values: pd.Series,
    noise: Any = None,
) -> dict[Any, list[int]]:
    """Row positions per category, in order: numbers ascending (cluster 0,
    the largest, first), then other values, then the noise value last."""
    groups: dict[Any, list[int]] = {}
    for row, value in enumerate(values.tolist()):
        groups.setdefault(value, []).append(row)

    def order(value: Any) -> tuple[int, Any]:
        if _is_noise(value, noise):
            return (2, 0)
        return (0, value) if isinstance(value, (int, np.integer)) else (1, str(value))

    return {value: groups[value] for value in sorted(groups, key=order)}


def category_colors(
    groups: Mapping[Any, Any],
    theme: Theme | None = None,
    noise: Any = None,
) -> dict[Any, str]:
    """A color per category: the theme's categorical colors in order (so the
    first category always gets the first), cycling; noise in "others" gray."""
    data_style = current_theme(theme).data
    palette = data_style.categorical
    colors, index = {}, 0
    for value in groups:
        if _is_noise(value, noise):
            colors[value] = data_style.others
        else:
            colors[value] = palette[index % len(palette)]
            index += 1
    return colors


def hover_texts(
    frame: pd.DataFrame,
    *,
    label: str | None,
    hover: Sequence[str],
    height: str | None,
    height_title: str | None,
) -> list[str]:
    """Each point's hover text: its label, wrapped, then the hover columns
    and its height, as "name: value"."""
    texts = []
    for _, row in frame.iterrows():
        lines = []
        if label:
            lines += textwrap.wrap(str(row[label]), LABEL_WIDTH) or [""]
        shown = [column for column in hover if column != height]
        lines += [f"{column}: {format_value(row[column])}" for column in shown]
        if height:
            lines.append(f"{height_title or height}: {format_value(row[height])}")
        texts.append("<br>".join(lines))
    return texts


def stem_rows(heights: pd.Series, stems: Any, ids: Sequence[Any]) -> list[int]:
    """The rows given stems: True, every point above the lowest; a number,
    points at least that high; else the ids listed."""
    values = heights.tolist()
    if stems is True:
        lowest = min(values, default=0)
        return [row for row, value in enumerate(values) if value > lowest]
    if isinstance(stems, (int, float)) and not isinstance(stems, bool):
        return [row for row, value in enumerate(values) if value >= stems]
    wanted = set(stems)
    return [row for row, point in enumerate(ids) if point in wanted]


def link_rows(links: Any, ids: Sequence[Any]) -> list[tuple[int, int]]:
    """Links (pairs of ids, or a frame with source and target) as pairs of
    row positions; links to points not drawn are skipped."""
    if isinstance(links, pd.DataFrame):
        links = list(zip(links["source"], links["target"], strict=True))
    position = {point: row for row, point in enumerate(ids)}
    return [
        (position[first], position[second])
        for first, second in links
        if first in position and second in position
    ]


def segments(
    frame: pd.DataFrame,
    x: str,
    y: str,
    vertical: str | None,
    pairs: Sequence[tuple[int, int | None]],
    floor: float | None = None,
) -> dict[str, list[Any]]:
    """Line segments as one trace's coordinates, separated by None: between
    two rows, or (second None) from a row down to the floor."""
    xs: list[Any] = []
    ys: list[Any] = []
    zs: list[Any] = []
    for first, second in pairs:
        start = frame.iloc[first]
        end = start if second is None else frame.iloc[second]
        xs += [start[x], end[x], None]
        ys += [start[y], end[y], None]
        if vertical:
            bottom = floor if second is None else end[vertical]
            zs += [start[vertical], bottom, None]
    found = {"x": xs, "y": ys}
    if vertical:
        found["z"] = zs
    return found


def marker_sizes(
    values: pd.Series,
    smallest: float = 4,
    largest: float = 16,
) -> list[float]:
    """A size column scaled to marker sizes from `smallest` to `largest`."""
    numbers = pd.to_numeric(values, errors="coerce").fillna(0).to_numpy(dtype=float)
    if len(numbers) == 0:
        return []
    low, high = numbers.min(), numbers.max()
    if high == low:
        return [smallest] * len(numbers)
    return list(smallest + (numbers - low) / (high - low) * (largest - smallest))


def layout(
    mode: str,
    theme: Theme,
    height_title: str | None,
    log_height: bool,
    flatten: float,
    zoom: float,
    lock_camera: bool,
    *,
    axes: bool = True,
    titles: tuple[str | None, str | None, str | None] = (None, None, None),
) -> dict[str, Any]:
    """The figure's layout: axes titled by their columns, or (axes=False,
    for coordinates without units) hidden; a terrain's height axis is always
    shown, with its grid."""
    app = theme.app

    def axis(title: str | None) -> dict[str, Any]:
        if not axes:
            return {
                "showticklabels": False,
                "showgrid": False,
                "zeroline": False,
                "title": {"text": ""},
            }
        return {"title": {"text": title or ""}, "gridcolor": app.grid}

    found: dict[str, Any] = {
        "paper_bgcolor": app.background,
        "plot_bgcolor": app.background,
        "hovermode": "closest",
        "margin": {"l": 0, "r": 0, "b": 0},
    }
    if lock_camera:
        found["uirevision"] = "point-cloud"  # the user's view survives updates
    if mode == "flat":
        found["xaxis"] = axis(titles[0])
        found["yaxis"] = axis(titles[1])
        return found
    scene: dict[str, Any] = {
        "bgcolor": app.background,
        "xaxis": {**axis(titles[0]), "showbackground": False},
        "yaxis": {**axis(titles[1]), "showbackground": False},
        "camera": {"eye": {"x": zoom, "y": zoom, "z": zoom}},
    }
    if mode == "terrain":
        scene["zaxis"] = {
            "title": {"text": height_title or ""},
            "showbackground": False,
            "showgrid": True,
            "gridcolor": app.grid,
            "type": "log" if log_height else "linear",
        }
        scene["aspectmode"] = "manual"
        scene["aspectratio"] = {"x": 1, "y": 1, "z": flatten}
    else:
        scene["zaxis"] = {**axis(titles[2]), "showbackground": False}
    found["scene"] = scene
    return found


def _floor(heights: pd.Series, log_height: bool) -> float:
    """Where stems end: 0, or on a log axis (which has no 0) the lowest
    positive height."""
    if not log_height:
        return 0.0
    positive = heights[heights > 0]
    return float(positive.min()) if len(positive) else 1.0


def _is_noise(value: Any, noise: Any) -> bool:
    return noise is not None and value == noise


def _pick(sizes: Any, rows: Sequence[int]) -> Any:
    return [sizes[row] for row in rows] if isinstance(sizes, list) else sizes


def hover_label(fills: Sequence[str], theme: Theme) -> dict[str, Any]:
    """Hover cards in their points' colors, so it's clear which point is
    under the pointer: one color (a trace's) or one per point, each with the
    text color that reads on it (theme.readable_text_on)."""
    readable: dict[str, str] = {}  # many points share a color: work it out once
    for fill in fills:
        if fill not in readable:
            readable[fill] = theme.readable_text_on(fill)
    one = len(fills) == 1
    return {
        "bgcolor": fills[0] if one else list(fills),
        "bordercolor": fills[0] if one else list(fills),
        "font": {
            "color": readable[fills[0]] if one else [readable[f] for f in fills],
            "family": theme.app.font_family,
        },
    }


def scale_colors(
    values: pd.Series,
    scale: Sequence[Sequence[Any]],
    missing: str,
) -> list[str]:
    """Each value's color on a plotly scale ([[position, color], ...]), as
    plotly draws it: positions from the lowest to the highest value, colors
    interpolated in RGB between stops. `missing` for values that aren't
    numbers."""
    numbers = pd.to_numeric(values, errors="coerce").to_numpy(dtype=float)
    finite = numbers[np.isfinite(numbers)]
    if not len(finite):
        return [missing] * len(numbers)
    low, high = float(finite.min()), float(finite.max())
    span = high - low
    positions = [float(stop[0]) for stop in scale]
    stops = [_rgb(_hex(str(stop[1]))) for stop in scale]
    colors = []
    for number in numbers:
        if not np.isfinite(number):
            colors.append(missing)
            continue
        where = (number - low) / span if span else 0.5
        upper = next(
            (place for place, at in enumerate(positions) if at >= where),
            len(positions) - 1,
        )
        lower = max(upper - 1, 0)
        width = positions[upper] - positions[lower]
        mix = (where - positions[lower]) / width if width else 0.0
        channels = [
            round(first + (second - first) * mix)
            for first, second in zip(stops[lower], stops[upper], strict=True)
        ]
        colors.append("#" + "".join(f"{channel:02x}" for channel in channels))
    return colors


def _rgb(color: str) -> tuple[int, int, int]:
    """#rrggbb (or #rgb) as its three channels."""
    digits = color.lstrip("#")
    if len(digits) == 3:
        digits = "".join(digit * 2 for digit in digits)
    return int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16)


def _scale_colors(scale: Any) -> list[str]:
    """A sequential scale's colors, darkest first: Plasma's from memory,
    other names from plotly, lists as given."""
    if isinstance(scale, (list, tuple)):
        return [stop[1] if isinstance(stop, (list, tuple)) else stop for stop in scale]
    if str(scale).lower() == "plasma":
        return list(PLASMA)
    from plotly.colors import get_colorscale

    return [_hex(stop[1]) for stop in get_colorscale(scale)]


def _hex(color: str) -> str:
    """rgb(r, g, b) as #rrggbb (hex passes through)."""
    if not color.startswith("rgb"):
        return color
    numbers = color[color.index("(") + 1 : color.index(")")].split(",")
    return "#" + "".join(f"{int(float(number)):02x}" for number in numbers[:3])
