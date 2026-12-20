"""Plain-Dash building blocks for putting analyses on a web page.

Built from Dash's own HTML elements and styled from the active theme's app style,
so they work in any Dash app, with or without Mantine or other component
libraries, and can't restyle the rest of the page.

Install with `pip install 'sifti[dash]'`.
"""

from __future__ import annotations

import itertools
import json
import logging
import re
import threading
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal, NoReturn

from ._optional import require
from .findings import (
    Finding,
    attach_findings,
    claim_anchor,
    claim_chart_order,
    findings_of,
    omnibus_of,
    record_findings,
    stamp_findings,
)
from .significance import ARROWS
from .style import prefers_interactive
from .theme import Theme, contrast_ratio, current_theme, mix
from .values import format_value, split_inline, value_items

if TYPE_CHECKING:  # for annotations: charts import plotly when drawn
    import plotly.graph_objects as go

# Fail at import with an install hint, rather than deep inside a callback.
dash = require("dash", extra="dash")
from dash import dcc, html  # noqa: E402  (must follow the require() check above)

from .i18n import tr, tr_plural  # noqa: E402

DEFAULT_EMPTY_MESSAGE = "Nothing to show for these filters."


# Spacing sizes, as Mantine's defaults: margins can be given by name.
SPACING = {"xs": 10, "sm": 12, "md": 16, "lg": 20, "xl": 32}
Spacing = int | float | str
MARGIN_KEYS = ("m", "mx", "my", "mt", "mb", "ml", "mr", "ms", "me")
PADDING_KEYS = ("p", "px", "py", "pt", "pb", "pl", "pr", "ps", "pe")


def spacing(value: Spacing) -> str:
    """A spacing size as CSS: "xs" to "xl" (SPACING), a number of pixels, or
    any other CSS length ("1rem", "auto") as it is."""
    if isinstance(value, str) and value in SPACING:
        return f"{SPACING[value]}px"
    if isinstance(value, (int, float)):
        return f"{value}px"
    return value


# Panel takes a parameter named spacing (the gap between its children), which
# hides the function inside it; it uses this name instead.
_spacing_css = spacing


def margin_style(
    *,
    m: Spacing | None = None,
    mx: Spacing | None = None,
    my: Spacing | None = None,
    mt: Spacing | None = None,
    mb: Spacing | None = None,
    ml: Spacing | None = None,
    mr: Spacing | None = None,
    ms: Spacing | None = None,
    me: Spacing | None = None,
    default: Spacing | None = None,
) -> dict[str, str]:
    """Mantine-style margin props as CSS: each side takes the most specific
    value given (mt over my over m over default). ms / me (start / end) are
    logical sides, flipping for right-to-left text, and take the place of
    ml / mr. Sides with no value are left out."""
    return _side_style(
        "margin",
        (m, mx, my, mt, mb, ml, mr, ms, me),
        default,
    )


def padding_style(
    *,
    p: Spacing | None = None,
    px: Spacing | None = None,
    py: Spacing | None = None,
    pt: Spacing | None = None,
    pb: Spacing | None = None,
    pl: Spacing | None = None,
    pr: Spacing | None = None,
    ps: Spacing | None = None,
    pe: Spacing | None = None,
    default: Spacing | None = None,
) -> dict[str, str]:
    """Mantine-style padding props as CSS, as margin_style does margins.
    `default` may be a CSS shorthand ("12px 16px"), giving each side its own
    default, so naming one side (pt=0) keeps the others' defaults."""
    return _side_style(
        "padding",
        (p, px, py, pt, pb, pl, pr, ps, pe),
        default,
    )


def _side_style(
    prefix: str,
    props: tuple[Spacing | None, ...],
    default: Spacing | None,
) -> dict[str, str]:
    """The shared rule for margin and padding props: (all, x, y, top,
    bottom, left, right, start, end), the most specific winning."""
    every, horizontal, vertical, top, bottom, left, right, start, end = props
    fallback = _shorthand_sides(default)

    def first(*values: Spacing | None) -> str | None:
        return next((spacing(value) for value in values if value is not None), None)

    sides = {
        f"{prefix}Top": first(top, vertical, every, fallback["top"]),
        f"{prefix}Bottom": first(bottom, vertical, every, fallback["bottom"]),
    }
    if start is not None:
        sides[f"{prefix}InlineStart"] = spacing(start)
    else:
        sides[f"{prefix}Left"] = first(left, horizontal, every, fallback["left"])
    if end is not None:
        sides[f"{prefix}InlineEnd"] = spacing(end)
    else:
        sides[f"{prefix}Right"] = first(right, horizontal, every, fallback["right"])
    return {side: value for side, value in sides.items() if value is not None}


def _shorthand_sides(default: Spacing | None) -> dict[str, Spacing | None]:
    """A default for each side: one value for all, or a CSS shorthand of one
    to four values ("12px 16px": top and bottom 12px, left and right 16px)."""
    if not isinstance(default, str) or default in SPACING:
        return dict.fromkeys(("top", "right", "bottom", "left"), default)
    parts = default.split()
    if len(parts) not in (1, 2, 3, 4):
        raise ValueError(f"not a CSS spacing shorthand: {default!r}")
    top, right, bottom, left = {
        1: lambda first: (first, first, first, first),
        2: lambda vertical, side: (vertical, side, vertical, side),
        3: lambda top, side, bottom: (top, side, bottom, side),
        4: lambda top, right, bottom, left: (top, right, bottom, left),
    }[len(parts)](*parts)
    return {"top": top, "right": right, "bottom": bottom, "left": left}


def _collapsible_panel(
    title_parts: list[Any],
    description_parts: list[Any],
    content: Any,
    *,
    expanded: bool,
    show_description: bool,
    chevron_position: str,
    gap: str,
    align: str,
    outer_style: dict[str, Any],
    classes: str,
    hidden: bool,
    props: dict[str, Any],
) -> Any:
    """A panel that folds: a native <details>, its title row the <summary>
    (keyboard operable and announced as expanded or collapsed by the browser
    itself), with a chevron at its left (turning from right to down) or its
    right (from down to up): sifti.css turns it by the class. With an id,
    sifti.js remembers the
    reader's choice for the tab's session, so a redraw keeps it."""
    shown = [*title_parts, *(description_parts if show_description else [])]
    heading = html.Div(shown, style={"flex": "1", "minWidth": 0, "textAlign": align})
    chevron = html.Span(className="sifti-panel-chevron", **{"aria-hidden": "true"})
    summary = html.Summary(
        [chevron, heading] if chevron_position == "left" else [heading, chevron],
        className=f"sifti-panel-toggle sifti-panel-chevron-{chevron_position}",
    )
    body = [*([] if show_description else description_parts), content]
    if body[:-1]:  # a description above the content, spaced as a header is
        body = [html.Div(body[:-1], style={"marginBottom": gap}), content]
    remembered = props.get("id")
    if remembered is not None:  # sifti.js keys the remembered state by this
        key = (
            json.dumps(remembered, sort_keys=True, separators=(",", ":"))
            if isinstance(remembered, Mapping)
            else str(remembered)
        )
        props = {**props, "data-sifti-key": key}
    return html.Details(
        [summary, html.Div(body, className="sifti-panel-body")],
        open=expanded,
        # The space below an open title row: CSS can't read the panel's gap.
        style={**outer_style, "--sifti-panel-gap": gap},
        className=f"{classes} sifti-panel-collapsible",
        hidden=hidden,
        **props,
    )


def _horizontal_margins(margins: Mapping[str, str]) -> str | None:
    """The horizontal margins as one CSS sum ("6px + 1rem"), or None."""
    start = margins.get("marginInlineStart") or margins.get("marginLeft")
    end = margins.get("marginInlineEnd") or margins.get("marginRight")
    parts = [part for part in (start, end) if part and part not in ("0", "0px")]
    return " + ".join(parts) or None


# Title and description sizes per Panel size, in pixels: Mantine's scale for
# an InputWrapper's label and description.
PANEL_TEXT_SIZES = {
    "xs": (12, 10),
    "sm": (14, 12),
    "md": (16, 14),
    "lg": (18, 16),
    "xl": (20, 18),
}


def Panel(
    children: Any,
    *,
    title: Any = None,
    description: str | None = None,
    collapsible: bool = False,
    expanded: bool = True,
    collapsed_layout: Literal["compact", "full"] = "compact",
    chevron_position: Literal["left", "right"] = "left",
    papered: bool = False,
    scroll_h: int | str | None = None,
    scroll_w: int | str | None = None,
    h: int | str | None = None,
    w: int | str | None = None,
    gap: int | str = 6,
    align: Literal["left", "center", "right"] = "left",
    content_align: Literal["left", "center", "right"] = "left",
    arrange: Literal["row", "stack"] | None = None,
    spacing: Spacing = "sm",
    wrap: bool = False,
    align_items: str | None = None,
    justify: str | None = None,
    size: Literal["xs", "sm", "md", "lg", "xl"] | None = None,
    display: str | None = None,
    hidden: bool = False,
    affix: bool | Mapping[str, Any] | None = None,
    m: Spacing | None = None,
    mx: Spacing | None = None,
    my: Spacing | None = None,
    mt: Spacing | None = None,
    mb: Spacing | None = None,
    ml: Spacing | None = None,
    mr: Spacing | None = None,
    ms: Spacing | None = None,
    me: Spacing | None = None,
    p: Spacing | None = None,
    px: Spacing | None = None,
    py: Spacing | None = None,
    pt: Spacing | None = None,
    pb: Spacing | None = None,
    pl: Spacing | None = None,
    pr: Spacing | None = None,
    ps: Spacing | None = None,
    pe: Spacing | None = None,
    theme: Theme | None = None,
    style: Mapping[str, Any] | None = None,
    **props: Any,
) -> html.Div:
    """A titled, optionally bordered and scrollable container for any content.

    papered=True frames it (the theme's surface color, a border, rounded
    corners); off by default, so panels sit flush unless asked to stand out.

    Margins work as in Mantine: m (all sides), mx / my (horizontal /
    vertical), mt, mb, ml, mr, and ms / me (start / end: they flip for
    right-to-left text). The more specific wins (m="md", mt=0). Sizes are
    "xs" to "xl" (SPACING, Mantine's defaults), numbers (pixels), or CSS.
    Padding works the same way (p, px, py, pt, pb, pl, pr, ps, pe), starting
    from the theme's panel_padding when papered, so pt=0 removes only the
    top padding.

    `align` aligns the title and description. `content_align` places the
    content: it moves only children narrower than the panel (a small pie, a
    property listing), since full-width ones, graphs included, have nowhere
    to go.

    `title` is text, or components laid out as one row (a timestamp, a name,
    and a summary, say).

    collapsible=True folds the panel under its title row, a native
    <details>: the whole row toggles it (keyboard operable, announced as
    expanded or collapsed), with a chevron whose turn follows its side, as
    the two common conventions have it. chevron_position="left" (the
    default) is a disclosure triangle, before the title: pointing right when
    closed, down when open, as tree views and the browser's own <details>
    do. "right" is an accordion's, after the title: down when closed, up
    when open, as Mantine's Accordion does. `expanded` is how it starts. Collapsed, only the title row
    shows (collapsed_layout="compact", the default), or the title row and the
    description ("full"); open, the description and content show as on any
    panel. With an id, the reader's choice is remembered for the tab's session
    (sessionStorage, by sifti.js), so a redraw keeps the panel as they left
    it; a panel never toggled starts as `expanded`. papered, sizes, margins,
    padding, and scroll_h apply as they do to any panel.

    `gap` is the space between the title/description and the content (pixels,
    or a CSS size). `scroll_h`/`scroll_w` cap the content's size and scroll
    beyond it. `h`/`w`
    size the whole panel. Integers are pixels; strings pass through as CSS
    ("50vh", "100%"). `style` and any other keyword arguments (id, className, ...)
    always apply to the outermost element.

    arrange="row" or "stack" lays the children out as a flex row or column
    (FlexRow and FlexStack, with a panel around them): spacing is the gap
    between them ("xs" to "xl", pixels, or CSS; gap stays the space below the
    title), wrap lets a row wrap, and align_items and justify are the CSS
    flex alignments.

    size="xs" to "xl" scales the title and description together, as Mantine's
    InputWrapper does its label and description (PANEL_TEXT_SIZES), so a
    panel beside Mantine inputs of the same size matches them. Without it,
    the title takes the theme's heading size, and the description 13px.

    display sets the panel's CSS display ("block", "none", "flex", ...).
    hidden hides it, keeping its content (and the state in it) for callbacks.
    To show and hide a panel from a callback, use Output(id, "hidden") with
    True or False: it changes only that, while Output(id, "style") would
    replace the panel's whole style. hidden wins over any display (a
    sifti.css rule for panels, which carry the class sifti-panel).

    affix=True (or options) floats the panel over the page, opened and closed
    by a button pinned to a corner (Mantine's Affix and Popover; needs
    sifti[mantine]): see affixed for its options. Its contents stay
    mounted while closed, so callbacks and what's in it survive.

    Arguments: children: what the panel holds; description: a muted line under the
    title; collapsible: folds the panel under its title row, which toggles it;
    collapsed_layout: folded, "compact" shows the title row, "full" the description too;
    chevron_position: "left" (a disclosure triangle) or "right" (an accordion's);
    papered: frames the panel (the theme's surface, a border, rounded corners);
    scroll_h: caps the content's height, scrolling beyond it; scroll_w: caps the
    content's width, scrolling beyond it; align: aligns the title and description;
    content_align: places content narrower than the panel; arrange: "row" or "stack"
    lays the children out as a flex row or column; spacing: with arrange, the gap
    between the children; wrap: with arrange="row", lets the row wrap; align_items: with
    arrange, the CSS flex alignment across; justify: with arrange, the CSS flex
    alignment along; size: "xs" to "xl" scales the title and description together, as a
    Mantine input's label; affix: floats the panel over the page, behind a button pinned
    to a corner (True, or options).
    """
    app = current_theme(theme).app
    if size is not None and size not in PANEL_TEXT_SIZES:
        sizes = ", ".join(PANEL_TEXT_SIZES)
        raise ValueError(f"size is one of {sizes}; got {size!r}")
    title_px, description_px = PANEL_TEXT_SIZES.get(size, (app.heading_size, 13))
    if collapsed_layout not in ("compact", "full"):
        raise ValueError(
            f"collapsed_layout is compact or full; got {collapsed_layout!r}",
        )
    if chevron_position not in ("left", "right"):
        raise ValueError(
            f"chevron_position is left or right; got {chevron_position!r}",
        )
    header = []
    title_style = {
        "color": app.heading,
        "fontWeight": app.heading_weight,
        "fontSize": f"{title_px}px",
    }
    if isinstance(title, (list, tuple)):  # components: one row, centered
        title_style.update(
            display="flex",
            alignItems="center",
            gap=_spacing_css("xs"),
            flexWrap="wrap",
            minWidth=0,
        )
    has_title = title is not None and title != ""
    if has_title:
        header.append(html.Div(title, style=title_style))
    if description:
        header.append(
            html.Div(
                description,
                style={"color": app.muted_text, "fontSize": f"{description_px}px"},
            ),
        )
    # The title row, then the description: a collapsible panel places them apart.
    title_parts, description_parts = header[: int(has_title)], header[int(has_title) :]
    if header and not collapsible:
        # One spacing rule below whatever header there is, title or description.
        header = [
            html.Div(
                header,
                style={"marginBottom": _css_size(gap), "textAlign": align},
            ),
        ]

    content_style: dict[str, Any] = {}
    if arrange is not None:
        # The body as a flex row or column of the children: FlexRow and
        # FlexStack, with a panel's title, frame, and spacing around them.
        if arrange not in ("row", "stack"):
            raise ValueError(f"arrange is row or stack; got {arrange!r}")
        content_style.update(
            display="flex",
            flexDirection="row" if arrange == "row" else "column",
            gap=_spacing_css(spacing),
            flexWrap="wrap" if wrap else "nowrap",
        )
        if align_items is not None:
            content_style["alignItems"] = align_items
        if justify is not None:
            content_style["justifyContent"] = justify
    elif content_align != "left":
        # A column whose children keep their own widths, placed as asked.
        content_style.update(
            display="flex",
            flexDirection="column",
            alignItems={"center": "center", "right": "flex-end"}[content_align],
        )
    if scroll_h is not None:
        content_style.update(maxHeight=_css_size(scroll_h), overflowY="auto")
    if scroll_w is not None:
        content_style.update(maxWidth=_css_size(scroll_w), overflowX="auto")
    content = html.Div(children, style=content_style)

    outer_style: dict[str, Any] = {
        "fontFamily": app.font_family,
        "color": app.text,
        "boxSizing": "border-box",
    }
    if papered:
        outer_style.update(
            background=app.surface,
            border=f"1px solid {app.border}",
            borderRadius=app.panel_radius,
        )
    outer_style.update(
        padding_style(
            p=p,
            px=px,
            py=py,
            pt=pt,
            pb=pb,
            pl=pl,
            pr=pr,
            ps=ps,
            pe=pe,
            default=app.panel_padding if papered else None,  # framed: room inside
        ),
    )
    margins = margin_style(
        m=m,
        mx=mx,
        my=my,
        mt=mt,
        mb=mb,
        ml=ml,
        mr=mr,
        ms=ms,
        me=me,
        default=6 if papered else None,  # framed panels keep a little room
    )
    outer_style.update(margins)
    if h is not None:
        outer_style["height"] = _css_size(h)
    if w is not None:
        outer_style["width"] = _css_size(w)
        horizontal = _horizontal_margins(margins)
        if horizontal and isinstance(w, str) and w.endswith("%"):
            # Padding and border fit inside (border-box), but margins don't:
            # without this, a 100% panel with margins overflows its container.
            outer_style["width"] = f"calc({w} - ({horizontal}))"
    if display is not None:
        outer_style["display"] = display
    outer_style.update(style or {})  # a copy: the caller's dict is never modified
    # The class lets sifti.css make hidden win over any inline display; a
    # caller's own className is kept alongside it.
    own = "sifti-panel"
    classes = " ".join(filter(None, [own, props.pop("className", None)]))
    if collapsible:
        panel = _collapsible_panel(
            title_parts,
            description_parts,
            content,
            expanded=expanded,
            show_description=collapsed_layout == "full",
            chevron_position=chevron_position,
            gap=_css_size(gap),
            align=align,
            outer_style=outer_style,
            classes=classes,
            hidden=hidden,
            props=props,
        )
    else:
        panel = html.Div(
            [*header, content],
            style=outer_style,
            className=classes,
            hidden=hidden,
            **props,
        )
    if not affix:
        return panel
    options = {} if affix is True else dict(affix)
    unknown = sorted(set(options) - set(AFFIX_OPTIONS))
    if unknown:
        known = ", ".join(AFFIX_OPTIONS)
        raise TypeError(f"unknown affix options: {', '.join(unknown)}; known: {known}")
    return affixed(panel, **options)


# What affixed takes, beyond the panel: for a clear error on a typo.
AFFIX_OPTIONS = (
    "label",
    "icon",
    "color",
    "variant",
    "opened",
    "position",
    "side",
    "w",
    "id",
    "z_index",
)


def affixed(
    panel: Any,
    *,
    label: str | None = None,
    icon: str | None = None,
    color: str | None = None,
    variant: str = "filled",
    opened: bool = True,
    position: Mapping[str, Any] | None = None,
    side: str = "right",
    w: int | str | None = None,
    id: Any = None,
    z_index: int = 200,
) -> Any:
    """`panel` floating over the page, opened and closed by a button pinned
    to a corner: Panel(..., affix=...) calls this.

    label, icon, color, variant: the button (default: "Show/Hide", in the
    theme's color). opened: open at first. position: the button's corner,
    as CSS offsets (default {"bottom": 20, "left": 20}). side: where the
    panel opens from the button (right, left, top, bottom, ...). w: the
    floating panel's width. id: the popover's, for Output(id, "opened").

    The panel stays mounted while closed (its callbacks and contents
    survive), stays open while the user works elsewhere on the page, and
    closes on Escape.
    """
    dmc = require("dash_mantine_components", extra="mantine")
    from .i18n import tr

    app = current_theme().app
    button_icon = None
    if icon:
        from .mantine import Icon

        button_icon = Icon(icon)
    popover: dict[str, Any] = {
        "position": side,
        "withArrow": True,
        "shadow": "md",
        "opened": opened,
        "keepMounted": True,  # closed, not removed: state and callbacks survive
        "trapFocus": False,
        "closeOnClickOutside": False,
        "closeOnEscape": True,
    }
    if w is not None:
        popover["width"] = w
    if id is not None:
        popover["id"] = id
    return dmc.Affix(
        dmc.Popover(
            [
                dmc.PopoverTarget(
                    dmc.Button(
                        label if label is not None else tr("Show/Hide"),
                        leftSection=button_icon,
                        color=color or app.marks,
                        variant=variant,
                    ),
                ),
                dmc.PopoverDropdown(panel),
            ],
            **popover,
        ),
        position=dict(position or {"bottom": 20, "left": 20}),
        zIndex=z_index,
    )


# The least height an empty state gets: room for its message and padding.
EMPTY_MIN_HEIGHT = "56px"


def EmptyState(
    message: str = DEFAULT_EMPTY_MESSAGE,
    *,
    h: int | str | None = 160,
    theme: Theme | None = None,
) -> html.Div:
    """A quiet placeholder for "no data", instead of a chart with empty axes.

    Padded inside its dashed border, and never shorter than EMPTY_MIN_HEIGHT:
    charts that size themselves by rows (rank, delta) would otherwise give it
    almost no height when there are no rows.

    Arguments: message: what to say.
    """
    # Translated when shown, not at import: the default is an English
    # constant, and callers' messages translate here too (an already
    # translated message isn't an English key, so it passes unchanged).
    message = tr(message)
    app = current_theme(theme).app
    return html.Div(
        message,
        style={
            "display": "flex",
            "alignItems": "center",
            "justifyContent": "center",
            "textAlign": "center",
            "boxSizing": "border-box",
            "padding": "12px 16px",
            "height": _css_size(h) if h is not None else None,
            "minHeight": EMPTY_MIN_HEIGHT,
            "color": app.muted_text,
            "fontFamily": app.font_family,
            "fontSize": "13px",
            "border": f"1px dashed {app.border}",
            "borderRadius": app.panel_radius,
        },
    )


def WebGraph(
    figure: go.Figure,
    *,
    title: str | None = None,
    description: str | None = None,
    interactive: bool | None = None,
    toolbar: bool = False,
    papered: bool = False,
    gap: int | str = 6,
    align: Literal["left", "center", "right"] = "left",
    content_align: Literal["left", "center", "right"] = "left",
    h: int | str | None = None,
    w: int | str | None = None,
    scroll_w: int | str | None = None,
    scroll_h: int | str | None = None,
    empty_message: str = DEFAULT_EMPTY_MESSAGE,
    show_omnibus: bool = True,
    id: str | dict[str, Any] | None = None,  # Dash's own name for component ids
    id_type: str | None = None,
    id_args: Mapping[str, Any] | None = None,
    theme: Theme | None = None,
    **graph_props: Any,
) -> html.Div:
    """Put a plotly figure on a Dash page, inside a Panel.

    * `interactive=None` follows the chart's own preference (see set_interactive):
      static charts skip hover and clicks, which is cheaper for small gauges.
    * `h`/`w` size the page element, and the figure stretches to fill it; without
      them the figure keeps its own size.
    * A figure with nothing to draw becomes an EmptyState showing `empty_message`.
    * gap is the space between the title/description and the chart.
    * scroll_w / scroll_h show a window of that size onto a larger chart and
      scroll the rest, e.g. a box plot of 200 categories that sized its own
      width (BoxChart does without `w`). The chart keeps its full size: its
      own width/height, or `w`/`h` if given.
    * Margin and padding props (m, mt, p, px, ...) go to the panel, as on
      Panel.
    * id names the graph, for callbacks; or id_type and id_args, for
      next_id(id_type, **id_args), the next pattern-matching id of that type
      (see next_id and id_section).
    * If the chart recorded findings, they're stamped with this chart's id,
      title, and a plain-text anchor (on the panel), and added to any active
      collect_findings() list, so a FindingsList can link here.
    """
    go = require("plotly.graph_objects", extra="charts")  # charts need plotly
    if id_type is not None:
        # First: findings and link anchors below are stamped with the id.
        if id is not None:
            raise ValueError(
                "give the graph an id, or an id_type for next_id, not both",
            )
        id = next_id(id_type, **(id_args or {}))
    overall = omnibus_of(figure) if show_omnibus else None
    if overall is not None:
        # The chart's omnibus result, as a muted line under the description:
        # whether its groups differ at all, either way it came out.
        app = current_theme(theme).app
        line = html.Div(
            overall["statement"],
            style={"color": app.muted_text, "fontSize": "12px", "marginTop": "2px"},
        )
        description = [description, line] if description else line
    # Margin and padding props style the panel, not the graph inside it.
    margins = {
        key: graph_props.pop(key)
        for key in (*MARGIN_KEYS, *PADDING_KEYS)
        if key in graph_props
    }
    panel_options = {
        **margins,
        "title": title,
        "description": description,
        "papered": papered,
        "gap": gap,
        "align": align,
        "content_align": content_align,
        "theme": theme,
    }
    if isinstance(w, str):
        # A CSS size ("100%", "40rem") sizes the panel, empty state included.
        panel_options["w"] = w
    if not _has_points(figure):
        return Panel(
            EmptyState(empty_message, h=h or 160, theme=theme),
            # One width: pixel or CSS, it sizes the empty panel either way.
            **{**panel_options, "w": w},
        )

    sized = go.Figure(figure)  # a copy: callers may show one figure in many places
    panel_props: dict[str, Any] = {}
    findings = findings_of(sized)
    if findings:
        figure_title = sized.layout.title.text if sized.layout.title else None
        chart_title = title or figure_title
        anchor = claim_anchor(id, chart_title)
        findings = stamp_findings(
            findings,
            chart_id=id,
            chart_title=chart_title,
            anchor=anchor,
            chart_order=claim_chart_order(),
        )
        attach_findings(sized, findings)
        record_findings(findings)
        if anchor:
            panel_props["id"] = anchor  # a link target for listings
    graph_style: dict[str, Any] = {}
    if h is not None:
        sized.update_layout(height=None, autosize=True)
        graph_style["height"] = _css_size(h)
    if isinstance(w, str):
        # The panel takes the CSS size (above) and the graph fills it: a graph
        # at 100% of a panel that shrinks to fit (as panels do in a row or
        # flex layout) would otherwise change nothing.
        sized.update_layout(width=None, autosize=True)
        graph_style["width"] = "100%"
    elif w is not None:
        sized.update_layout(width=None, autosize=True)
        graph_style["width"] = _css_size(w)
    elif isinstance(figure.layout.width, int):
        # A fixed-width chart (a small pie): the element matches it, so the
        # panel's content_align can place it; otherwise it would stay drawn
        # at the left of a full-width element.
        graph_style["width"] = _css_size(figure.layout.width)
    else:
        graph_style["width"] = "100%"  # explicit, so a centered column can't shrink it

    # To scroll, the graph element must be as large as the chart (by default it
    # takes its container's size and the chart is squeezed or clipped), and
    # plotly must not resize the chart to fit the window.
    scrolls = False
    for dimension, scroll, layout_size in (
        ("width", scroll_w, figure.layout.width),
        ("height", scroll_h, figure.layout.height),
    ):
        if scroll is None:
            continue
        full_size = graph_style.get(dimension) or (
            _css_size(layout_size) if isinstance(layout_size, int) else None
        )
        if full_size is not None:
            graph_style[dimension] = full_size
            graph_style[f"min{dimension.title()}"] = full_size
            scrolls = True

    is_interactive = prefers_interactive(figure) if interactive is None else interactive
    graph_arguments: dict[str, Any] = {
        "figure": sized,
        "style": graph_style,
        "config": {
            "displayModeBar": toolbar,
            "staticPlot": not is_interactive,
            "displaylogo": False,
            "responsive": not scrolls,
        },
        **graph_props,
    }
    if id is not None:
        graph_arguments["id"] = id
    return Panel(
        dcc.Graph(**graph_arguments),
        scroll_w=scroll_w,
        scroll_h=scroll_h,
        **panel_options,
        **panel_props,
    )


def FindingsList(
    findings: list[Finding],
    *,
    title: str | None = "Findings",
    group_by_chart: bool = True,
    collapsed: bool = True,
    max_items: int | None = None,
    empty_message: str | None = None,
    theme: Theme | None = None,
    **panel_options: Any,
) -> html.Div:
    """A listing of findings, linking down to the charts they came from.

    Typically fed from collect_findings() around a screen's charts, and placed
    above them. It's a Panel, so panel options pass through: e.g. scroll_h=300
    to cap its height and scroll the rest.

    * group_by_chart=True (the default) gives one collapsible group per chart
      (plain HTML <details>, no Dash callbacks needed), closed unless
      collapsed=False. Each group's summary shows the chart's title and a
      tally ("3 findings ▼2 ▲1"); inside are a link to the chart and its
      findings, strongest first. Groups follow the charts' order on the page
      (when collected with collect_findings; otherwise each chart's strongest
      finding). Charts without findings don't appear.
    * group_by_chart=False lists every finding flat, strongest first, each
      with its own link.
    * max_items caps the findings shown, strongest first.
    * With nothing to list, shows empty_message, or nothing if it's None.

    Arguments: title: the list's title; group_by_chart: one collapsible group per chart
    (else one flat list, strongest first); collapsed: the groups start closed;
    max_items: shows at most this many findings, strongest first; empty_message: what to
    say with nothing to list (None: nothing).
    """
    app = current_theme(theme).app
    shown = findings if max_items is None else findings[:max_items]
    if group_by_chart:
        rows = [
            _finding_group(group, app=app, collapsed=collapsed)
            for group in _group_by_chart(shown)
        ]
    else:
        rows = [_finding_line(finding, app=app, link=True) for finding in shown]
    if len(shown) < len(findings):
        rows.append(
            html.Div(
                tr("…and {count} more", count=len(findings) - len(shown)),
                style={"color": app.muted_text, "fontSize": "12px"},
            ),
        )
    if not rows:
        if empty_message is None:
            return html.Div()
        rows = [html.Div(empty_message, style={"color": app.muted_text})]
    return Panel(rows, title=title, theme=theme, **panel_options)


def _group_by_chart(findings: list[Finding]) -> list[list[Finding]]:
    """Findings grouped by the chart they came from: groups in the charts'
    page order (charts without one after, by their strongest finding), and
    each group strongest first."""
    groups: dict[str, list[Finding]] = {}
    for finding in findings:
        key = finding.anchor or repr(finding.chart_id) or finding.chart_title or ""
        groups.setdefault(key, []).append(finding)
    ordered = [
        sorted(group, key=lambda found: found.sort_key) for group in groups.values()
    ]

    def page_position(group: list[Finding]) -> tuple[bool, int, tuple[float, float]]:
        order = group[0].chart_order
        return (order is None, order if order is not None else 0, group[0].sort_key)

    return sorted(ordered, key=page_position)


def _finding_line(finding: Finding, *, app: Any, link: bool) -> html.Div:
    """One finding: its direction arrow and sentence, optionally a chart link."""
    parts: list[Any] = [
        html.Span(
            ARROWS.get(finding.direction, "•"),
            style={"color": app.muted_text, "marginRight": "6px"},
        ),
        finding.statement,
    ]
    if link and finding.anchor:
        parts += [" ", _chart_link(finding, app=app)]
    return html.Div(parts, style={"marginBottom": "4px", "fontSize": "13px"})


def _chart_link(finding: Finding, *, app: Any, text: str | None = None) -> html.A:
    return html.A(
        text or f"→ {finding.chart_title or 'chart'}",
        href=f"#{finding.anchor}",
        style={"color": app.muted_text, "whiteSpace": "nowrap"},
    )


def _finding_group(group: list[Finding], *, app: Any, collapsed: bool) -> html.Details:
    """A collapsible group of one chart's findings, with a tally in its summary."""
    first = group[0]
    label = first.chart_title or (
        str(first.chart_id) if first.chart_id is not None else "Findings"
    )
    higher = sum(finding.direction == "higher" for finding in group)
    lower = sum(finding.direction == "lower" for finding in group)
    tally = [f"{len(group)} finding{'s' if len(group) != 1 else ''}"]
    if lower:
        tally.append(f"{ARROWS['lower']}{lower}")
    if higher:
        tally.append(f"{ARROWS['higher']}{higher}")
    summary = html.Summary(
        [
            html.Span(label, style={"fontWeight": app.heading_weight}),
            html.Span(
                " · " + " ".join(tally),
                style={"color": app.muted_text, "marginLeft": "4px"},
            ),
        ],
        style={"cursor": "pointer", "fontSize": "13px", "padding": "2px 0"},
    )
    body: list[Any] = []
    if first.anchor:
        body.append(
            html.Div(
                _chart_link(first, app=app, text=tr("→ go to chart")),
                style={"fontSize": "12px", "marginBottom": "4px"},
            ),
        )
    body += [_finding_line(finding, app=app, link=False) for finding in group]
    return html.Details(
        [summary, html.Div(body, style={"paddingLeft": "16px", "marginTop": "4px"})],
        open=not collapsed,
        style={"marginBottom": "4px"},
    )


def _css_size(value: int | str) -> str:
    return f"{value}px" if isinstance(value, int) else value


# Trace types that draw from data arrays, so "no array data" means "empty".
# Every other type (indicator gauges, sankey, tables, ...) counts as drawable.
_ARRAY_TRACE_TYPES = {
    "choroplethmap": ("locations",),  # sifti.geo's maps
    "bar": ("x", "y"),
    "barpolar": ("r",),
    "box": ("x", "y"),
    "funnel": ("x", "y"),
    "heatmap": ("z",),
    "histogram": ("x", "y"),
    "pie": ("values", "labels"),
    "scatter": ("x", "y"),
    "scattergl": ("x", "y"),
    "scatterpolar": ("r",),
    "treemap": ("labels",),
    "violin": ("x", "y"),
}


def _has_points(figure: go.Figure) -> bool:
    """True if any trace has something to draw."""
    for trace in figure.data:
        array_attributes = _ARRAY_TRACE_TYPES.get(trace.type)
        if array_attributes is None:
            return True
        for attribute in array_attributes:
            values = getattr(trace, attribute, None)
            if values is not None and len(values) > 0:
                return True
    return False


# ------------------------------------------------- property listings

# How strongly chips are tinted with the text color, over the page background.
CHIP_TINT = 0.08


def ValueChip(value: Any, *, theme: Theme | None = None) -> Any:
    """One value as a small chip; a Dash component passes through unchanged."""
    if hasattr(value, "_type") or hasattr(value, "to_plotly_json"):
        return value  # already a component: the caller decided how it looks
    app = current_theme(theme).app
    text = format_value(value)
    return html.Span(
        text,
        title=text,  # full text on hover, in case the chip is cut short
        style={
            "background": mix(app.background, app.text, CHIP_TINT),
            "color": app.muted_text if text == "—" else app.text,
            "borderRadius": "4px",
            "padding": "0 6px",
            "fontSize": "12px",
            "lineHeight": "18px",
            "whiteSpace": "nowrap",
            "maxWidth": "240px",
            "overflow": "hidden",
            "textOverflow": "ellipsis",
            "display": "inline-block",
            "verticalAlign": "middle",
        },
    )


# ---------------------------------------------------------------- Markdown

# App-wide defaults for sifti's Markdown (configure_markdown sets them).
_MARKDOWN_DEFAULTS: dict[str, bool] = {"math": False, "escape_currency": False}


def configure_markdown(
    *,
    math: bool | None = None,
    escape_currency: bool | None = None,
) -> dict[str, bool]:
    """Set, once per app, how sifti's Markdown renders where a call doesn't
    say: math (LaTeX through MathJax: $...$ inline, $$...$$ displayed), and
    escape_currency (a "$" before a digit escaped first, so $21,000 reads as
    money, not the start of a formula). Only what's given changes; both are
    off until set. Returns the defaults as they now are."""
    if math is not None:
        _MARKDOWN_DEFAULTS["math"] = bool(math)
    if escape_currency is not None:
        _MARKDOWN_DEFAULTS["escape_currency"] = bool(escape_currency)
    return dict(_MARKDOWN_DEFAULTS)


def markdown_default(name: str, given: bool | None) -> bool:
    """An option as given, else the app-wide default."""
    return _MARKDOWN_DEFAULTS[name] if given is None else bool(given)


# Code (fenced blocks, and inline spans with matching backtick runs) and
# displayed math ($$...$$, or an unclosed $$ to the end, as when streaming).
_FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})")
_PROTECTED = re.compile(r"(`+)(?:.|\n)*?\1|\$\$(?:.|\n)*?(?:\$\$|\Z)")
_MONEY = re.compile(r"(?<!\\)\$(?=\d)")


def escape_currency(text: str) -> str:
    """Text with each "$" directly before a digit escaped ("\\$21,000"), so
    Markdown with math on shows money, not a formula. Left alone: a "$"
    already escaped, and anything inside code (fenced blocks, inline spans)
    or displayed math ($$...$$). It can misfire on real inline math starting
    with a digit ($2x + 1$), which is why it's a separate switch."""
    out: list[str] = []
    fence: str | None = None  # the open code fence, if inside one
    prose: list[str] = []

    def flush() -> None:
        if prose:
            out.append(_escape_prose("".join(prose)))
            prose.clear()

    for line in text.splitlines(keepends=True):
        opening = _FENCE.match(line)
        if fence is None and opening:
            flush()
            fence = opening.group(1)[0] * len(opening.group(1))
            out.append(line)
        elif fence is not None:
            out.append(line)
            closing = _FENCE.match(line)
            if closing and closing.group(1).startswith(fence[0] * len(fence)):
                fence = None
        else:
            prose.append(line)
    flush()
    return "".join(out)


def _escape_prose(text: str) -> str:
    """Escape money in text outside fenced code: inline code and displayed
    math kept as they are."""
    parts: list[str] = []
    last = 0
    for protected in _PROTECTED.finditer(text):
        parts.append(_MONEY.sub(r"\\$", text[last : protected.start()]))
        parts.append(protected.group(0))
        last = protected.end()
    parts.append(_MONEY.sub(r"\\$", text[last:]))
    return "".join(parts)


def Markdown(  # noqa: N802  (a component, named like one)
    text: str,
    *,
    math: bool | None = None,
    escape_currency: bool | None = None,
    **props: Any,
) -> Any:
    """sifti's Markdown: Dash's dcc.Markdown, with math (MathJax: $...$
    inline, $$...$$ displayed) when math=True, and, with
    escape_currency=True, each "$" before a digit escaped first, so amounts
    of money stay money. None takes the app's default (configure_markdown).
    Other keyword arguments (id, className, ...) reach dcc.Markdown.

    Arguments: text: the Markdown; math: renders $...$ and $$...$$ as math (MathJax);
    escape_currency: escapes each "$" before a digit, so amounts of money stay money.
    """
    shown = _escaped(text, escape_currency)
    return dcc.Markdown(shown, mathjax=markdown_default("math", math), **props)


def _escaped(text: str, escape: bool | None) -> str:
    if markdown_default("escape_currency", escape):
        return escape_currency(text)
    return text


def CodeView(
    code: str,
    language: str = "json",
    *,
    max_height: int | str | None = 400,
    copy: bool = True,
    theme: Theme | None = None,
    **props: Any,
) -> html.Div:
    """Code with syntax highlighting (json, xml, python, markdown, and the
    rest highlight.js knows), scrolling past max_height (pixels or CSS; None
    for no limit), with a Copy button that copies `code` exactly as given,
    never a rendering of it. The button stays in the corner as the code
    scrolls. Other keyword arguments (id, className, style) reach the outer
    box; to show other code, return a new CodeView into its container.

    Arguments: code: the code, copied exactly as given; language: its language, for
    highlighting ("json", "python", "xml", ...); max_height: where it starts scrolling
    (pixels or CSS, None: never); copy: the Copy button.
    """
    app = current_theme(theme).app
    # Highlighting colors for the page: whichever of black or white text
    # reads better on the background says whether it's light or dark.
    dark = contrast_ratio(app.background, "#ffffff") > contrast_ratio(
        app.background,
        "#000000",
    )
    # A fence longer than any run of backticks in the code, so the code can
    # contain fences of its own (Markdown, say) without ending the block.
    fence = "`" * max(3, _longest_backticks(code) + 1)
    children: list[Any] = [
        html.Div(
            dcc.Markdown(
                f"{fence}{language}\n{code}\n{fence}",
                highlight_config={"theme": "dark" if dark else "light"},
                className="sifti-code-view-code",
            ),
            style={
                "maxHeight": _css_size(max_height) if max_height else None,
                "overflow": "auto",
            },
        ),
    ]
    if copy:
        children.append(
            dcc.Clipboard(
                content=code,
                title=tr("Copy"),
                className="sifti-code-view-copy",
                style={
                    "position": "absolute",
                    "top": "6px",
                    "right": "10px",
                    "cursor": "pointer",
                    "color": app.muted_text,
                },
            ),
        )
    outer = {
        "position": "relative",
        "border": f"1px solid {app.border}",
        "borderRadius": "4px",
        **props.pop("style", {}),
    }
    given = props.pop("className", None)
    classes = " ".join(filter(None, ["sifti-code-view", given]))
    return html.Div(children, className=classes, style=outer, **props)


def _longest_backticks(text: str) -> int:
    """The longest run of backticks in some text."""
    longest = current = 0
    for character in text:
        current = current + 1 if character == "`" else 0
        longest = max(longest, current)
    return longest


def _css_size(size: int | str) -> str:
    return f"{size}px" if isinstance(size, (int, float)) else str(size)


def PropVal(
    prop: str,
    value: Any,
    *,
    max_inline: int = 3,
    divider: bool = False,
    theme: Theme | None = None,
) -> html.Div:
    """One property: a muted label over its value chips.

    A list shows max_inline values, then "+n more" opening the rest; the
    {"hover": [...]} marker collapses all of it into "n values".
    """
    app = current_theme(theme).app
    style: dict[str, Any] = {"padding": "0 10px"}
    if divider:
        # A border rather than a divider element, so it always matches the
        # block's own height.
        style["borderLeft"] = f"1px solid {app.border}"
    return html.Div(
        [
            html.Div(
                prop,
                style={
                    "fontSize": "11px",
                    "color": app.muted_text,
                    "marginBottom": "2px",
                    "whiteSpace": "nowrap",
                },
            ),
            _value_row(value, max_inline=max_inline, theme=theme),
        ],
        style=style,
    )


def PropVals(
    data: Mapping[str, Any],
    *,
    layout: Literal["inline", "stacked", "list"] = "inline",
    max_inline: int = 3,
    dividers: bool = True,
    before: Any = None,
    after: Any = None,
    align: Literal["start", "center", "end"] = "center",
    theme: Theme | None = None,
    style: Mapping[str, Any] | None = None,
    **props: Any,
) -> html.Div:
    """A compact listing of properties and their values.

        PropVals({"Documents": 4532, "Outlets": outlet_names, "Published": dates})

    Each property is a small block, a muted label over its value chips. Long
    lists show their first few values, then a "+n more" chip that opens the
    rest in a small card (a plain HTML <details>: opens on click, no callbacks
    or Mantine). Values are formatted by sifti.values.format_value.

    * layout="inline": blocks in a wrapping row, separated by thin dividers.
    * layout="stacked": labels and values in two aligned columns, for sidebars.
    * layout="list": each label above its value, one property per row, for
      narrow sidebars.
    * before / after: components (or lists of them) placed at either end.
    * align: how blocks of different heights line up in the inline layout
      (and labels against values in the stacked one): "center" by default.
    * style and other keyword arguments (id, className, ...) go to the
      outermost element, e.g. style={"marginTop": "12px"}.

    Arguments: layout: "inline" (a wrapping row), "stacked" (two aligned columns), or
    "list"; max_inline: how many of a list's values show before the rest are counted;
    dividers: thin dividers between properties; before: components placed before the
    properties (and `after`, after).
    """
    alignment = {"start": "flex-start", "center": "center", "end": "flex-end"}[align]
    active = current_theme(theme)
    app = active.app
    if layout not in ("inline", "stacked", "list"):
        raise ValueError(f"layout is inline, stacked, or list; got {layout!r}")
    if layout == "list":
        rows = [
            PropVal(prop, value, max_inline=max_inline, theme=active)
            for prop, value in data.items()
        ]
        children = [*_as_list(before), *rows, *_as_list(after)]
        container_style = {
            "display": "flex",
            "flexDirection": "column",
            "rowGap": "8px",
            "fontFamily": app.font_family,
        }
        container_style.update(style or {})
        return html.Div(children, style=container_style, **props)
    if layout == "stacked":
        cells: list[Any] = []
        for prop, value in data.items():
            cells += [
                html.Div(
                    prop,
                    style={"fontSize": "11px", "color": app.muted_text},
                ),
                _value_row(value, max_inline=max_inline, theme=active),
            ]
        body = html.Div(
            cells,
            style={
                "display": "grid",
                "gridTemplateColumns": "max-content 1fr",
                "columnGap": "12px",
                "rowGap": "4px",
                "alignItems": alignment,
            },
        )
        children = [*_as_list(before), body, *_as_list(after)]
        container_style: dict[str, Any] = {"fontFamily": app.font_family}
    else:
        blocks = [
            PropVal(
                prop,
                value,
                max_inline=max_inline,
                divider=dividers and (index > 0 or bool(_as_list(before))),
                theme=active,
            )
            for index, (prop, value) in enumerate(data.items())
        ]
        children = [*_as_list(before), *blocks, *_as_list(after)]
        container_style = {
            "display": "flex",
            "flexWrap": "wrap",
            "alignItems": alignment,
            "rowGap": "8px",
            "fontFamily": app.font_family,
        }
    container_style.update(style or {})
    return html.Div(children, style=container_style, **props)


def _value_row(value: Any, *, max_inline: int, theme: Theme | None) -> html.Div:
    items, collapse_all = value_items(value)
    shown, hidden = split_inline(items, max_inline, collapse_all=collapse_all)
    chips: list[Any] = [ValueChip(item, theme=theme) for item in shown]
    if hidden:
        label = (
            tr_plural("{count} value", "{count} values", len(hidden))
            if collapse_all
            else tr("+{count} more", count=len(hidden))
        )
        chips.append(_dropdown(label, hidden, theme=theme))
    return html.Div(
        chips,
        style={
            "display": "flex",
            "flexWrap": "wrap",
            "gap": "4px",
            "alignItems": "center",
        },
    )


def _dropdown(
    label: str,
    items: Iterable[Any],
    *,
    theme: Theme | None,
) -> html.Details:
    """A chip that opens a small floating card of more values on click."""
    app = current_theme(theme).app
    return html.Details(
        [
            html.Summary(
                ValueChip(label, theme=theme),
                style={"cursor": "pointer", "listStyle": "none"},
            ),
            html.Div(
                [ValueChip(item, theme=theme) for item in items],
                style={
                    "position": "absolute",
                    "top": "100%",
                    "left": 0,
                    "zIndex": 10,
                    "marginTop": "4px",
                    "background": app.surface,
                    "border": f"1px solid {app.border}",
                    "borderRadius": app.panel_radius,
                    "boxShadow": "0 4px 12px rgba(0,0,0,0.15)",
                    "padding": "6px",
                    "display": "flex",
                    "flexWrap": "wrap",
                    "gap": "4px",
                    "width": "max-content",
                    "maxWidth": "320px",
                    "maxHeight": "240px",
                    "overflowY": "auto",
                },
            ),
        ],
        style={"position": "relative", "display": "inline-block"},
    )


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return list(value) if isinstance(value, (list, tuple)) else [value]


def page_style(theme: Theme | None = None) -> dict[str, Any]:
    """CSS for a page's outer container in a theme: its background, text color,
    and font, so the page around sifti's panels follows the theme too.

        Output("shell", "style")  # from a callback that also rebuilds the page
    """
    app = current_theme(theme).app
    return {
        "background": app.background,
        "color": app.text,
        "fontFamily": app.font_family,
        "minHeight": "100vh",
    }


# ----------------------------------------------------------------- assets


def _serve_assets() -> None:
    """Have Dash serve sifti.css and sifti.js to every app that imports this
    module: Dash serves the files listed in a registered package's _css_dist
    and _js_dist (sifti's list its own)."""
    try:
        from dash.development.base_component import ComponentRegistry

        ComponentRegistry.registry.add("sifti")
    except (ImportError, AttributeError):  # a Dash without this mechanism
        logging.getLogger("sifti").warning(
            "sifti.css and sifti.js couldn't be registered with Dash",
        )


_serve_assets()


# ------------------------------------------------------------ element ids
#
# Pattern-matching ids for elements a page makes an unknown number of:
#
#     with id_section("claims"):               # optional
#         grid_id = next_id("grid", needle=claim, label="agree")
#         # {"type": "grid", "section": "claims", "index": 0, "needle": ..., ...}
#
# and callbacks match them with match_id, naming the same keys:
#
#     Input(match_id("grid", section="claims", needle=ALL, label=ALL), "data")
#
# Inside a section, numbering restarts each time the section is built, so the
# same page gives the same ids every time (and a callback rebuilding the
# section reproduces them); ids carry the section, so sections can't collide.
# Outside any section, ids have no section, and numbers come from one counter
# per type for the whole server process: never reused, so never colliding,
# though not the same from one render to the next. Use a section when ids
# must stay put across renders (persistence, a callback aimed at one index).

RESERVED_ID_KEYS = frozenset({"type", "index", "section"})


@dataclass
class _IdSection:
    path: str
    counters: dict[str, Iterator[int]] = field(default_factory=dict)


# The section being built, per request: Dash serves requests in parallel, and
# context variables keep each one's numbering its own.
_id_section: ContextVar[_IdSection | None] = ContextVar(
    "sifti_id_section",
    default=None,
)
_process_counters: dict[str, Iterator[int]] = {}
_process_lock = threading.Lock()


@contextmanager
def id_section(name: str) -> Iterator[str]:
    """Number next_id's ids afresh within this block, and mark them with the
    section (nested sections join with "/": "page/claims"). Yields the path."""
    parent = _id_section.get()
    path = name if parent is None else f"{parent.path}/{name}"
    token = _id_section.set(_IdSection(path))
    try:
        yield path
    finally:
        _id_section.reset(token)


from .ids import id_values_safe  # noqa: E402


def context_entries(
    *,
    grouping: Any = None,
    prop: str | None = None,
    **id_match: Any,
) -> list[dict[str, Any]]:
    """The callback's inputs and states, flattened: each a dict with id,
    property, and value (dash.ctx.args_grouping, or `grouping`), keeping
    those whose dict id has every key and value in id_match (and, given,
    whose property is `prop`). Wildcard lists (ALL) come out one entry per component:

        context_entries(type="topic_nugget", piece="check")
    """
    import dash as dash_module

    groups = dash_module.ctx.args_grouping if grouping is None else grouping
    found: list[dict[str, Any]] = []

    def visit(value: Any) -> None:
        if isinstance(value, Mapping) and "id" in value and "value" in value:
            found.append(dict(value))
        elif isinstance(value, Mapping):
            for inner in value.values():
                visit(inner)
        elif isinstance(value, (list, tuple)):
            for inner in value:
                visit(inner)

    visit(groups)
    return [
        entry
        for entry in found
        if isinstance(entry["id"], Mapping)
        and all(entry["id"].get(key) == wanted for key, wanted in id_match.items())
        and (prop is None or entry.get("property") == prop)
    ]


def next_id(id_type: str, **id_args: Any) -> dict[str, Any]:
    """The next pattern-matching id of `id_type`: {"type", "index"} (and
    "section", inside id_section), plus id_args, whose values must be strings,
    numbers, or booleans (as Dash requires). Callbacks match them with ALL or
    MATCH: Input(match_id("grid"), ...) (see match_id)."""
    clashing = sorted(RESERVED_ID_KEYS & set(id_args))
    if clashing:
        raise ValueError(f"next_id sets {', '.join(clashing)} itself")
    for key, value in id_args.items():
        if not isinstance(value, (str, int, float, bool)):
            raise TypeError(
                f"id value {key}={value!r} must be a string, number, or boolean",
            )
    section = _id_section.get()
    if section is None:
        with _process_lock:
            counter = _process_counters.setdefault(id_type, itertools.count())
            index = next(counter)
        return id_values_safe({"type": id_type, "index": index, **id_args})
    counter = section.counters.setdefault(id_type, itertools.count())
    index = next(counter)
    # Non-ASCII text encoded (from_id decodes it): Dash can't match it.
    return id_values_safe(
        {"type": id_type, "section": section.path, "index": index, **id_args},
    )


def match_id(
    id_type: str,
    *,
    index: Any = None,
    section: Any = None,
    **id_args: Any,
) -> dict[str, Any]:
    """A pattern matching next_id's ids of `id_type`, for a callback's
    Input, Output, or State: {"type", "index"} plus id_args, with index MATCH
    unless given (ALL, say, or one number).

        Input(match_id("btn_save_context", context=ALL), "n_clicks")
        # {"type": "btn_save_context", "index": MATCH, "context": ALL}

    MATCH, as callbacks acting on one element at a time (its clicks in, its
    children out) are the usual kind. A callback gathering every element
    into one plain output needs index=ALL: Dash requires MATCH on an Input
    to be on its Outputs too, and says so when the callback first runs.
    MATCH on index pairs an element's own properties safely; across two
    types (a button and its output), indexes agree only if the two are
    always made together, as next_id numbers each type on its own, so tie
    such pairs by a key of their own (context=MATCH) instead.

    Dash matches a pattern only to ids with exactly its keys, so name every
    key next_id was given, and give `section` (a path, or a wildcard) for ids
    made inside id_section: without it, "section" is left out, as next_id
    leaves it out of ids made outside any section. Text values are encoded
    as next_id encodes them, so non-ASCII ones still match."""
    if "type" in id_args:
        raise ValueError("match_id sets type itself: it's the first argument")
    pattern = {
        "type": id_type,
        # None, not MATCH, as the default: MATCH is Dash's object, so it's
        # looked up when the function is called, not when it's defined.
        "index": dash.MATCH if index is None else index,
    }
    if section is not None:  # only ids made inside id_section carry one
        pattern["section"] = section
    # Wildcards (Dash's objects) aren't text and pass through unchanged.
    return id_values_safe({**pattern, **id_args})


# ------------------------------------------------------- callback guards


def prevent_update() -> NoReturn:
    """Stop the current callback without updating anything (raises Dash's
    PreventUpdate, so callers needn't import it)."""
    raise dash.exceptions.PreventUpdate


def ensure_action_trigger(
    *,
    allow_zero: bool = False,
    allow_empty: bool = False,
) -> Any:
    """The id of what triggered this callback, if it was a real user action;
    otherwise stop the callback (prevent_update).

        trigger = ensure_action_trigger()

    Dash also runs callbacks without an action: for components a callback
    has just drawn (even with prevent_initial_call=True), or with a fresh
    control's untouched value. Treated as untouched: no trigger, a value of
    None, a zero (a button never clicked), or an empty list (nothing
    selected yet). Booleans always count as actions: a switch turned off
    reports False, which Python would otherwise mistake for zero.
    allow_zero / allow_empty accept those where they're real choices (a
    slider moved to 0, a selection deliberately cleared).
    """
    trigger = dash.ctx.triggered_id
    triggered = dash.ctx.triggered or []
    value = triggered[0].get("value") if triggered else None
    untouched = _untouched(value, allow_zero=allow_zero, allow_empty=allow_empty)
    if not trigger or untouched:
        prevent_update()
    return trigger


def _untouched(value: Any, *, allow_zero: bool, allow_empty: bool) -> bool:
    if value is None:
        return True
    if isinstance(value, bool):  # before the zero check: False == 0 in Python
        return False
    if isinstance(value, (int, float)) and value == 0:
        return not allow_zero
    if isinstance(value, (list, tuple)) and not value:
        return not allow_empty
    return False
