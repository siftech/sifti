"""App shells: the bar, its menus and links, and sheets (docks, drawers,
modals, windows) with the rules for what's open."""

import types

import pytest

pytest.importorskip("dash")
pytest.importorskip("dash_mantine_components")
pytest.importorskip("dash_iconify")

from sifti import shell  # noqa: E402
from sifti.mantine import UserMenu  # noqa: E402
from sifti.shell import (  # noqa: E402
    SHEET_BUTTON,
    SHEET_CLOSE,
    SHEET_OPENER,
    SHEET_OVERLAY,
    SHEETS_REQUEST,
    AppBar,
    AppPage,
    BarLinks,
    BarMenu,
    Sheet,
    Sheets,
    bar_variables,
    closed_state,
    initial_state,
    is_open,
    menu_group,
    next_state,
    open_sheets,
    opened_state,
    requested_state,
    sheet_outputs,
    toggled_state,
)
from sifti.theme import DARK, LIGHT, Theme  # noqa: E402


def pieces(component, kind):
    """Every component of a stand-in type within a tree."""
    found = [component] if type(component).__name__ == kind else []
    children = getattr(component, "children", None)
    if children is None or isinstance(children, str):
        return found
    if not isinstance(children, (list, tuple)):
        children = [children]
    return found + [piece for child in children for piece in pieces(child, kind)]


# An app's sheets: two docked at the left, a drawer, and a modal; and two
# windows, which only Mantine Components 3.1 and later can draw.
PLACED = [
    Sheet("chat", "Chat", "the chat", kind="dock", side="left"),
    Sheet("tools", "Tools", "the tools", kind="dock", side="left"),
    Sheet("lexicon", "Lexicon", "the lexicon", kind="drawer", side="right"),
    Sheet("theme", "Theme", "the themes", kind="modal"),
]
WINDOWS = [
    Sheet("notes", "Notes", "the notes", kind="window"),
    Sheet("legend", "Legend", "the legend", kind="window"),
]


def app_state(opened=()):
    """The group's state, windows included: the rules are plain functions,
    the same whatever Mantine Components is installed."""
    return initial_state(PLACED + WINDOWS, opened)


def app_sheets(*, windows=False, **options):
    """The sheets as components: with windows only where Mantine Components
    can draw them (needs_windows first)."""
    return Sheets(PLACED + (WINDOWS if windows else []), **options)


def needs_windows():
    if not shell.windows_available():
        pytest.skip("floating windows need dash-mantine-components 3.1 or later")


# ------------------------------------------------------------------ the bar


def test_the_bar_holds_the_brand_then_the_apps_pieces_with_the_rest_at_the_end():
    bar = AppBar("SIFTI", left=["file menu"], right=["buttons", "user menu"])
    brand, start, end = bar.children
    assert brand.className == "sifti-bar-brand"
    assert brand.href == "/"  # the brand goes home
    assert brand.children[0].children == "SIFTI"
    assert start.className == "sifti-bar-start" and start.children == ["file menu"]
    assert end.className == "sifti-bar-end"
    assert end.children == ["buttons", "user menu"]


def test_a_logo_comes_before_the_name_and_no_link_when_asked():
    bar = AppBar("ATLAS", logo="/assets/logo.svg", href=None)
    brand = bar.children[0]
    assert type(brand).__name__ == "Div"  # no link
    logo, name = brand.children
    assert logo.src == "/assets/logo.svg" and logo.alt == ""  # decorative
    assert name.children == "ATLAS"


def test_the_logos_height_and_margin_are_sifti_css_unless_given():
    plain = AppBar("ATLAS", logo="/assets/logo.svg")
    assert plain.children[0].children[0].style is None  # sifti.css's 26px
    assert "paddingLeft" not in plain.style  # the bar's own 16px
    bar = AppBar(logo="/assets/logo.svg", logo_height=32, logo_margin_left=0)
    assert bar.children[0].children[0].style == {"height": 32}
    assert bar.style["paddingLeft"] == 0  # flush with the bar's left edge
    assert bar.style["--sifti-bar-bg"]  # the tone's colors kept
    # Without a logo, there's no logo margin to set.
    assert "paddingLeft" not in AppBar("ATLAS", logo_margin_left=0).style


def test_a_dark_bar_takes_siftis_dark_theme_on_any_page():
    bar = AppBar("SIFTI", theme=Theme(app=LIGHT))
    assert bar.style["--sifti-bar-bg"] == DARK.surface
    assert bar.style["--sifti-bar-text"] == DARK.text
    assert bar.style["--sifti-bar-heading"] == DARK.heading


def test_a_theme_bar_follows_the_pages_theme():
    variables = bar_variables("theme", Theme(app=LIGHT))
    assert variables["--sifti-bar-bg"] == LIGHT.surface
    assert variables["--sifti-bar-text"] == LIGHT.text
    # Controls and hovered items: the surface, toward the text.
    assert variables["--sifti-bar-control"] not in (LIGHT.surface, LIGHT.text)


def test_an_unknown_tone_names_the_themes_there_are():
    with pytest.raises(KeyError, match="registered: light, dark"):
        bar_variables("dusk")


def test_the_page_puts_the_bar_above_its_content_in_the_pages_colors():
    page = AppPage("the bar", "the view", theme=Theme(app=LIGHT))
    assert page.className == "sifti-page"
    bar, content = page.children
    assert bar == "the bar"
    assert content.className == "sifti-page-content" and content.children == "the view"
    assert page.style["background"] == LIGHT.background


# ---------------------------------------------------------- menus and links


def test_a_bar_menu_opens_from_its_name_in_the_bars_colors():
    menu = BarMenu("File", ["new", "open"], id="file", icon="tabler:file")
    (button,) = pieces(menu, "Button")
    assert button.children == "File"
    assert button.id == "file" and button.n_clicks == 0
    assert button.className == "sifti-bar-menu-trigger"
    (dropdown,) = pieces(menu, "MenuDropdown")
    assert dropdown.children == ["new", "open"]
    assert menu.classNames["dropdown"] == "sifti-bar-menu"
    assert menu.classNames["item"] == "sifti-bar-menu-item"
    # In a portal, outside the bar: it carries the bar's colors itself.
    assert menu.withinPortal is True
    assert menu.styles["dropdown"]["--sifti-bar-bg"] == DARK.surface


def test_a_menu_group_is_a_submenu_in_the_bars_colors():
    if not hasattr(shell.dmc, "SubMenu"):
        pytest.skip("this Mantine Components has no submenus (the next test's case)")
    (submenu,) = menu_group("Examples", ["a", "b"], icon="tabler:bulb", scrolls=True)
    assert type(submenu).__name__ == "SubMenu"
    (item,) = pieces(submenu, "SubMenuItem")
    assert item.children == "Examples" and item.className == "sifti-bar-menu-item"
    (dropdown,) = pieces(submenu, "SubMenuDropdown")
    assert dropdown.children == ["a", "b"]
    assert dropdown.className == "sifti-bar-menu sifti-bar-submenu-scrolls"
    assert dropdown.style["--sifti-bar-text"] == DARK.text


def test_without_submenus_a_group_is_labeled_in_the_menu(monkeypatch):
    import dash_mantine_components as dmc

    # A Mantine Components without SubMenu: only what menu_group falls back on.
    older = types.SimpleNamespace(MenuLabel=dmc.MenuLabel)
    monkeypatch.setattr(shell, "dmc", older)
    label, *items = menu_group("Examples", ["a", "b"])
    assert type(label).__name__ == "MenuLabel" and label.children == "Examples"
    assert items == ["a", "b"]


def test_page_links_mark_the_current_page_from_the_address():
    links = BarLinks(
        [("Corpus", "/"), {"label": "Claims", "href": "/claims", "match": "partial"}],
    )
    assert links.className == "sifti-bar-links"
    corpus, claims = pieces(links, "NavLink")
    assert (corpus.label, corpus.href, corpus.active) == ("Corpus", "/", "exact")
    assert (claims.href, claims.active) == ("/claims", "partial")
    assert corpus.className == "sifti-bar-link"


def test_the_user_menu_on_the_bar_takes_its_colors():
    menu = UserMenu(["Expand all"], user=None, logout_url=None, tone="dark")
    assert menu.classNames["dropdown"] == "sifti-bar-menu"
    assert menu.styles["dropdown"]["--sifti-bar-bg"] == DARK.surface
    assert menu.withinPortal is True
    (icon,) = pieces(menu, "ActionIcon")
    assert icon.color == DARK.text  # the plain menu icon, readable on the bar
    # The app's own choices still win.
    menu = UserMenu(["Expand all"], user=None, tone="dark", classNames={"item": "x"})
    assert menu.classNames == {"item": "x"}


# ---------------------------------------------------------------- sheets


def test_a_sheet_needs_a_known_kind_and_a_side_that_suits_it():
    with pytest.raises(ValueError, match="kind must be one of"):
        Sheet("lexicon", "Lexicon", "x", kind="popup")
    with pytest.raises(ValueError, match="a dock's side is one of left, right"):
        Sheet("chat", "Chat", "x", kind="dock", side="top")
    Sheet("log", "Log", "x", kind="drawer", side="bottom")  # drawers may


def test_names_are_unique_and_what_opens_first_must_fit():
    with pytest.raises(ValueError, match="repeated: \\['chat'\\]"):
        Sheets([Sheet("chat", "A", "x"), Sheet("chat", "B", "y")])
    with pytest.raises(ValueError, match="share a place"):
        app_sheets(opened=["chat", "tools"])  # one left dock
    with pytest.raises(ValueError, match="no such sheet"):
        app_sheets(opened=["probe"])
    sheets = app_sheets(opened=["chat", "lexicon"])
    assert open_sheets(sheets.state) == ["chat", "lexicon"]
    # Windows, as many as you like.
    state = app_state(["chat", "lexicon", "notes", "legend"])
    assert open_sheets(state) == ["chat", "lexicon", "notes", "legend"]


def test_windows_need_mantine_components_with_floating_windows(monkeypatch):
    monkeypatch.setattr(shell, "windows_available", lambda: False)
    with pytest.raises(ImportError, match="3.1 or later"):
        app_sheets(windows=True)
    Sheets([Sheet("lexicon", "Lexicon", "x")])  # the other kinds, anywhere


def test_a_click_shows_a_dock_sheet_replacing_its_neighbor_or_closes_it():
    state = app_state(["chat"])
    state = toggled_state(state, "tools")  # the other left sheet: replaces
    assert state["docks"] == {"left": "tools", "right": None}
    state = toggled_state(state, "tools")  # showing: closes the dock
    assert state["docks"]["left"] is None


def test_one_drawer_or_modal_at_a_time_and_windows_side_by_side():
    state = app_state()
    state = opened_state(state, "lexicon")
    state = opened_state(state, "theme")  # the modal replaces the drawer
    assert state["overlay"] == "theme"
    state = opened_state(opened_state(state, "notes"), "legend")
    assert state["windows"] == ["notes", "legend"]
    state = closed_state(state, "notes")
    assert open_sheets(state) == ["theme", "legend"]


def test_states_are_copied_never_changed_in_place():
    original = app_state()
    toggled_state(original, "chat")
    opened_state(original, "notes")
    assert open_sheets(original) == []


def test_unknown_sheets_change_nothing():
    state = app_state()
    assert open_sheets(opened_state(state, "probe")) == []
    assert not is_open(state, "probe")
    assert not is_open(None, "chat")


def button_entry(name, clicks, look="bar"):
    return {
        "id": {"type": SHEET_BUTTON, "group": "sheets", "sheet": name, "look": look},
        "property": "n_clicks",
        "value": clicks,
    }


def inputs(buttons=(), openers=(), closers=(), overlays=(), request=None):
    """dash.ctx.inputs_list for the sheets' callback."""
    return [
        list(buttons),
        list(openers),
        list(closers),
        list(overlays),
        {
            "id": {"type": SHEETS_REQUEST, "group": "sheets"},
            "property": "data",
            "value": request,
        },
    ]


def test_a_buttons_click_toggles_its_sheet():
    state = app_state()
    clicked = button_entry("chat", 1)
    state = next_state(state, clicked["id"], inputs([clicked]))
    assert is_open(state, "chat")
    clicked = button_entry("chat", 2)
    state = next_state(state, clicked["id"], inputs([clicked]))
    assert not is_open(state, "chat")


def test_a_button_redrawn_with_its_old_count_opens_nothing():
    state = app_state()
    clicked = button_entry("lexicon", 1)
    state = next_state(state, clicked["id"], inputs([clicked]))
    state = closed_state(state, "lexicon")  # closed by its own close button
    # Its button re-rendered, still showing 1: Dash fires; nothing opens.
    state = next_state(state, clicked["id"], inputs([clicked]))
    assert not is_open(state, "lexicon")


def test_an_opener_opens_and_a_windows_close_button_closes():
    state = app_state()
    opener = {
        "id": {"type": SHEET_OPENER, "group": "sheets", "sheet": "notes"},
        "value": 1,
    }
    state = next_state(state, opener["id"], inputs(openers=[opener]))
    assert is_open(state, "notes")
    opener = {**opener, "value": 2}  # clicked again: stays open
    state = next_state(state, opener["id"], inputs(openers=[opener]))
    assert is_open(state, "notes")
    close = {
        "id": {"type": SHEET_CLOSE, "group": "sheets", "sheet": "notes"},
        "value": 1,
    }
    state = next_state(state, close["id"], inputs(openers=[opener], closers=[close]))
    assert not is_open(state, "notes")


def test_a_drawer_closed_in_the_browser_is_closed_in_the_store():
    state = opened_state(app_state(), "lexicon")
    overlay = {"type": SHEET_OVERLAY, "group": "sheets", "sheet": "lexicon"}
    still_open = inputs(overlays=[{"id": overlay, "value": True}])
    assert is_open(next_state(state, overlay, still_open), "lexicon")
    closed = inputs(overlays=[{"id": overlay, "value": False}])
    assert not is_open(next_state(state, overlay, closed), "lexicon")


def test_requests_open_close_and_toggle_but_only_when_theyre_new():
    state = app_state()
    request = {"type": SHEETS_REQUEST, "group": "sheets"}
    asked = {"sheet": "theme", "action": "open", "at": 1}
    state = next_state(state, request, inputs(request=asked))
    assert is_open(state, "theme")
    state = closed_state(state, "theme")
    # Fired by a button that didn't rise: the old request isn't replayed.
    redrawn = button_entry("chat", 0)
    state = next_state(state, redrawn["id"], inputs([redrawn], request=asked))
    assert not is_open(state, "theme")
    assert not is_open(requested_state(state, {"nonsense": True}), "theme")
    assert is_open(
        requested_state(state, {"sheet": "chat", "action": "toggle"}), "chat"
    )


def test_open_sheet_asks_the_group_from_any_callback(monkeypatch):
    import dash

    asked = []
    monkeypatch.setattr(
        dash, "set_props", lambda target, props: asked.append((target, props))
    )
    shell.open_sheet("lexicon")
    shell.close_sheet("chat", group="chart")
    (opened_id, opened), (closed_id, closed) = asked
    assert opened_id == {"type": SHEETS_REQUEST, "group": "sheets"}
    assert opened["data"]["sheet"] == "lexicon" and opened["data"]["action"] == "open"
    assert closed_id["group"] == "chart" and closed["data"]["action"] == "close"
    with pytest.raises(ValueError, match="open, close, or toggle"):
        shell.open_sheet("lexicon", action="flip")


def test_the_outputs_follow_the_state_in_dashs_order():
    state = opened_state(opened_state(app_state(), "chat"), "notes")

    def entries(kind, names, key="sheet", **extra):
        return [{"id": {"type": kind, key: name, **extra}} for name in names]

    outputs = sheet_outputs(
        state,
        [
            {"id": {"type": "sifti-sheets"}},
            entries("dock", ["left"], key="side"),
            entries("pane", ["chat", "tools"]),
            entries("overlay", ["lexicon", "theme"]),
            entries("window", ["notes", "legend"]),
            entries("button", ["chat", "tools"], look="bar"),
            entries("button", ["chat", "tools"], look="page"),
        ],
    )
    store, docks, panes, overlays, windows, variants, colors = outputs
    assert store == state
    assert docks == [False]  # the left dock shows
    assert panes == [False, True]  # chat shows; tools hidden
    assert overlays == [False, False]
    assert windows == ["flex", "none"]
    assert variants == ["filled", "filled"]  # tools: closed on the bar, filled dark
    assert colors == [state["color"], "gray"]  # tools: closed on a page, gray


def test_around_draws_docks_only_where_sheets_dock_and_keeps_closed_ones_mounted():
    sheets = app_sheets(opened=["chat"], left_width=600)
    group = sheets.around("the claims grid")
    store, request, left, main, *floating = group.children
    assert store.id == {"type": "sifti-sheets", "group": "sheets"}
    assert store.data == sheets.state
    assert request.data is None
    assert left.className == "sifti-dock sifti-dock-left sifti-dock-resizable"
    assert left.hidden is False and left.style == {"width": 600}
    assert [pane.hidden for pane in left.children] == [False, True]
    assert main.className == "sifti-sheets-main" and main.children == "the claims grid"
    drawer, modal = floating  # no right dock: nothing docks there
    assert type(drawer).__name__ == "Drawer" and drawer.position == "right"
    assert drawer.keepMounted is True and drawer.opened is False
    assert drawer.size == "md"  # Mantine's default, never None
    assert type(modal).__name__ == "Modal" and modal.keepMounted is True


def test_a_window_drags_by_its_header_and_closes_from_its_button():
    needs_windows()
    *_, notes, legend = app_sheets(windows=True, opened=["notes"]).around().children
    assert (notes.display, legend.display) == ("flex", "none")
    # Windows open staggered, each visible under the last.
    assert legend.initialPosition["top"] > notes.initialPosition["top"]
    window = notes
    header, body, handle = window.children
    title, close = header.children
    assert title.children == "Notes"
    assert close.id == {"type": SHEET_CLOSE, "group": "sheets", "sheet": "notes"}
    assert body.className in window.excludeDragHandleSelector
    assert type(handle).__name__ == "FloatingWindowResizeHandle"


def test_buttons_show_whats_open_and_openers_wrap_anything():
    sheets = app_sheets(opened=["lexicon"], open_color="#a000aa")
    group = sheets.buttons(["chat", "lexicon"])
    chat, lexicon = group.children
    assert (chat.variant, chat.color) == ("filled", "dark")  # bar look, closed
    assert (lexicon.variant, lexicon.color) == ("filled", "#a000aa")
    assert lexicon.id == {
        "type": SHEET_BUTTON,
        "group": "sheets",
        "sheet": "lexicon",
        "look": "bar",
    }
    plain = sheets.button("theme", label="Colors", icon="tabler:palette")
    assert (plain.children, plain.variant) == ("Colors", "default")
    opener = sheets.opener("theme", "a link")
    assert opener.id["type"] == SHEET_OPENER and opener.n_clicks == 0
    with pytest.raises(KeyError, match="no sheet 'probe'"):
        sheets.opener("probe", "a link")


def test_groups_keep_their_own_ids():
    sheets = Sheets([Sheet("legend", "Legend", "x", kind="dock")], group="chart")
    assert sheets.store == {"type": "sifti-sheets", "group": "chart"}
    assert sheets.button("legend").id["group"] == "chart"


def test_the_callback_runs_the_rules_from_dashs_context(monkeypatch):
    import dash

    from sifti.callbacks import registered_callbacks

    (entry,) = [
        entry
        for entry in registered_callbacks()
        if entry.first_output.component_id["type"] == "sifti-sheets"
    ]
    # The drawers' and modals' opened: in and out of the same callback.
    properties = [
        (dependency.component_id["type"], dependency.component_property)
        for dependency in entry.arguments
    ]
    assert properties.count((SHEET_OVERLAY, "opened")) == 2
    assert entry.options["prevent_initial_call"] is True
    state = app_state()
    clicked = button_entry("chat", 1)
    context = types.SimpleNamespace(
        triggered_id=clicked["id"],
        inputs_list=inputs([clicked]),
        outputs_list=[{}, [{"id": {"side": "left"}}], [], [], [], [], []],
    )
    monkeypatch.setattr(dash, "ctx", context)
    store, docks, *_ = entry.function([1], [], [], [], None, state)
    assert is_open(store, "chat") and docks == [False]


def test_a_sheets_options_reach_its_component_but_never_its_id():
    sheets = Sheets(
        [
            Sheet(
                "log", "Log", "x", side="bottom", size="40%", options={"padding": "xl"}
            )
        ],
    )
    (drawer,) = sheets.around().children[3:]
    assert (drawer.position, drawer.size, drawer.padding) == ("bottom", "40%", "xl")
    with pytest.raises(ValueError, match="leave id out of options"):
        Sheet("log", "Log", "x", options={"id": "mine"})


def test_page_links_follow_the_registered_pages_in_their_order():
    from sifti.shell import page_links

    registry = {
        "claims": {"name": "Claims", "relative_path": "/claims", "order": 2},
        "home": {"name": "Home", "relative_path": "/", "order": 0},
        "communities.overview": {
            "name": "Communities",
            "relative_path": "/communities",
            "order": 1,
            "icon": "tabler:users-group",
        },
        "unordered": {"name": "Last", "relative_path": "/last"},
    }
    links = page_links(registry)
    assert [link["label"] for link in links] == [
        "Home",
        "Communities",
        "Claims",
        "Last",
    ]
    # Home marked only on itself; the others on the pages under them too.
    assert [link["match"] for link in links] == [
        "exact",
        "partial",
        "partial",
        "partial",
    ]
    assert links[1]["icon"] == "tabler:users-group"
    del registry["communities.overview"]  # a feature that's off: no page
    assert "Communities" not in [link["label"] for link in page_links(registry)]


def test_side_nav_lists_sections_under_their_headings():
    from sifti.shell import SIDE_NAV_LINK, SIDE_NAV_SECTION, SideNav

    nav = SideNav(
        [
            (
                "Charts",
                [
                    ("DriftChart", "/drift"),
                    {"label": "Bars", "href": "/bars", "match": "partial"},
                ],
            ),
            (None, [("Loose", "/loose")]),  # no heading
        ],
        id="nav",
        width=200,
    )
    items = nav.children
    assert [type(item).__name__ for item in items] == [
        "Div",
        "NavLink",
        "NavLink",
        "NavLink",
    ]
    assert items[0].children == "Charts" and items[0].className == SIDE_NAV_SECTION
    assert [item.href for item in items[1:]] == ["/drift", "/bars", "/loose"]
    assert items[2].active == "partial" and items[1].active == "exact"
    assert all(item.className == SIDE_NAV_LINK for item in items[1:])
    assert nav.style["width"] == 200 and nav.id == "nav"
