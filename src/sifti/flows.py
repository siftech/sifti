"""Flows: siftflo's canvas, themed like the rest of a sifti app.

    from sifti.flows import Flow, ProvenanceGraph, confidence_color, row

    graph = ProvenanceGraph()
    graph.add_glyph(
        "rate",
        kind="value",
        title="energy rate",
        at=(60, 80),
        color=confidence_color(0.72),
    )
    ...
    Flow(graph, id="flow")

siftflo (a library of its own, on PyPI) is the canvas: its graphs,
builders, checks, and events. This module adds only what needs sifti: the
canvas's colors and font from sifti's theme, light or dark as the theme is;
its few words in the reader's language; colors from meaning (a confidence,
a concept); and its clicks read as sifti reads a chart's
(``sifti.clicks.click_payload``). Everything else passes through to
``siftflo.Flow`` as it is, so a new siftflo feature works here without a
sifti release. siftflo's graph classes and builders are re-exported, so an
app imports from one place.

Install with ``pip install 'sifti[flows]'``. siftflo needs React 19, which
``sifti.server.mount_dash`` asks Dash for with Mantine Components 3.1.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ._optional import require
from .colors import ConceptColors, current_concept_colors
from .i18n import tr
from .named_colors import is_dark
from .theme import CONFIDENCE_SCALE, Theme, color_at, current_theme, mix

siftflo = require("siftflo", extra="flows")
from siftflo import (  # noqa: E402  (must follow the require() check above)
    FlowGraph,
    ProvenanceGraph,
    WorkflowGraph,
    badge,
    edge_id,
    row,
)

__all__ = [
    "Flow",
    "FlowGraph",
    "ProvenanceGraph",
    "WorkflowGraph",
    "badge",
    "concept_color",
    "confidence_color",
    "edge_id",
    "flow_labels",
    "flow_variables",
    "row",
]

# How far the canvas's ground leans from the page toward its muted text:
# enough to set the canvas apart from the page, little enough to stay quiet.
GROUND_BLEND = 0.05
# The dotted background's dots: from the ground toward the border color.
DOTS_BLEND = 0.7
# Edges: between the border's color and the muted text's, so they read as
# lines without competing with the cards' text.
EDGE_BLEND = 0.5


def flow_variables(theme: Theme | None = None) -> dict[str, str]:
    """siftflo's CSS variables from a sifti theme (the current one by
    default): its text, muted text, borders, surfaces, highlight, and font. The rest
    (a picture's plate, shadows, a title row's tint) keep siftflo's own
    light or dark values, which Flow chooses as the theme's page is.

    >>> flow_variables()["--sf-ink"]
    '#1f1f1f'
    """
    app = current_theme(theme).app
    ground = mix(app.background, app.muted_text, GROUND_BLEND)
    return {
        "--sf-font": app.font_family,
        "--sf-ink": app.text,
        "--sf-muted": app.muted_text,
        "--sf-line": app.border,
        "--sf-edge": mix(app.border, app.muted_text, EDGE_BLEND),
        "--sf-ground": ground,
        "--sf-dots": mix(ground, app.border, DOTS_BLEND),
        "--sf-card": app.surface,
        # A glyph is a disc of the text's color, its icon in the page's.
        "--sf-glyph": app.text,
        "--sf-glyph-ink": app.background,
        # Selection: an ink ring no data color can be mistaken for.
        "--sf-selection": app.heading,
        # What the app points at from beside the canvas (siftflo's
        # `highlighted`): the theme's highlight, not siftflo's placeholder
        # blue, which sits beside sifti's positive pole.
        "--sf-highlight": app.highlight,
    }


def flow_labels() -> dict[str, str]:
    """The canvas's words in the reader's language (siftflo's `labels`)."""
    return {
        "full": tr("Full"),
        "compact": tr("Compact"),
        "glyph": tr("Glyph"),
        "detail": tr("{level} detail"),
        "note": tr("Note: {text}"),
        "status": tr("Status: {label}"),
    }


def Flow(  # noqa: N802  (a component, named as Dash's are)
    graph: Any = None,
    *,
    theme: Theme | None = None,
    labels: Mapping[str, str] | None = None,
    colorMode: str | None = None,  # noqa: N803  (siftflo's prop, by its name)
    style: Mapping[str, Any] | None = None,
    **props: Any,
) -> Any:
    """siftflo's canvas showing `graph` (a FlowGraph, or a dict of its
    shape), in sifti's theme: its colors and font (`style` adds to them, and
    wins), light or dark as the theme's page is (unless `colorMode` says),
    and its words in the reader's language (`labels` adds to them). Every
    other keyword is siftflo.Flow's: `id`, `measures`, `levelZoom`,
    `calloutMode`, `fitView`, and the rest."""
    active = current_theme(theme)
    return siftflo.Flow(
        graph,
        style={**flow_variables(active), **(style or {})},
        colorMode=colorMode or ("dark" if is_dark(active) else "light"),
        labels={**flow_labels(), **(labels or {})},
        **props,
    )


def confidence_color(
    confidence: float,
    *,
    strength: float = 1.0,
    scale: Any = CONFIDENCE_SCALE,
    theme: Theme | None = None,
) -> str:
    """A node's or edge's color for a confidence (0 to 1) on sifti's
    confidence scale (crimson, through amber, to pine), as ConfidenceRing
    draws it. `strength` (0 to 1) fades it toward the canvas's plain edge
    color, as a weak signal should look: 0 is no color at all.

    >>> confidence_color(1.0)
    '#1e6b45'
    """
    strength = min(max(float(strength), 0.0), 1.0)
    plain = flow_variables(theme)["--sf-edge"]
    return mix(color_at(confidence, scale), plain, 1.0 - strength)


def concept_color(concept: str, colors: ConceptColors | None = None) -> str:
    """A concept's color, as every chart on the screen draws it: from
    `colors`, else those in use (sifti.colors.use_concept_colors). Assign
    them over every concept the screen shows first, so the canvas and the
    charts beside it agree::

        colors = assign_concept_colors(concepts_in(graph) + concepts_in(charts))
        with use_concept_colors(colors):
            ...

    A concept without a color of its own gets "others"' gray.
    """
    chosen = current_concept_colors(colors)
    if chosen is None:
        raise ValueError(
            "concept_color needs concept colors: assign them over every "
            "concept on the screen (sifti.colors.assign_concept_colors), "
            "then pass them, or draw inside use_concept_colors(...)",
        )
    return chosen.color_of(concept)
