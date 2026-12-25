"""The significance glyph: one small mark for a significant result, on any chart.

A solid triangle pointing up (higher than the comparison) or down (lower),
with one to three dot-shaped holes for the level (q < 0.05, < 0.01, < 0.001):

    level 1: one dot, at the center height
    level 2: two dots, stacked on the center line
    level 3: a pyramid on the same two rows (one dot, then two)

Undirected results (where a chart already shows the direction, like a
log-odds bar's side) use the same dots without the triangle.

Every glyph is a single plotly path shape sized in pixels and anchored at a
point on the chart, so it's identical everywhere and pixel-exact. The dots
are holes (even-odd fill), so they show whatever lies behind: the page, a
dark background, a bar. Positions all follow from three numbers (the dot
radius, the air between dots, and the center height), so changing the dot
or triangle size keeps every level aligned.

A chart marking many results draws them inside gathered(figure), which sets
the shapes and annotations on the figure in one step at the end: plotly
checks every annotation again each time one is added, so marks added one at
a time cost time growing with the square of their count (384 marks on a
comparison page took most of a second).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import plotly.graph_objects as go

# The glyph's box, in pixels: a triangle 12 wide and 10.5 tall.
GLYPH_WIDTH = 12.0
GLYPH_HEIGHT = 10.5
# Dots: radius, and the air kept between neighboring dots.
DOT_RADIUS = 1.1
DOT_AIR = 0.6
# Undirected dots stand alone, so they're a little larger.
UNDIRECTED_DOT_RADIUS = 1.4
# Where the dots center vertically in an up-pointing triangle (pixels from its
# top): below the box's middle, since the triangle is wider toward its base.
DOT_CENTER = 6.7

# Plotly measures a pixel-sized shape's vertical offsets *upward* from its
# anchor (positive is up, as data values are). Glyph geometry below is written
# the usual screen way (y grows downward), and flipped once, here. If glyphs
# ever render upside down, this is the one sign to change.
PLOTLY_Y_UP = 1


def dot_centers(level: int, direction: str | None) -> list[tuple[float, float]]:
    """The dot centers for a level (1-3), in the glyph's box in screen
    coordinates (x right, y down; the box is GLYPH_WIDTH x GLYPH_HEIGHT).

    direction "higher" (up triangle), "lower" (down triangle, the mirror
    image), or None (undirected: dots alone, centered in the box).
    """
    if level not in (1, 2, 3):
        raise ValueError(f"level must be 1, 2, or 3; got {level!r}")
    radius = DOT_RADIUS if direction else UNDIRECTED_DOT_RADIUS
    middle = DOT_CENTER if direction else GLYPH_HEIGHT / 2
    pitch = 2 * radius + DOT_AIR  # center to center, between neighbors
    upper, lower = middle - pitch / 2, middle + pitch / 2
    center_x = GLYPH_WIDTH / 2
    centers = {
        1: [(center_x, middle)],
        2: [(center_x, upper), (center_x, lower)],
        # The pyramid shares the pair's two rows: one dot above, two below.
        3: [
            (center_x, upper),
            (center_x - pitch / 2, lower),
            (center_x + pitch / 2, lower),
        ],
    }[level]
    if direction == "lower":
        centers = [(x, GLYPH_HEIGHT - y) for x, y in centers]
    return centers


def glyph_path(
    level: int,
    direction: str | None,
    *,
    dx: float = 0.0,
    dy: float = 0.0,
) -> str:
    """The glyph as a plotly pixel path, centered on its anchor and moved by
    (dx, dy) pixels (dy positive = up). Absolute commands only (M, L, C, Z):
    dots are Bezier circles, not SVG arcs, which plotly's path parser may not
    accept in every version."""

    def point(x: float, y: float) -> str:
        # Screen box coordinates -> plotly pixels around the anchor.
        plotly_x = dx + x - GLYPH_WIDTH / 2
        plotly_y = dy + PLOTLY_Y_UP * (GLYPH_HEIGHT / 2 - y)
        return f"{plotly_x:.2f},{plotly_y:.2f}"

    parts = []
    if direction == "higher":
        parts.append(
            f"M{point(0, GLYPH_HEIGHT)}L{point(GLYPH_WIDTH / 2, 0)}"
            f"L{point(GLYPH_WIDTH, GLYPH_HEIGHT)}Z",
        )
    elif direction == "lower":
        parts.append(
            f"M{point(0, 0)}L{point(GLYPH_WIDTH, 0)}"
            f"L{point(GLYPH_WIDTH / 2, GLYPH_HEIGHT)}Z",
        )
    radius = DOT_RADIUS if direction else UNDIRECTED_DOT_RADIUS
    bend = 0.5523 * radius  # the standard cubic Bezier circle constant
    for x, y in dot_centers(level, direction):
        parts.append(
            f"M{point(x + radius, y)}"
            f"C{point(x + radius, y + bend)} {point(x + bend, y + radius)} "
            f"{point(x, y + radius)}"
            f"C{point(x - bend, y + radius)} {point(x - radius, y + bend)} "
            f"{point(x - radius, y)}"
            f"C{point(x - radius, y - bend)} {point(x - bend, y - radius)} "
            f"{point(x, y - radius)}"
            f"C{point(x + bend, y - radius)} {point(x + radius, y - bend)} "
            f"{point(x + radius, y)}Z",
        )
    return " ".join(parts)


def add_glyph(
    figure: go.Figure,
    *,
    level: int,
    direction: str | None,
    x: Any,
    y: Any,
    xref: str,
    yref: str,
    color: str,
    dx: float = 0.0,
    dy: float = 0.0,
    hover: str | None = None,
) -> None:
    """Draw one glyph anchored at (x, y) in the given references, moved by
    (dx, dy) pixels (dy positive = up), with an optional hover text.

    The glyph is a shape, which can't carry hover; a transparent annotation
    of the same size on top of it does. Inside gathered(figure), both wait to
    be set with the rest.
    """
    add_shape(
        figure,
        type="path",
        path=glyph_path(level, direction, dx=dx, dy=dy),
        xref=xref,
        yref=yref,
        xsizemode="pixel",
        ysizemode="pixel",
        xanchor=x,
        yanchor=y,
        fillcolor=color,
        fillrule="evenodd",  # the dots are holes in the triangle
        line={"width": 0},
        layer="above",
    )
    if hover:
        add_annotation(
            figure,
            x=x,
            y=y,
            xref=xref,
            yref=yref,
            xshift=dx,
            yshift=dy,
            text=" ",  # a box needs content to receive hover
            width=GLYPH_WIDTH,
            height=GLYPH_HEIGHT,
            showarrow=False,
            hovertext=hover,
            bgcolor="rgba(0,0,0,0)",
        )


# Each figure gathering its marks (by id): its shapes and its annotations.
_gathering: dict[int, tuple[list[dict[str, Any]], list[dict[str, Any]]]] = {}


@contextmanager
def gathered(figure: go.Figure) -> Iterator[go.Figure]:
    """Shapes and annotations added through add_shape and add_annotation
    (glyphs, placeholders) inside, set on the figure in one step when the
    block ends (see the module's notes). Nested, the outermost sets them."""
    key = id(figure)
    if key in _gathering:
        yield figure
        return
    shapes: list[dict[str, Any]] = []
    annotations: list[dict[str, Any]] = []
    _gathering[key] = (shapes, annotations)
    try:
        yield figure
    finally:
        del _gathering[key]
    # Reached only when the block ended well: one assignment each, checked
    # once by plotly.
    if shapes:
        figure.layout.shapes = (*figure.layout.shapes, *shapes)
    if annotations:
        figure.layout.annotations = (*figure.layout.annotations, *annotations)


def add_shape(figure: go.Figure, **shape: Any) -> None:
    """figure.add_shape, waiting inside gathered(figure)."""
    waiting = _gathering.get(id(figure))
    if waiting is None:
        figure.add_shape(**shape)
    else:
        waiting[0].append(shape)


def add_annotation(figure: go.Figure, **annotation: Any) -> None:
    """figure.add_annotation, waiting inside gathered(figure)."""
    waiting = _gathering.get(id(figure))
    if waiting is None:
        figure.add_annotation(**annotation)
    else:
        waiting[1].append(annotation)
