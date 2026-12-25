"""App shells: a bar across the top of the page, and sheets that open from it,
or from anywhere.

    sheets = Sheets(
        [
            Sheet("chat", tr("Chat"), chat_view(), kind="dock", side="left"),
            Sheet("lexicon", tr("Lexicon"), lexicon_editor(), kind="drawer"),
            Sheet("theme", tr("Theme"), theme_picker(), kind="modal"),
        ],
    )
    AppPage(
        AppBar(
            "SIFTI",
            left=[BarMenu(tr("File"), file_items)],
            right=[sheets.buttons(), UserMenu(tone="dark")],
        ),
        sheets.around(main_view),
    )

The bar (AppBar) holds a brand, then the app's own pieces: named menus
(BarMenu, nested with menu_group), page links (BarLinks), buttons, a
segmented control for the view, and the user menu. tone="dark" draws it in
sifti's dark theme on any page; tone="theme" follows the page's theme.

A sheet is a place something opens: a dock beside a view (making room for
itself), a drawer, a modal, or a floating window (Mantine Components 3.1 or
later). A group of sheets (Sheets) keeps what's open in one store. Its
buttons toggle them; any component can open one (sheets.opener), and so can
any callback (open_sheet). Drawers, modals, and windows float over the page,
wherever they're declared; docks sit beside whatever sheets.around() wraps.
A page can hold several groups, each named.

With remember=True, a group keeps which docks a person left open, and how
wide, in their profile (sifti.profile), and opens the page that way next
time: build the page in a layout function, so each person sees their own.
Drawers, modals, and windows always start closed.

Only a real click opens a sheet: a button re-rendered still showing an old
click count doesn't. Closed sheets stay mounted, so what's in them (and its
callbacks) survives closing.

The sheets' callback is on sifti's own list (sifti.callbacks): mount_dash
installs it; an app made with dash.Dash calls sifti.install(app).

Install with `pip install 'sifti[mantine]'`.
"""

from __future__ import annotations

import time
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from ._optional import require
from .brand import SIFT_PURPLE
from .theme import AppStyle, Theme, current_theme, mix, theme_named

dmc = require("dash_mantine_components", extra="mantine")

# --------------------------------------------------------------- class names

PAGE_CLASS = "sifti-page"  # AppPage: the bar on top, the content below
PAGE_CONTENT = "sifti-page-content"  # what fills the page under the bar
BAR_CLASS = "sifti-bar"  # AppBar
BAR_BRAND = "sifti-bar-brand"  # the brand at the bar's left: logo and name
BAR_START = "sifti-bar-start"  # the app's pieces after the brand
BAR_END = "sifti-bar-end"  # the app's pieces at the far right
BAR_MENU = "sifti-bar-menu"  # a bar menu's dropdown (in a portal)
BAR_MENU_ITEM = "sifti-bar-menu-item"
BAR_MENU_LABEL = "sifti-bar-menu-label"
BAR_MENU_TRIGGER = "sifti-bar-menu-trigger"  # a menu's name on the bar
BAR_SUBMENU_SCROLLS = "sifti-bar-submenu-scrolls"  # a long submenu scrolls
BAR_LINKS = "sifti-bar-links"
BAR_LINK = "sifti-bar-link"
SIDE_NAV = "sifti-side-nav"  # SideNav: sections of links down the side
SIDE_NAV_SECTION = "sifti-side-nav-section"  # a section's heading
SIDE_NAV_LINK = "sifti-side-nav-link"
SHEETS_CLASS = "sifti-sheets"  # sheets.around(): docks, the view, overlays
SHEETS_MAIN = "sifti-sheets-main"  # the view the docks sit beside
DOCK_CLASS = "sifti-dock"
PANE_CLASS = "sifti-sheet-pane"  # one sheet in a dock
WINDOW_CLASS = "sifti-window"
WINDOW_HEADER = "sifti-window-header"
WINDOW_TITLE = "sifti-window-title"
WINDOW_BODY = "sifti-window-body"

# ------------------------------------------------- pattern-matching id types

SHEETS_STORE = "sifti-sheets"  # a group's store: what's open
SHEETS_REQUEST = "sifti-sheets-request"  # open_sheet's requests to a group
SHEET_BUTTON = "sifti-sheet-button"  # toggles its sheet
SHEET_OPENER = "sifti-sheet-opener"  # any component, opening its sheet
SHEET_CLOSE = "sifti-sheet-close"  # a window's close button
SHEET_DOCK = "sifti-sheet-dock"  # a dock, by side
SHEET_PANE = "sifti-sheet-pane"  # a docked sheet
SHEET_OVERLAY = "sifti-sheet-overlay"  # a drawer or modal
SHEET_WINDOW = "sifti-sheet-window"  # a floating window

SheetKind = Literal["dock", "drawer", "modal", "window"]
KINDS: tuple[str, ...] = ("dock", "drawer", "modal", "window")
OVERLAYS = ("drawer", "modal")  # at most one of these open at a time
DOCK_SIDES = ("left", "right")
DRAWER_SIDES = ("left", "right", "top", "bottom")

# A sheet button's look when closed: on a dark bar, filled dark; on a page,
# Mantine's default button. Open, either is filled in the group's open
# color.
LOOKS: dict[str, tuple[str, str]] = {
    "bar": ("filled", "dark"),
    "page": ("default", "gray"),
}

# What a window's drag doesn't start from: its controls, and its body, so
# text there can be selected. The rest of the window (its header) drags it.
WINDOW_STATIC = f"button, input, textarea, select, a, [contenteditable], .{WINDOW_BODY}"


# ---------------------------------------------------------------- the bar


def bar_style(tone: str = "dark", theme: Theme | None = None) -> AppStyle:
    """The app style a bar of `tone` is drawn in: "dark", sifti's dark theme
    (or whatever is registered under that name); "theme", the page's
    (`theme`, else the current one); any other name, that registered
    theme's."""
    if tone == "theme":
        return current_theme(theme).app
    return theme_named(tone).app


def bar_variables(tone: str = "dark", theme: Theme | None = None) -> dict[str, str]:
    """The CSS variables sifti.css draws a bar (and its menus) with, from
    the bar's app style: put them on any element whose descendants are bar
    pieces."""
    style = bar_style(tone, theme)
    return {
        "--sifti-bar-bg": style.surface,
        "--sifti-bar-text": style.text,
        "--sifti-bar-heading": style.heading,
        "--sifti-bar-muted": style.muted_text,
        "--sifti-bar-border": style.border,
        # Controls on the bar (inputs, segmented controls) and hovered items:
        # the bar's surface, a little toward its text.
        "--sifti-bar-control": mix(style.surface, style.text, 0.12),
        "--sifti-bar-hover": mix(style.surface, style.text, 0.2),
        "--sifti-bar-font": style.font_family,
    }


def bar_menu_props(tone: str = "dark", theme: Theme | None = None) -> dict[str, Any]:
    """Keyword arguments for a dmc.Menu styled as the bar's: its dropdown,
    items, and labels in the bar's colors. Menus open in a portal, outside
    the bar, so they carry the bar's variables themselves."""
    return {
        "classNames": {
            "dropdown": BAR_MENU,
            "item": BAR_MENU_ITEM,
            "label": BAR_MENU_LABEL,
        },
        "styles": {"dropdown": bar_variables(tone, theme)},
    }


def AppPage(
    bar: Any,
    content: Any,
    *,
    id: str | dict[str, Any] | None = None,
    className: str | None = None,
    theme: Theme | None = None,
) -> Any:
    """A page: the bar on top, `content` filling the rest of the window (a
    column: give it sheets.around(...) for docks beside a view). The page's
    background, text, and font follow `theme` (default: the current one).

    Mantine's AppShell isn't needed; an app using it can put the bar in its
    header and the content in its main instead."""
    from dash import html

    from .dash import page_style

    options: dict[str, Any] = {}
    if id is not None:
        options["id"] = id
    return html.Div(
        [bar, html.Div(content, className=PAGE_CONTENT)],
        className=_classes(PAGE_CLASS, className),
        style=page_style(theme),
        **options,
    )


def AppBar(
    brand: Any = None,
    left: Sequence[Any] = (),
    right: Sequence[Any] = (),
    *,
    logo: str | None = None,
    logo_alt: str = "",
    logo_height: int | str | None = None,
    logo_margin_left: int | str | None = None,
    href: str | None = "/",
    tone: str = "dark",
    theme: Theme | None = None,
    id: str | dict[str, Any] | None = None,
    className: str | None = None,
) -> Any:
    """The bar across the top of a page: the brand at the left (`logo`, an
    image's address, and `brand`, text or a component), linking to `href`
    (None: no link); then `left`, the app's pieces; then `right`, at the far
    end (sheet buttons, the user menu).

    tone: "dark" (sifti's dark theme, whatever the page's), "theme" (the
    page's, or `theme`), or a registered theme's name. Mantine's segmented
    controls, text inputs, and selects on the bar take its colors; so do
    BarMenu, menu_group, BarLinks, and UserMenu(tone=...) given the same
    tone.

    Arguments: href: where the brand links (None: no link); logo_alt: the
    logo's text for screen readers, needed when the logo is the brand's
    only name (a wordmark, with no `brand` beside it); logo_height: the
    logo's height (pixels, or CSS), 26 pixels when None. The bar has 32
    pixels of room inside its padding, so a logo up to 32 leaves its
    height alone; logo_margin_left: the space between the bar's left edge
    and the logo (pixels, or CSS; 0 sets it flush), the bar's own padding
    (16 pixels) when None.
    """
    from dash import html

    options: dict[str, Any] = {}
    if id is not None:
        options["id"] = id
    pieces: list[Any] = []
    style = bar_variables(tone, theme)
    if logo:
        pieces.append(
            html.Img(
                src=logo,
                alt=logo_alt,
                className=f"{BAR_BRAND}-logo",
                # Unset, sifti.css's height holds (an app's CSS can change it).
                style={"height": logo_height} if logo_height is not None else None,
            ),
        )
        if logo_margin_left is not None:
            # The logo comes first, so the bar's left padding is its margin.
            style = {**style, "paddingLeft": logo_margin_left}
    if brand is not None:
        pieces.append(
            html.Span(brand, className=f"{BAR_BRAND}-name")
            if isinstance(brand, str)
            else brand
        )
    children: list[Any] = []
    if pieces:
        children.append(
            (
                html.A(pieces, href=href, className=BAR_BRAND)
                if href
                else html.Div(pieces, className=BAR_BRAND)
            ),
        )
    children.append(html.Div(list(left), className=BAR_START))
    children.append(html.Div(list(right), className=BAR_END))
    return html.Header(
        children,
        className=_classes(BAR_CLASS, className),
        style=style,
        **options,
    )


def BarMenu(
    label: Any,
    items: Sequence[Any],
    *,
    icon: str | None = None,
    id: str | dict[str, Any] | None = None,
    tone: str = "dark",
    theme: Theme | None = None,
    position: str = "bottom-start",
    **menu_props: Any,
) -> Any:
    """A named menu on the bar (File, View, ...): its name as a button, its
    `items` (dmc.MenuItem, dmc.MenuDivider, menu_group(...)) in a dropdown
    in the bar's colors. `id` names the button (its n_clicks counts
    openings). Other keyword arguments reach dmc.Menu.

    Arguments: label: the menu's name, on its button; items: dmc.MenuItems,
    dmc.MenuDividers, and menu_group(...)s; icon: an icon before the name (an Iconify
    name); tone: "dark" draws it in sifti's dark bar colors, "theme" follows the page;
    position: where the dropdown opens (Mantine's); menu_props: more props for Mantine's
    Menu.
    """
    from .mantine import Icon

    named = {"id": id} if id is not None else {}
    button = dmc.Button(
        label,
        size="xs",
        variant="subtle",
        className=BAR_MENU_TRIGGER,
        rightSection=Icon("tabler:chevron-down", width=14),
        leftSection=Icon(icon, width=16) if icon else None,
        n_clicks=0,
        **named,
    )
    return dmc.Menu(
        [
            dmc.MenuTarget(button),
            dmc.MenuDropdown(list(items)),
        ],
        position=position,
        withinPortal=True,
        **{**bar_menu_props(tone, theme), **menu_props},
    )


def menu_group(
    label: Any,
    items: Sequence[Any],
    *,
    icon: str | None = None,
    scrolls: bool = False,
    tone: str | None = "dark",
    theme: Theme | None = None,
) -> list[Any]:
    """A group of menu items, nested: a submenu opening to the side, or,
    where the installed Mantine Components has no submenus, a labeled group
    in the menu itself. Returns a list, to splice into a menu's items:

        BarMenu("File", [new_item, *menu_group("Examples", examples)])

    scrolls: a long group (saved files, say) scrolls rather than running off
    the screen. tone: the bar's (its submenu, too, opens in a portal), or
    None for a menu that isn't the bar's."""
    from .mantine import Icon

    if not hasattr(dmc, "SubMenu"):
        return [dmc.MenuLabel(label), *items]
    classes = [BAR_MENU] if tone else []
    if scrolls:
        classes.append(BAR_SUBMENU_SCROLLS)
    item = dmc.SubMenuItem(
        label,
        leftSection=Icon(icon, width=16) if icon else None,
        className=BAR_MENU_ITEM if tone else None,
    )
    dropdown = dmc.SubMenuDropdown(
        list(items),
        className=" ".join(classes) or None,
        style=bar_variables(tone, theme) if tone else None,
    )
    return [dmc.SubMenu([dmc.SubMenuTarget(item), dropdown])]


def page_links(
    registry: Mapping[str, Mapping[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """BarLinks' links for a Dash pages app: each registered page (Dash's
    page_registry, by default), in the order they say (register_page's
    order=), by the names they give, with their icon= when they give one.
    Home ("/") is marked only on itself; any other page also on the pages
    under it. A page that isn't registered (a feature that's off) has no
    link, so there's no list to keep in step:

        AppBar("My app", left=[BarLinks(page_links())])
    """
    if registry is None:
        import dash

        registry = dash.page_registry
    pages = sorted(
        registry.values(),
        key=lambda page: (page.get("order") is None, page.get("order") or 0),
    )
    return [
        {
            "label": page["name"],
            "href": page["relative_path"],
            "icon": page.get("icon"),
            "match": "exact" if page["relative_path"] == "/" else "partial",
        }
        for page in pages
    ]


def BarLinks(
    links: Iterable[tuple[Any, str] | Mapping[str, Any]],
    *,
    id: str | dict[str, Any] | None = None,
) -> Any:
    """Links to the app's pages, on the bar; the page showing is marked,
    following the browser's address with no callback (Mantine's NavLink).
    Each link: (label, href), or a mapping with label, href, and optionally
    icon (an Iconify name) and match ("exact", the default; "partial", also
    marked on the pages under it)."""
    from dash import html

    items = [_nav_link(link, BAR_LINK) for link in links]
    named = {"id": id} if id is not None else {}
    return html.Nav(items, className=BAR_LINKS, **named)


def SideNav(  # noqa: N802  (a component, named like one)
    sections: Iterable[tuple[Any, Iterable[tuple[Any, str] | Mapping[str, Any]]]],
    *,
    id: str | dict[str, Any] | None = None,  # noqa: A002  (Dash's name for it)
    width: int | str = 240,
    className: str | None = None,
) -> Any:
    """Links down the side of the page, in sections, each under its heading
    (None: no heading); the page showing is marked from the browser's
    address, as in BarLinks, with no callback. Links are as BarLinks takes
    them: (label, href), or a mapping with label, href, icon, and match.

        SideNav([
            ("Charts", [("DriftChart", "/drift"), ("BarChart", "/bar")]),
            ("Shell", [("AppBar", "/app-bar")]),
        ])

    It scrolls on its own, at `width`, beside the page's content: put both
    in a row (dmc.Group(..., align="stretch", wrap="nowrap"), or a flex
    html.Div).

    Arguments: sections: (heading, links) pairs, links as BarLinks takes them (None: no
    heading); width: its width (pixels, or any CSS width).
    """
    from dash import html

    items = []
    for heading, links in sections:
        if heading is not None:
            items.append(html.Div(heading, className=SIDE_NAV_SECTION))
        items.extend(_nav_link(link, SIDE_NAV_LINK) for link in links)
    named = {"id": id} if id is not None else {}
    return html.Nav(
        items,
        className=_classes(SIDE_NAV, className),
        style={"width": width, "flex": "0 0 auto"},
        **named,
    )


def _nav_link(link: tuple[Any, str] | Mapping[str, Any], class_name: str) -> Any:
    """One page's link, marked while its page is showing (Mantine's NavLink
    follows the browser's address): (label, href), or a mapping with label,
    href, icon (an Iconify name), and match ("exact", the default, or
    "partial": also marked on the pages under it)."""
    from .mantine import Icon

    details = (
        dict(link)
        if isinstance(link, Mapping)
        else dict(zip(("label", "href"), link, strict=True))
    )
    return dmc.NavLink(
        label=details["label"],
        href=details["href"],
        active=details.get("match", "exact"),
        className=class_name,
        leftSection=(Icon(details["icon"], width=16) if details.get("icon") else None),
    )


# ------------------------------------------------------------------ sheets


@dataclass(frozen=True)
class Sheet:
    """A place something opens.

    name: the sheet's key, unique in its group (ids and open_sheet use it).
    title: its button's label, and its heading as a drawer, modal, or window.
    content: what it holds (any components).
    kind: "dock" (beside the view sheets.around() wraps, making room),
    "drawer", "modal", or "window" (floating, movable, resizable: Mantine
    Components 3.1 or later).
    side: a dock's ("left" or "right") or a drawer's (also "top", "bottom").
    icon: an Iconify name for its button.
    size: a drawer's or modal's size (Mantine's: "md", "xl", "40%", 480), a
    window's width.
    options: more keyword arguments for its dmc.Drawer, dmc.Modal, or
    dmc.FloatingWindow."""

    name: str
    title: Any
    content: Any
    kind: SheetKind = "drawer"
    side: str = "right"
    icon: str | None = None
    size: Any = None
    options: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.name or not isinstance(self.name, str):
            raise ValueError(f"a sheet needs a name (a string); got {self.name!r}")
        if self.kind not in KINDS:
            raise ValueError(
                f"sheet {self.name!r}: kind must be one of {', '.join(KINDS)}; "
                f"got {self.kind!r}",
            )
        if "id" in self.options:
            raise ValueError(
                f"sheet {self.name!r}: its id is sifti's (the sheets' callback "
                "finds it by its id); leave id out of options",
            )
        sides = DOCK_SIDES if self.kind == "dock" else DRAWER_SIDES
        if self.kind in ("dock", "drawer") and self.side not in sides:
            raise ValueError(
                f"sheet {self.name!r}: a {self.kind}'s side is one of "
                f"{', '.join(sides)}; got {self.side!r}",
            )


def windows_available() -> bool:
    """Whether the installed Mantine Components has floating windows (3.1 and
    later), for kind="window"."""
    return hasattr(dmc, "FloatingWindow")


# What's open, kept in a group's store (JSON):
#     {"docks": {"left": name or None, "right": ...}, "overlay": name or None,
#      "windows": [names], "sheets": {name: {"kind", "side"}},
#      "color": the open color, "seen": click counts (rising_click)}
# The pure functions below turn one state into the next; the callback only
# reads Dash's context and calls them.


def initial_state(
    sheets: Sequence[Sheet],
    opened: Iterable[str] = (),
    *,
    open_color: str = SIFT_PURPLE,
) -> dict[str, Any]:
    """A group's state with `opened` open: at most one sheet per dock side,
    and one drawer or modal."""
    state: dict[str, Any] = {
        "docks": {side: None for side in DOCK_SIDES},
        "overlay": None,
        "windows": [],
        "sheets": {
            sheet.name: {"kind": sheet.kind, "side": sheet.side} for sheet in sheets
        },
        "color": open_color,
        "seen": {},
    }
    for name in opened:
        if name not in state["sheets"]:
            raise ValueError(
                f"can't open {name!r}: no such sheet (sheets: "
                f"{', '.join(state['sheets'])})",
            )
        kind, side = _kind_side(state, name)
        if kind == "dock":
            taken = state["docks"][side]
        elif kind in OVERLAYS:
            taken = state["overlay"]
        else:
            taken = None  # windows: as many as you like
        if taken:
            raise ValueError(
                f"can't open both {taken!r} and {name!r}: they share a place"
            )
        state = opened_state(state, name)
    return state


def opened_state(state: Mapping[str, Any], name: str) -> dict[str, Any]:
    """`state` with sheet `name` open: in its dock (replacing the sheet
    there), as the drawer or modal (replacing another), or as one more
    window. An unknown name changes nothing."""
    updated = _copy(state)
    if name not in updated["sheets"]:
        return updated
    kind, side = _kind_side(updated, name)
    if kind == "dock":
        updated["docks"][side] = name
    elif kind in OVERLAYS:
        updated["overlay"] = name
    elif name not in updated["windows"]:
        updated["windows"].append(name)
    return updated


def closed_state(state: Mapping[str, Any], name: str) -> dict[str, Any]:
    """`state` with sheet `name` closed (if it was open)."""
    updated = _copy(state)
    if name not in updated["sheets"]:
        return updated
    kind, side = _kind_side(updated, name)
    if kind == "dock" and updated["docks"][side] == name:
        updated["docks"][side] = None
    elif kind in OVERLAYS and updated["overlay"] == name:
        updated["overlay"] = None
    elif name in updated["windows"]:
        updated["windows"].remove(name)
    return updated


def toggled_state(state: Mapping[str, Any], name: str) -> dict[str, Any]:
    """A sheet button's click: an open sheet closes; a closed one opens (a
    dock's replacing the sheet in its dock)."""
    if is_open(state, name):
        return closed_state(state, name)
    return opened_state(state, name)


def is_open(state: Mapping[str, Any] | None, name: str) -> bool:
    """Whether sheet `name` is open in a group's `state` (its store's data,
    which an app's callback can read: State(sheets_store(group), "data"))."""
    if not state or name not in state.get("sheets", {}):
        return False
    kind, side = _kind_side(state, name)
    if kind == "dock":
        return state["docks"].get(side) == name
    if kind in OVERLAYS:
        return state.get("overlay") == name
    return name in state.get("windows", [])


def open_sheets(state: Mapping[str, Any] | None) -> list[str]:
    """The names of the open sheets in a group's `state`, in their order."""
    return [name for name in (state or {}).get("sheets", {}) if is_open(state, name)]


def next_state(
    state: Mapping[str, Any],
    triggered: Any,
    inputs_list: Sequence[Any],
) -> dict[str, Any]:
    """The group's state after the sheets' callback fired: `triggered` is
    dash.ctx.triggered_id, `inputs_list` dash.ctx.inputs_list (buttons'
    clicks, openers' clicks, windows' close clicks, overlays' opened, the
    request). A button toggles, an opener opens, a close button closes, a
    drawer or modal closed by its own close button (or its overlay) closes,
    and a request does what it asks. Clicks count only when they rise."""
    from .callbacks import rising_click

    buttons, openers, closers, overlays, request = (list(inputs_list) + [[]] * 5)[:5]
    clicks = [*_entries(buttons), *_entries(openers), *_entries(closers)]
    clicked, seen = rising_click(clicks, state.get("seen"))
    updated = _copy(state)
    updated["seen"] = seen
    kind = triggered.get("type") if isinstance(triggered, Mapping) else None
    if clicked is not None and clicked.get("type") == kind:
        name = clicked["sheet"]
        if kind == SHEET_BUTTON:
            return toggled_state(updated, name)
        if kind == SHEET_OPENER:
            return opened_state(updated, name)
        return closed_state(updated, name)
    if kind == SHEET_OVERLAY:
        name = triggered["sheet"]
        for entry in _entries(overlays):
            if entry.get("id", {}).get("sheet") == name and not entry.get("value"):
                return closed_state(updated, name)  # closed in the browser
        return updated
    if kind == SHEETS_REQUEST:
        asked = request.get("value") if isinstance(request, Mapping) else None
        return requested_state(updated, asked)
    return updated


def requested_state(state: Mapping[str, Any], request: Any) -> dict[str, Any]:
    """`state` after an open_sheet request: {"sheet": name, "action": "open",
    "close", or "toggle"}. Anything else changes nothing."""
    if not isinstance(request, Mapping) or "sheet" not in request:
        return _copy(state)
    actions = {"open": opened_state, "close": closed_state, "toggle": toggled_state}
    action = actions.get(request.get("action", "open"))
    return action(state, request["sheet"]) if action else _copy(state)


def sheet_outputs(state: Mapping[str, Any], outputs_list: Sequence[Any]) -> list[Any]:
    """The sheets' callback's outputs after `state`, in the order of
    dash.ctx.outputs_list: the store, then the docks' hidden, the panes'
    hidden, the drawers' and modals' opened, the windows' display, and the
    buttons' variants and colors."""
    _store, docks, panes, overlays, windows, variants, colors = (
        list(outputs_list) + [[]] * 7
    )[:7]
    color = state.get("color", SIFT_PURPLE)

    def sheet(entry: Mapping[str, Any]) -> str:
        return entry["id"]["sheet"]

    def look(entry: Mapping[str, Any]) -> tuple[str, str]:
        if is_open(state, sheet(entry)):
            return ("filled", color)
        return LOOKS.get(entry["id"].get("look", "page"), LOOKS["page"])

    return [
        dict(state),
        [not state["docks"].get(entry["id"]["side"]) for entry in _entries(docks)],
        [not is_open(state, sheet(entry)) for entry in _entries(panes)],
        [is_open(state, sheet(entry)) for entry in _entries(overlays)],
        [
            "flex" if is_open(state, sheet(entry)) else "none"
            for entry in _entries(windows)
        ],
        [look(entry)[0] for entry in _entries(variants)],
        [look(entry)[1] for entry in _entries(colors)],
    ]


# --------------------------------------------------- remembered docks
#
# A group made with remember=True keeps two preferences in the person's
# profile: which sheet each dock holds (saved by the sheets' callback as the
# person opens and closes them), and the docks' widths (saved by sifti.js
# when they let go of a dock's corner, through the preference route). Each
# is a preference of its own, registered when the group is made, so the
# profile panel lists them and a reset forgets them.

# A dock's remembered width, in px: within these, or ignored.
DOCK_WIDTHS = (160, 4000)


def open_docks_key(group: str) -> str:
    """The preference keeping which sheet each of `group`'s docks holds."""
    return f"sifti.sheets.{group}.docks"


def dock_widths_key(group: str) -> str:
    """The preference keeping `group`'s docks' widths, in px."""
    return f"sifti.sheets.{group}.widths"


def _docks_allowed(value: Any) -> bool:
    return isinstance(value, Mapping) and all(
        side in DOCK_SIDES and (name is None or isinstance(name, str))
        for side, name in value.items()
    )


def _widths_allowed(value: Any) -> bool:
    low, high = DOCK_WIDTHS
    return isinstance(value, Mapping) and all(
        side in DOCK_SIDES
        and isinstance(width, int | float)
        and not isinstance(width, bool)
        and low <= width <= high
        for side, width in value.items()
    )


def _show_docks(value: Mapping[str, Any]) -> str:
    return ", ".join(f"{side}: {name or '-'}" for side, name in value.items())


def _show_widths(value: Mapping[str, Any]) -> str:
    return ", ".join(f"{side}: {round(width)} px" for side, width in value.items())


def register_remembered(group: str) -> None:
    """Register `group`'s two preferences (Sheets(remember=True) does)."""
    from .profile import Preference, register_preferences

    register_preferences(
        {
            open_docks_key(group): Preference(
                None,
                check=_docks_allowed,
                label="Open docks",
                group="Display",
                show=_show_docks,
            ),
            dock_widths_key(group): Preference(
                None,
                check=_widths_allowed,
                label="Dock widths",
                group="Display",
                show=_show_widths,
                browser=True,  # sifti.js saves it, as the person lets go
            ),
        },
    )


def remembered_state(
    state: Mapping[str, Any],
    saved: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """`state` with the docks a person left open (`saved`: {side: name, or
    None for closed}). A name no longer a dock on that side is passed over:
    the group's own choice stands there."""
    updated = _copy(state)
    for side, name in (saved or {}).items():
        if side not in DOCK_SIDES:
            continue
        if name is None:
            updated["docks"][side] = None
        elif name in updated["sheets"] and _kind_side(updated, name) == ("dock", side):
            updated["docks"][side] = name
    return updated


def docks_to_remember(
    before: Mapping[str, Any],
    after: Mapping[str, Any],
) -> dict[str, Any] | None:
    """What to save after the sheets' callback: a remembering group's docks,
    when they changed; else None."""
    if not after.get("remember"):
        return None
    if dict(after.get("docks") or {}) == dict(before.get("docks") or {}):
        return None
    return dict(after["docks"])


def save_remembered_docks(
    before: Mapping[str, Any],
    after: Mapping[str, Any],
) -> bool:
    """Save a remembering group's docks in the person's profile, when they
    changed. True once saved; False otherwise (no change, no profile, or the
    group's preference not registered in this process)."""
    from .profile import set_preference

    docks = docks_to_remember(before, after)
    if docks is None:
        return False
    try:
        return set_preference(open_docks_key(after["remember"]), docks)
    except (KeyError, ValueError):  # not registered here, or not a group's
        return False


def sheets_store(group: str = "sheets") -> dict[str, str]:
    """The id of a group's store, for an app's callbacks to read what's
    open: Input(sheets_store("sheets"), "data"), with is_open."""
    return {"type": SHEETS_STORE, "group": group}


def sheets_request(group: str = "sheets") -> dict[str, str]:
    """The id of the store open_sheet writes a group's requests to."""
    return {"type": SHEETS_REQUEST, "group": group}


def open_sheet(name: str, group: str = "sheets", *, action: str = "open") -> None:
    """From inside any callback: opens sheet `name` of `group` (action
    "close" closes it; "toggle" toggles it), alongside the callback's own
    outputs (Dash's set_props). What else is open is kept: a dock's other
    sheet gives way, as for a click."""
    import dash

    if action not in ("open", "close", "toggle"):
        raise ValueError(f"action must be open, close, or toggle; got {action!r}")
    dash.set_props(
        sheets_request(group),
        # A request repeated (open, closed by hand, open again) must still
        # change the store's data, or Dash wouldn't fire: stamped.
        {"data": {"sheet": name, "action": action, "at": time.time_ns()}},
    )


def close_sheet(name: str, group: str = "sheets") -> None:
    """From inside any callback: closes sheet `name` of `group`."""
    open_sheet(name, group, action="close")


class Sheets:
    """A group of sheets, keeping what's open in one store.

    group: the group's name (ids carry it), for pages holding several.
    opened: the sheets open when the page opens.
    open_color: an open sheet's button (default SIFT purple).
    left_width, right_width: the docks' widths; the left dock can be
    widened by dragging its corner (resizable_left=False to stop it).
    remember: keep which docks each person leaves open, and how wide, in
    their profile (sifti.profile), and open their pages that way (build
    the page in a layout function, so each person sees their own).

    Draw the group's buttons (buttons(), or button(name) one at a time),
    openers (opener(name, component)), and, once, the group itself:
    around(view), which places the docks beside `view` and holds the
    drawers, modals, windows, and the store."""

    def __init__(
        self,
        sheets: Sequence[Sheet],
        *,
        group: str = "sheets",
        opened: Iterable[str] = (),
        open_color: str = SIFT_PURPLE,
        left_width: int | str = 480,
        right_width: int | str = 480,
        resizable_left: bool = True,
        remember: bool = False,
    ) -> None:
        names = [sheet.name for sheet in sheets]
        duplicated = sorted({name for name in names if names.count(name) > 1})
        if duplicated:
            raise ValueError(f"sheet names must be unique; repeated: {duplicated}")
        windows = [sheet.name for sheet in sheets if sheet.kind == "window"]
        if windows and not windows_available():
            raise ImportError(
                f"sheets {windows} are windows, which need "
                "dash-mantine-components 3.1 or later (installed: "
                f"{getattr(dmc, '__version__', 'unknown')})",
            )
        self.sheets = list(sheets)
        self.group = group
        self.state = initial_state(self.sheets, opened, open_color=open_color)
        self.widths = {"left": left_width, "right": right_width}
        self.resizable_left = resizable_left
        self.remember = remember
        if remember:
            register_remembered(group)
            # In the store, so the sheets' callback knows to save the docks.
            self.state["remember"] = group

    def shown_state(self) -> dict[str, Any]:
        """What's open for this request: the group's own choice, and, when it
        remembers, the docks this person left open. Never changes the group
        itself, which may be shared by every request."""
        if not self.remember:
            return self.state
        from .profile import preference

        return remembered_state(self.state, preference(open_docks_key(self.group)))

    def shown_widths(self) -> dict[str, Any]:
        """The docks' widths for this request: the group's, and when it
        remembers, the widths this person left them at."""
        if not self.remember:
            return dict(self.widths)
        from .profile import preference

        return {**self.widths, **(preference(dock_widths_key(self.group)) or {})}

    def __getitem__(self, name: str) -> Sheet:
        for sheet in self.sheets:
            if sheet.name == name:
                return sheet
        raise KeyError(f"no sheet {name!r} in group {self.group!r}")

    @property
    def store(self) -> dict[str, str]:
        """The group's store's id (see sheets_store)."""
        return sheets_store(self.group)

    def button(
        self,
        name: str,
        *,
        label: Any = None,
        icon: str | None = None,
        look: Literal["bar", "page"] = "page",
        **button_props: Any,
    ) -> Any:
        """A button toggling sheet `name`, filled in the open color while it's
        open. label: default the sheet's title; icon: default the sheet's.
        look: "bar" for a dark bar (filled dark when closed), "page"
        elsewhere. Other keyword arguments reach dmc.Button."""
        from .mantine import Icon

        sheet = self[name]
        variant, color = (
            ("filled", self.state["color"])
            if is_open(self.shown_state(), name)
            else LOOKS[look]
        )
        icon = icon or sheet.icon
        return dmc.Button(
            sheet.title if label is None else label,
            id={"type": SHEET_BUTTON, "group": self.group, "sheet": name, "look": look},
            n_clicks=0,
            variant=variant,
            color=color,
            size=button_props.pop("size", "xs"),
            leftSection=Icon(icon, width=16) if icon else None,
            **button_props,
        )

    def buttons(
        self,
        names: Sequence[str] | None = None,
        *,
        look: Literal["bar", "page"] = "bar",
        **button_props: Any,
    ) -> Any:
        """The group's buttons (or those of `names`, in that order), side by
        side in a button group: for the bar by default."""
        chosen = names if names is not None else [sheet.name for sheet in self.sheets]
        return dmc.ButtonGroup(
            [self.button(name, look=look, **button_props) for name in chosen],
        )

    def opener(self, name: str, component: Any) -> Any:
        """`component`, opening sheet `name` when clicked (a link to what
        the sheet shows, say). It opens; clicking again leaves it open."""
        from dash import html

        self[name]  # an unknown name fails here, not on the page
        return html.Div(
            component,
            id={"type": SHEET_OPENER, "group": self.group, "sheet": name},
            n_clicks=0,
            className="sifti-sheet-opener",
        )

    def around(self, view: Any = None) -> Any:
        """The group on the page: its docks beside `view` (any component,
        filling what the docks leave), and its drawers, modals, windows, and
        store. Place it once per page."""
        from dash import dcc, html

        shown = self.shown_state()
        children: list[Any] = [
            dcc.Store(id=self.store, data=shown),
            dcc.Store(id=sheets_request(self.group), data=None),
        ]
        widths = self.shown_widths()
        left = self._dock("left", shown, widths)
        if left is not None:
            children.append(left)
        children.append(html.Div(view, className=SHEETS_MAIN))
        right = self._dock("right", shown, widths)
        if right is not None:
            children.append(right)
        for sheet in self.sheets:
            if sheet.kind in OVERLAYS:
                children.append(self._overlay(sheet))
            elif sheet.kind == "window":
                children.append(self._window(sheet))
        return html.Div(children, className=SHEETS_CLASS)

    def _dock(
        self,
        side: str,
        shown: Mapping[str, Any],
        widths: Mapping[str, Any],
    ) -> Any:
        from dash import html

        docked = [
            sheet
            for sheet in self.sheets
            if sheet.kind == "dock" and sheet.side == side
        ]
        if not docked:
            return None
        classes = [DOCK_CLASS, f"{DOCK_CLASS}-{side}"]
        if side == "left" and self.resizable_left:
            classes.append(f"{DOCK_CLASS}-resizable")
        return html.Aside(
            [
                html.Div(
                    sheet.content,
                    id={"type": SHEET_PANE, "group": self.group, "sheet": sheet.name},
                    className=PANE_CLASS,
                    hidden=not is_open(shown, sheet.name),
                )
                for sheet in docked
            ],
            id={"type": SHEET_DOCK, "group": self.group, "side": side},
            className=" ".join(classes),
            hidden=not shown["docks"][side],
            style={"width": widths[side]},
            # For sifti.js: where to save its width once the person lets go.
            **(
                {
                    "data-sifti-widths": dock_widths_key(self.group),
                    "data-sifti-side": side,
                }
                if self.remember
                else {}
            ),
        )

    def _overlay(self, sheet: Sheet) -> Any:
        # Each property named (not gathered in a dict), so sifti's properties
        # test checks it against the installed Mantine Components; the
        # sheet's own options win over sifti's choices.
        extras = dict(sheet.options)
        identity = {"type": SHEET_OVERLAY, "group": self.group, "sheet": sheet.name}
        title = extras.pop("title", sheet.title)
        opened = extras.pop("opened", is_open(self.shown_state(), sheet.name))
        # Mantine's own default ("md") when none is given: Python's None
        # would reach React as null, which Mantine doesn't take as "unset".
        size = extras.pop("size", "md" if sheet.size is None else sheet.size)
        # Closed, it stays mounted (hidden): what's in it, and its callbacks,
        # survive. (Mantine Components 3.0 hid it with React's Activity,
        # which also stops its effects: sifti skips 3.0.)
        keep_mounted = extras.pop("keepMounted", True)
        if sheet.kind == "drawer":
            return dmc.Drawer(
                sheet.content,
                id=identity,
                title=title,
                opened=opened,
                keepMounted=keep_mounted,
                size=size,
                position=extras.pop("position", sheet.side),
                **extras,
            )
        return dmc.Modal(
            sheet.content,
            id=identity,
            title=title,
            opened=opened,
            keepMounted=keep_mounted,
            size=size,
            **extras,
        )

    def _window(self, sheet: Sheet) -> Any:
        from dash import html

        from .i18n import tr
        from .mantine import Icon

        offset = 24 * [
            other.name for other in self.sheets if other.kind == "window"
        ].index(sheet.name)
        close = dmc.ActionIcon(
            [
                Icon("tabler:x", width=16),
                html.Span(tr("Close"), className="sifti-visually-hidden"),
            ],
            id={"type": SHEET_CLOSE, "group": self.group, "sheet": sheet.name},
            n_clicks=0,
            variant="subtle",
            color="gray",
            size="sm",
        )
        extras = dict(sheet.options)  # the sheet's own options win
        return dmc.FloatingWindow(
            [
                html.Div(
                    [html.Span(sheet.title, className=WINDOW_TITLE), close],
                    className=WINDOW_HEADER,
                ),
                html.Div(sheet.content, className=WINDOW_BODY),
                dmc.FloatingWindowResizeHandle(),
            ],
            id={"type": SHEET_WINDOW, "group": self.group, "sheet": sheet.name},
            className=extras.pop("className", WINDOW_CLASS),
            # Shown and hidden by its display, never removed: like a closed
            # drawer, what's in it survives. Shown as flex: a column, its
            # header above its scrolling body (sifti.css).
            display="flex" if is_open(self.shown_state(), sheet.name) else "none",
            initialPosition=extras.pop(
                "initialPosition",
                {"top": 72 + offset, "left": 96 + offset},
            ),
            w=extras.pop("w", sheet.size or 420),
            withBorder=extras.pop("withBorder", True),
            shadow=extras.pop("shadow", "md"),
            p=extras.pop("p", 0),
            excludeDragHandleSelector=extras.pop(
                "excludeDragHandleSelector",
                WINDOW_STATIC,
            ),
            **extras,
        )


# ------------------------------------------------------------ the callback


def _register_sheets() -> None:
    """One callback, on sifti's list, for every group of sheets on a page:
    clicks, closings, and requests in; what's open, and how it shows, out.
    The drawers' and modals' opened is both an input (closed in the browser)
    and an output: Dash allows that loop within one callback, not across
    two."""
    import dash
    from dash import ALL, MATCH, Input, Output, State

    from .callbacks import sifti_callback

    def sheet_pattern(kind: str, **extra: Any) -> dict[str, Any]:
        return {"type": kind, "group": MATCH, "sheet": ALL, **extra}

    button = sheet_pattern(SHEET_BUTTON, look=ALL)

    @sifti_callback(
        Output({"type": SHEETS_STORE, "group": MATCH}, "data"),
        Output({"type": SHEET_DOCK, "group": MATCH, "side": ALL}, "hidden"),
        Output(sheet_pattern(SHEET_PANE), "hidden"),
        Output(sheet_pattern(SHEET_OVERLAY), "opened"),
        Output(sheet_pattern(SHEET_WINDOW), "display"),
        Output(button, "variant"),
        Output(button, "color"),
        Input(button, "n_clicks"),
        Input(sheet_pattern(SHEET_OPENER), "n_clicks"),
        Input(sheet_pattern(SHEET_CLOSE), "n_clicks"),
        Input(sheet_pattern(SHEET_OVERLAY), "opened"),
        Input({"type": SHEETS_REQUEST, "group": MATCH}, "data"),
        State({"type": SHEETS_STORE, "group": MATCH}, "data"),
        prevent_initial_call=True,
    )
    def _sheets_changed(buttons, openers, closers, overlays, request, state):
        updated = next_state(state or {}, dash.ctx.triggered_id, dash.ctx.inputs_list)
        save_remembered_docks(state or {}, updated)
        return sheet_outputs(updated, dash.ctx.outputs_list)


try:
    _register_sheets()
except ImportError:  # no Dash: nothing to manage
    pass


# --------------------------------------------------------------- helpers


def _classes(*names: str | None) -> str:
    return " ".join(name for name in names if name)


def _copy(state: Mapping[str, Any]) -> dict[str, Any]:
    """A state's copy, deep enough to change: its docks and windows too."""
    copied = dict(state)
    copied["docks"] = dict(state.get("docks") or {side: None for side in DOCK_SIDES})
    copied["windows"] = list(state.get("windows") or [])
    copied.setdefault("overlay", None)
    copied.setdefault("sheets", {})
    return copied


def _kind_side(state: Mapping[str, Any], name: str) -> tuple[str, str]:
    details = state["sheets"][name]
    return details["kind"], details.get("side", "right")


def _entries(group: Any) -> list[dict[str, Any]]:
    """One pattern's entries from ctx.inputs_list or outputs_list: a list of
    dicts (ALL), or one dict (a single id)."""
    if isinstance(group, Mapping):
        return [dict(group)]
    return [dict(entry) for entry in group or [] if isinstance(entry, Mapping)]


__all__ = [
    "BAR_CLASS",
    "BAR_LINK",
    "BAR_MENU",
    "BAR_MENU_ITEM",
    "BAR_MENU_LABEL",
    "LOOKS",
    "SHEETS_REQUEST",
    "SHEETS_STORE",
    "SHEET_BUTTON",
    "SHEET_CLOSE",
    "SHEET_DOCK",
    "SHEET_OPENER",
    "SHEET_OVERLAY",
    "SHEET_PANE",
    "SHEET_WINDOW",
    "AppBar",
    "AppPage",
    "BarLinks",
    "BarMenu",
    "Sheet",
    "Sheets",
    "bar_menu_props",
    "bar_style",
    "bar_variables",
    "close_sheet",
    "closed_state",
    "dock_widths_key",
    "docks_to_remember",
    "initial_state",
    "is_open",
    "menu_group",
    "next_state",
    "open_docks_key",
    "open_sheet",
    "open_sheets",
    "opened_state",
    "register_remembered",
    "remembered_state",
    "requested_state",
    "save_remembered_docks",
    "sheet_outputs",
    "sheets_request",
    "sheets_store",
    "toggled_state",
    "windows_available",
]
