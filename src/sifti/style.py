"""The shared short keyword arguments every sifti chart understands.

    h      height in pixels
    w      width in pixels (omit to fill the container, which is usually what you want)
    c      color: one CSS color for everything, or a mapping category -> color
    title  figure title
    theme  a Theme for this one call (else use_theme(), else the app default)
    margin figure margins in pixels: one number for all sides, or a mapping
           with any of l, r, t, b. Sides not named keep the chart's own
           margins, which some charts size to fit their labels.
    graph  wrap the chart for a Dash page: True, or a mapping of WebGraph
           arguments (title, description, papered, id, ...). The chart's h and
           w are passed along unless the mapping sets its own.

`c` means *color values only*, never "the column to color by". Letting one short
keyword mean two things is how APIs end up with `c="red"` silently coloring by a
column that happens to be named "red". Constructors that color by a column take an
explicit, longer keyword (e.g. `color_by=`) instead.

`StyleKwargs` is a TypedDict so editors autocomplete these keywords and type
checkers catch `hieght=400` in collaborators' code.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, TypedDict

from .template import plotly_template
from .theme import Theme, current_theme, mix, parse_color

if TYPE_CHECKING:  # for annotations: charts import plotly when drawn
    import plotly.graph_objects as go

# Used in notebooks; in a web page WebGraph hands sizing to the container.
DEFAULT_HEIGHT = 400


class StyleKwargs(TypedDict, total=False):
    h: int
    w: int
    c: str | Mapping[str, str]
    title: str
    theme: Theme
    margin: int | Mapping[str, int]
    graph: bool | Mapping[str, Any]
    opacity: float


# Margins for charts with one row per category: room above, and below for the
# x-axis tick labels. With too little, plotly makes room at a fixed height by
# squeezing the rows, or drops the tick labels altogether.
ROW_CHART_MARGIN = {"l": 10, "r": 10, "t": 8, "b": 28}
TITLE_SPACE = 40
LEGEND_SPACE = 22


# Where a chart records the margins it worked out for itself (room for labels,
# tick labels, a legend). Internal: callers use `margin`, which overrides these
# side by side.
AUTOMATIC_MARGIN = "_automatic_margin"


def with_automatic_margin(
    style: Mapping[str, Any],
    margin: Mapping[str, int],
) -> dict[str, Any]:
    """A copy of style carrying a chart's own margins, for resolve_margin."""
    return {**style, AUTOMATIC_MARGIN: dict(margin)}


def adopt_graph_size(style: Mapping[str, Any]) -> dict[str, Any]:
    """Use a size given only to the wrapper (graph={"h": ..., "w": ...}) as the
    chart's own size.

    Charts that place things by pixels (stripe rows, polar labels, fitted row
    heights) need the size they'll actually be drawn at. Without this, a size
    given only in `graph` left them laying out for the default size, and
    plotly then scaled everything to fit, shrinking pixel gaps.
    """
    adopted = dict(style)
    graph = style.get("graph")
    if isinstance(graph, Mapping):
        for dimension in ("h", "w"):
            if dimension not in adopted and isinstance(graph.get(dimension), int):
                adopted[dimension] = graph[dimension]
    return adopted


def current_automatic_margin(style: Mapping[str, Any]) -> dict[str, int]:
    """The chart's own margins so far: what it recorded, else the defaults."""
    generic = {"l": 10, "r": 10, "t": 50 if style.get("title") else 10, "b": 10}
    return {**generic, **style.get(AUTOMATIC_MARGIN, {})}


def extend_automatic_margin(style: Mapping[str, Any], **extra: int) -> dict[str, Any]:
    """Add pixels to sides of the chart's own margins (e.g. room for a row of
    annotations); a caller's `margin` still overrides them side by side."""
    automatic = current_automatic_margin(style)
    for side, pixels in extra.items():
        automatic[side] += pixels
    return with_automatic_margin(style, automatic)


def with_legend_space(style: Mapping[str, Any], shown: bool) -> dict[str, Any]:
    """Add room above the plot for the template's top legend, when shown.

    Builds on the chart's own margins if it recorded some. Reserving the space
    up front keeps plotly from taking it out of the plot's height, which
    matters for charts whose layout depends on exact pixel heights.
    """
    if not shown:
        return dict(style)
    generic = {"l": 10, "r": 10, "t": 50 if style.get("title") else 10, "b": 10}
    automatic = {**generic, **style.get(AUTOMATIC_MARGIN, {})}
    automatic["t"] += LEGEND_SPACE
    return with_automatic_margin(style, automatic)


def resolve_margin(style: Mapping[str, Any]) -> dict[str, int]:
    """The margins a chart will get.

    Starts from the chart's own margins when it recorded some (see
    with_automatic_margin), else generic defaults, then applies style["margin"]:
    a number replaces every side, a mapping only the sides it names.
    """
    generic = {"l": 10, "r": 10, "t": 50 if style.get("title") else 10, "b": 10}
    margin = {**generic, **style.get(AUTOMATIC_MARGIN, {})}
    requested = style.get("margin")
    if isinstance(requested, int):
        margin = dict.fromkeys(margin, requested)
    elif isinstance(requested, Mapping):
        unknown = set(requested) - set(margin)
        if unknown:
            raise KeyError(f"margin sides must be l, r, t, b; got {sorted(unknown)}")
        margin.update(requested)
    return margin


def color_arguments(color: str | Mapping[str, str] | None) -> dict[str, Any]:
    """Translate `c` into the plotly.express keyword that implements it."""
    if color is None:
        return {}
    if isinstance(color, str):
        return {"color_discrete_sequence": [color]}
    return {"color_discrete_map": dict(color)}


def fit_rows(
    style: Mapping[str, Any],
    rows: int,
    row_height: int,
    *,
    extra: int = 0,
    legend_on_top: bool = False,
) -> dict[str, Any]:
    """Style for a chart with one row per category (rank, delta, diverging).

    The chart's own margins come from ROW_CHART_MARGIN, plus room for a title
    or a legend above the plot; a `margin` in style overrides them side by
    side. Unless style sets h, the height then gives every row exactly
    `row_height` pixels, plus `extra`.
    """
    automatic = dict(ROW_CHART_MARGIN)
    automatic["t"] += (TITLE_SPACE if style.get("title") else 0) + (
        LEGEND_SPACE if legend_on_top else 0
    )
    fitted = with_automatic_margin(adopt_graph_size(style), automatic)
    if "h" not in fitted:
        margin = resolve_margin(fitted)
        fitted["h"] = rows * row_height + margin["t"] + margin["b"] + extra
    return fitted


# Keywords for the graph wrapper (WebGraph), not the chart. Passed to a chart
# they used to vanish silently: a misplaced `id` meant callbacks never fired.
GRAPH_KEYWORDS = frozenset(
    {
        "id",
        "interactive",
        "toolbar",
        "scroll_w",
        "scroll_h",
        "description",
        "papered",
        "gap",
        "align",
        "content_align",
        "empty_message",
        "show_omnibus",
        "id_type",
        "id_args",
        # Margins, on the panel around the graph (as on Panel).
        "m",
        "mx",
        "my",
        "mt",
        "mb",
        "ml",
        "mr",
        "ms",
        "me",
        # Padding, likewise.
        "p",
        "px",
        "py",
        "pt",
        "pb",
        "pl",
        "pr",
        "ps",
        "pe",
    },
)


def check_style_keywords(style: Mapping[str, Any]) -> None:
    """Raise TypeError for keywords no chart understands, as Python would for
    any unexpected keyword argument, saying where graph keywords belong."""
    known = set(StyleKwargs.__annotations__) | {AUTOMATIC_MARGIN}
    unknown = sorted(set(style) - known)
    if not unknown:
        return
    misplaced = [keyword for keyword in unknown if keyword in GRAPH_KEYWORDS]
    if misplaced:
        listed = ", ".join(f"{keyword}=..." for keyword in misplaced)
        moved = ", ".join(f'"{keyword}": ...' for keyword in misplaced)
        raise TypeError(
            f"{listed} belongs to the graph, not the chart: pass "
            f"graph={{{moved}}}, or WebGraph(figure, {listed})",
        )
    raise TypeError(
        f"unexpected keyword argument(s) {', '.join(unknown)}; charts accept "
        f"{', '.join(sorted(StyleKwargs.__annotations__))} besides their own",
    )


def fade_marks(
    figure: go.Figure,
    opacity: float,
    theme: Theme | None = None,
) -> None:
    """Wash out a chart's marks (bars, areas, lines, boxes, contours) to
    `opacity`, so text over them reads more easily.

    Only marks fade: axis labels (a rank chart's names), annotations (polar
    labels, significance marks), and titles aren't traces, so they stay at
    full strength. Text drawn *as* a trace (a stripe's percentages) is
    skipped too, and a trace of markers with text beside them (a delta
    chart's values) fades only its markers. A pie draws its labels itself, so
    its slice colors fade instead of the whole trace, and (given the theme)
    each label's color is re-picked for contrast against its faded slice.
    Multiplies any opacity already set, so invisible helpers stay invisible.
    """
    if not 0 <= opacity <= 1:
        raise ValueError(f"opacity must be between 0 and 1; got {opacity!r}")
    for trace in figure.data:
        if getattr(trace, "type", None) == "pie":
            # Fading the trace would fade its labels too; fade the slices.
            colors = trace.marker.colors
            if colors is not None:
                trace.marker.colors = [
                    _with_opacity(color, opacity) for color in colors
                ]
                if theme is not None:
                    # A faded slice is lighter (or darker) than its full color,
                    # so re-pick each label's black or white against the color
                    # it will actually sit on: the slice blended into the page.
                    page = theme.app.background
                    shown = [mix(color, page, 1 - opacity) for color in colors]
                    trace.insidetextfont.color = [
                        theme.readable_text_on(color) for color in shown
                    ]
            continue
        mode = getattr(trace, "mode", None) or ""
        if "text" in mode.split("+"):
            if "markers" in mode.split("+"):
                current = trace.marker.opacity
                trace.marker.opacity = (1.0 if current is None else current) * opacity
            continue  # the text itself stays crisp
        current = trace.opacity if trace.opacity is not None else 1.0
        trace.opacity = current * opacity
    layout = getattr(figure, "layout", None)
    for annotation in getattr(layout, "annotations", None) or ():
        # An arrow with no text (a delta chart's change) is a mark; annotations
        # with text are labels, and stay crisp.
        if annotation.showarrow is not False and not annotation.text:
            current = annotation.opacity if annotation.opacity is not None else 1.0
            annotation.opacity = current * opacity


def _with_opacity(color: str, opacity: float) -> str:
    """A color as rgba() at `opacity`, times any alpha it already had."""
    red, green, blue = parse_color(color)
    match = re.search(r"rgba\([^)]*,\s*([\d.]+)\s*\)", color)
    alpha = float(match.group(1)) if match else 1.0
    return f"rgba({red},{green},{blue},{round(alpha * opacity, 4)})"


def _styled_title(title: str | None, theme: Theme) -> str | None:
    """A chart title, bold when the theme's heading_weight is 700 or more
    (wrapped in <b>, which every plotly version renders)."""
    if not title or theme.app.heading_weight < 700 or "<b>" in title:
        return title
    return f"<b>{title}</b>"


def apply_style(figure: go.Figure, style: StyleKwargs) -> Any:
    """Apply the shared conventions to a finished figure and return it.

    Every chart finishes here, so the shared keywords work everywhere. With
    `graph`, the result is the figure already wrapped in a WebGraph (which
    needs the dash extra); otherwise it's the figure itself. Unknown keywords
    raise TypeError (see check_style_keywords).
    """
    check_style_keywords(style)
    width = style.get("w")
    if isinstance(width, str) and not style.get("graph"):
        raise ValueError(
            f"w={width!r} is a page size, which needs a page element: pass "
            "graph=True (or graph={...}), or use a pixel width like w=800",
        )
    if style.get("opacity") is not None:
        fade_marks(figure, style["opacity"], current_theme(style.get("theme")))
    theme = current_theme(style.get("theme"))
    figure.update_layout(
        template=plotly_template(theme),
        height=style.get("h", DEFAULT_HEIGHT),
        # Pixel widths size the figure; a CSS size like "100%" sizes the page
        # element instead (WebGraph), with the figure autosizing to fill it.
        width=width if isinstance(width, int) else None,
        title=_styled_title(style.get("title"), theme),
        margin=resolve_margin(style),
    )
    graph = style.get("graph")
    if not graph:
        return figure
    # Imported here: sifti's charts must not require Dash.
    from .dash import WebGraph

    graph_arguments = dict(graph) if isinstance(graph, Mapping) else {}
    for dimension in ("h", "w"):
        if dimension in style:
            graph_arguments.setdefault(dimension, style[dimension])
    graph_arguments.setdefault("theme", style.get("theme"))
    return WebGraph(figure, **graph_arguments)


def set_interactive(figure: go.Figure, interactive: bool) -> go.Figure:
    """Record whether this chart wants hover and clicks, in place; returns figure.

    Small gauges mark themselves static (cheaper to render, nothing to hover);
    larger charts stay interactive. The preference travels inside the figure's
    `layout.meta`, and WebGraph follows it unless told otherwise.
    """
    existing = figure.layout.meta if isinstance(figure.layout.meta, dict) else {}
    sifti_meta = {**existing.get("sifti", {}), "interactive": interactive}
    figure.update_layout(meta={**existing, "sifti": sifti_meta})
    return figure


def set_emphasis(figure: go.Figure, emphasis: bool = True) -> go.Figure:
    """Ask for emphasis on hover, in place; returns figure. In the page
    (sifti.js), hovering a trace, its legend entry, or a label named for its
    group (an annotation whose `name` is the group's) fades every other
    legend group to a fifth of its opacity, until the mouse leaves. Traces
    and labels without a group (a chart's frame) stay as they are. Labels
    named for a group also hide while a legend click has hidden every trace
    of the group. For charts with several series that cross: DriftChart's
    ribbons."""
    existing = figure.layout.meta if isinstance(figure.layout.meta, dict) else {}
    sifti_meta = {**existing.get("sifti", {}), "emphasis": emphasis}
    figure.update_layout(meta={**existing, "sifti": sifti_meta})
    return figure


def prefers_interactive(figure: go.Figure) -> bool:
    """The chart's recorded preference; charts that didn't say are interactive."""
    meta = figure.layout.meta
    if isinstance(meta, dict):
        return bool(meta.get("sifti", {}).get("interactive", True))
    return True


def label_column(frame: Any) -> str:
    """The column charts label marks by: `concept` once a lexicon is applied, else
    `term`. One rule everywhere, so labels match across charts on a screen."""
    return "concept" if "concept" in frame.columns else "term"
