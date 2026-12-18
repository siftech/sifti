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

from collections.abc import Callable, Mapping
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
    "PINNED",
    "assistant_attention",
    "flow_labels",
    "flow_variables",
    "pin_vocabulary",
    "row",
    "save_toggled_pin",
    "teammate_attention",
    "with_pins",
    "your_attention",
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


# Who's looking where (siftflo's `highlighted` groups: the latest's ring and
# glow, everyone's faces), in the theme's colors: the person in its
# highlight (no face: it's them), the assistant in its teal with a spark,
# each teammate in their own color, kept by their id.


def your_attention(ids: Any, theme: Theme | None = None) -> dict[str, Any]:
    """The person's own pointing (hovering a list entry, say): a ring and
    glow in the theme's highlight, and no face."""
    return siftflo.attention(
        ids,
        color=current_theme(theme).app.highlight,
        label=tr("You"),
        face=False,
    )


def assistant_attention(
    ids: Any,
    *,
    label: str | None = None,
    theme: Theme | None = None,
) -> dict[str, Any]:
    """The assistant's attention (an AI talking about nodes): the theme's
    assistant teal, its face a spark, its label on hover (default
    "Assistant", translated)."""
    return siftflo.attention(
        ids,
        color=current_theme(theme).app.assistant,
        label=label or tr("Assistant"),
        icon="work",
    )


def teammate_attention(
    user: Any,
    ids: Any,
    theme: Theme | None = None,
) -> dict[str, Any]:
    """A teammate's attention: their color (teammate_color, from their id,
    so it's theirs in every session), their initials on their face, their
    name on hover. `user` is a sifti.users.User, or anything with an `id`
    and a `name`."""
    from .theme import teammate_color

    name = str(getattr(user, "name", "") or user.id)
    words = name.split()
    initials = "".join(word[0] for word in words[:2]).upper() or name[:1].upper()
    return siftflo.attention(
        ids,
        color=teammate_color(user.id, theme),
        label=name,
        initials=initials,
    )


# The canvas's pin (siftflo 0.13.0's toggle marks): a mark a person sets on a
# node, saved in their profile (sifti.profile).
PINNED = "pinned"


def pin_vocabulary() -> dict[str, Any]:
    """The pinned toggle mark, its words in the reader's language, as a
    vocabulary to merge into a graph's."""
    return {
        "marks": {
            PINNED: {
                "label": tr("Pinned"),
                "offer": tr("Pin"),
                "icon": "pin",
                "toggle": True,
            },
        },
    }


def with_pins(
    graph: Any,
    kind: str,
    *,
    item: Callable[[Mapping[str, Any]], Any] | None = None,
) -> dict[str, Any]:
    """`graph` (a FlowGraph, or a dict of its shape) as a dict, with the
    pinned toggle mark in its vocabulary and on each node the person has
    pinned as `kind`: a node's item is its id, or item(node) (its `data`'s
    record id, say). Flow(graph, pins=kind) does this itself."""
    from . import profile as profiles

    shaped = graph.to_plotly_json() if hasattr(graph, "to_plotly_json") else graph
    shaped = dict(shaped or {})
    vocabulary = dict(shaped.get("vocabulary") or {})
    marks = {**(vocabulary.get("marks") or {}), **pin_vocabulary()["marks"]}
    vocabulary["marks"] = marks
    shaped["vocabulary"] = vocabulary
    pinned = profiles.pinned_items(kind)
    item_of = item or (lambda node: node.get("id"))
    nodes = []
    for node in shaped.get("nodes") or []:
        marked = [mark for mark in node.get("marks") or [] if mark != PINNED]
        if str(item_of(node)) in pinned:
            marked.append(PINNED)
        nodes.append({**node, "marks": marked or None})
    shaped["nodes"] = nodes
    return shaped


def save_toggled_pin(
    toggled: Mapping[str, Any] | None,
    kind: str,
    *,
    item: Callable[[Mapping[str, Any]], Any] | None = None,
    title: str | Callable[[Mapping[str, Any]], str | None] | None = None,
) -> bool:
    """Save a pin a person flipped on the canvas (its `toggledMark` event)
    in their profile, as `kind`: the item is the node's id, or item(event)
    (from the event's `data`, say); the title kept with the pin is `title`
    (or title(event)). Call it from the app's callback on toggledMark. True
    once saved; False for another mark, no event, or no profile."""
    from . import profile as profiles

    if not toggled or toggled.get("mark") != PINNED:
        return False
    found = str(item(toggled) if item else toggled.get("id"))
    if not toggled.get("on"):
        return profiles.unpin(kind, found)
    named = title(toggled) if callable(title) else title
    return profiles.pin(kind, found, named)


def Flow(  # noqa: N802  (a component, named as Dash's are)
    graph: Any = None,
    *,
    theme: Theme | None = None,
    labels: Mapping[str, str] | None = None,
    colorMode: str | None = None,  # noqa: N803  (siftflo's prop, by its name)
    style: Mapping[str, Any] | None = None,
    pins: str | None = None,
    **props: Any,
) -> Any:
    """siftflo's canvas showing `graph` (a FlowGraph, or a dict of its
    shape), in sifti's theme: its colors and font (`style` adds to them, and
    wins), light or dark as the theme's page is (unless `colorMode` says),
    and its words in the reader's language (`labels` adds to them). pins: a
    kind, to offer a pin on every node and show the person's pins of that
    kind (with_pins; nodes' ids are the items); save what they flip with
    save_toggled_pin in a callback on toggledMark. Every other keyword is
    siftflo.Flow's: `id`, `measures`, `levelZoom`, `calloutMode`,
    `fitView`, and the rest."""
    active = current_theme(theme)
    if pins is not None:
        graph = with_pins(graph, pins)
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
