"""What sifti's components look like in a real browser: the checks done by
eye so far, made automatic."""

import pytest

dash = pytest.importorskip("dash")
dmc = pytest.importorskip("dash_mantine_components")

from dash import Input, Output, html  # noqa: E402

from sifti.dash import Markdown, Panel  # noqa: E402
from sifti.mantine import ChatEntry, ConfidenceRing, UserMenu  # noqa: E402
from sifti.notifications import NotificationCenter, notify, success  # noqa: E402
from sifti.users import User  # noqa: E402


@pytest.mark.parametrize(
    ("number", "shown"),
    [("value", "0.85"), ("percent", "85%"), ("plain", "85")],
)
def test_a_small_rings_number_stays_on_one_line(
    serve,
    page,
    line_count,
    number,
    shown,
):
    ring = ConfidenceRing(0.85, label="number", number=number, size=48, id="ring")
    page.goto(serve(html.Div(ring)))
    label = page.locator("#ring p").first  # the number, a Mantine Text
    label.wait_for()
    assert label.inner_text() == shown
    assert line_count(page, "#ring p") == 1  # 0.7.1: it wrapped, breaking the ring


def test_escaped_money_shows_as_money_beside_real_math(serve, page):
    note = Markdown(
        "Cost: $21,000. Rebate: $5,000. Payback: $$\\frac{C - R}{V}$$",
        math=True,
        escape_currency=True,
    )
    page.goto(serve(html.Div(note, id="note")))
    page.wait_for_selector("#note mjx-container", timeout=15_000)  # MathJax ran
    assert page.locator("#note mjx-container").count() == 1  # only the formula
    text = page.inner_text("#note")
    assert "$21,000" in text and "$5,000" in text  # money, shown as money
    assert "\\$" not in text  # no stray backslash


def test_notifications_appear_when_a_callback_sends_one(serve, page):
    def callbacks(app):
        @app.callback(
            Output("done", "children"),
            Input("save", "n_clicks"),
            prevent_initial_call=True,
        )
        def save(clicks):
            notify(success("Saved."))
            return "clicked"

    layout = [
        NotificationCenter(),
        html.Button("Save", id="save"),
        html.Div(id="done"),
    ]
    problems = []  # the browser's own errors, for the message if this fails
    page.on(
        "console",
        lambda message: message.type == "error" and problems.append(message.text),
    )
    page.on("pageerror", lambda error: problems.append(str(error)))
    page.goto(serve(layout, callbacks))
    page.click("#save")
    page.wait_for_selector("#done:has-text('clicked')", timeout=10_000)  # it ran
    try:
        page.get_by_text("Saved.").wait_for(timeout=5_000)
    except Exception as timeout:
        raise AssertionError(
            f"no notification; browser errors: {problems}"
        ) from timeout


def test_reasoning_stays_closed_until_its_label_is_clicked(serve, page):
    entry = ChatEntry("It's 4.", thinking="Two and two.", thinking_seconds=12)
    page.goto(serve(html.Div(entry)))
    label = page.get_by_text("Thought for 12 s")
    label.wait_for()
    reasoning = page.get_by_text("Two and two.")
    # Markdown renders asynchronously: wait until the text exists, so "not
    # visible" means closed, not yet drawn.
    reasoning.wait_for(state="attached", timeout=10_000)
    assert not reasoning.is_visible()  # closed at first
    label.click()
    reasoning.wait_for(state="visible", timeout=5_000)  # opened by its label


def angle_of(page, selector):
    """The rotation of an element's transform, in whole degrees."""
    return page.evaluate(
        """(selector) => {
            const style = getComputedStyle(document.querySelector(selector));
            const matrix = new DOMMatrix(style.transform);
            return Math.round((Math.atan2(matrix.b, matrix.a) * 180) / Math.PI);
        }""",
        selector,
    )


@pytest.mark.parametrize(
    ("side", "closed", "opened"),
    [
        ("left", -45, 45),  # a disclosure triangle: right, then down
        ("right", 45, -135),  # an accordion's: down, then up
    ],
)
def test_a_panels_chevron_turns_as_its_side_has_it(
    serve,
    page,
    side,
    closed,
    opened,
):
    page.emulate_media(reduced_motion="reduce")  # no turn to wait out
    panel = Panel(
        "Inside",
        title="Steps",
        collapsible=True,
        expanded=False,
        chevron_position=side,
        id="steps",
    )
    page.goto(serve(html.Div(panel, style={"width": "320px"})))
    chevron = "#steps .sifti-panel-chevron"
    page.wait_for_selector(chevron)
    title = page.locator("#steps summary > div").bounding_box()
    mark = page.locator(chevron).bounding_box()
    assert (mark["x"] < title["x"]) == (side == "left")
    assert angle_of(page, chevron) == closed
    page.click("#steps summary")
    page.wait_for_selector("#steps[open]")
    assert angle_of(page, chevron) == opened


def test_a_wide_code_block_in_chat_scrolls_inside_its_frame(serve, page):
    wide = "run(" + ", ".join(f"argument_{number}" for number in range(40)) + ")"
    entry = ChatEntry(f"Short:\n\n```\nok()\n```\n\nWide:\n\n```\n{wide}\n```")
    page.goto(serve(html.Div(entry, style={"width": "420px"})))
    blocks = page.locator(".sifti-chat-markdown pre")
    blocks.nth(1).wait_for()
    # The <pre> is the frame; the <code> inside it (a highlight.js block,
    # in Dash's Markdown) is the box that scrolls.
    measured = blocks.evaluate_all(
        """(blocks) => blocks.map((frame) => {
            const box = frame.querySelector("code");
            return {
                border: getComputedStyle(frame).borderTopWidth,
                frame_scrolls: frame.scrollWidth > frame.clientWidth,
                fills_frame: box.offsetWidth === frame.clientWidth,
                scrolls: box.scrollWidth > box.clientWidth,
                bar: box.offsetHeight - box.clientHeight,
            };
        })""",
    )
    short_block, wide_block = measured
    for block in measured:
        assert block["border"] == "1px"  # framed
        assert block["fills_frame"] and not block["frame_scrolls"]
    assert not short_block["scrolls"] and short_block["bar"] == 0  # none needed
    # The wide one scrolls, with sifti's own 8px scrollbar showing: drawn as
    # styled, whatever the system would do (macOS hides its own).
    assert wide_block["scrolls"] and wide_block["bar"] == 8


def test_the_user_menu_opens_from_the_avatar_with_the_users_name_first(serve, page):
    menu = UserMenu(
        [dmc.MenuItem("Expand all")],
        user=User(id="rosa-siftie", name="Rosa Siftie"),
        profile_href="/me",
        logout_url="/oauth2/sign_out",
    )
    page.goto(serve(html.Div(menu, style={"padding": "20px"})))
    trigger = page.locator(".sifti-user-menu-trigger")
    trigger.wait_for()
    # The avatar shows the initials; the button's label is for screen
    # readers only, so it takes no room.
    assert trigger.locator(".mantine-Avatar-root").inner_text().strip() == "RS"
    hidden = trigger.locator(".sifti-visually-hidden").bounding_box()
    assert hidden["width"] <= 1 and hidden["height"] <= 1
    trigger.click()
    page.locator(".mantine-Menu-dropdown").wait_for()
    assert page.locator(".mantine-Menu-label").inner_text().strip() == "Rosa Siftie"
    items = [
        text.strip() for text in page.locator(".mantine-Menu-item").all_inner_texts()
    ]
    assert items == ["Profile", "Expand all", "Sign out"]
    sign_out = page.locator(".mantine-Menu-item", has_text="Sign out")
    assert sign_out.get_attribute("href") == "/oauth2/sign_out"


def test_with_no_user_the_menu_opens_from_a_plain_icon(serve, page):
    menu = UserMenu([dmc.MenuItem("Expand all")], user=None)
    page.goto(serve(html.Div(menu, style={"padding": "20px"})))
    trigger = page.locator(".sifti-user-menu-trigger")
    trigger.wait_for()
    assert trigger.locator(".mantine-Avatar-root").count() == 0
    trigger.click()
    page.locator(".mantine-Menu-dropdown").wait_for()
    items = [
        text.strip() for text in page.locator(".mantine-Menu-item").all_inner_texts()
    ]
    assert items == ["Expand all"]


def test_a_grids_search_box_filters_its_rows_as_you_type(serve, page):
    pytest.importorskip("dash_ag_grid")
    from sifti.grid import Grid, number_column, text_column

    rows = [
        {"id": "a", "text": "Sanctions work", "n": 3},
        {"id": "b", "text": "Tariffs fail", "n": 5},
        {"id": "c", "text": "sanctions backfire", "n": 1},
    ]
    grid = Grid(
        rows,
        [text_column("text", "Claim"), number_column("n")],
        id="claims",
        row_id="id",
        search=True,
        filters=True,
        selection="multiple",
    )
    page.goto(serve(html.Div(grid, style={"padding": "20px", "width": "600px"})))
    page.locator(".ag-row").first.wait_for()
    assert page.locator(".ag-center-cols-container .ag-row").count() == 3
    page.locator("input[type=search]").fill("SANCTIONS")  # ignoring case
    try:
        page.wait_for_function(
            "document.querySelectorAll('.ag-center-cols-container .ag-row').length == 2",
            timeout=5000,
        )
    except Exception as timeout:
        # Say what the page held, so a failure shows where the chain broke.
        found = page.evaluate(
            """() => ({
                box: document.querySelector("input[type=search]").outerHTML,
                wrapper: document.querySelector("input[type=search]").parentElement.outerHTML.slice(0, 300),
                grid_api: Object.keys(window.dash_ag_grid || {}),
                rows: document.querySelectorAll('.ag-center-cols-container .ag-row').length,
            })""",
        )
        raise AssertionError(f"the search didn't filter the grid: {found}") from timeout
    shown = page.locator(".ag-center-cols-container .ag-row").all_inner_texts()
    assert all("anctions" in text for text in shown)
    assert page.locator(".ag-floating-filter").count() >= 2  # the filter row
    assert page.locator(".ag-selection-checkbox").count() >= 2  # boxes, per row


def shell_page(sheets, *, extra=()):
    """A page with sifti's bar, `sheets`' buttons on it, and the sheets
    around a plain view."""
    from sifti.shell import AppBar, AppPage

    return AppPage(
        AppBar("SIFTI", right=[sheets.buttons()]),
        sheets.around(html.Div(["The view", *extra], id="view")),
    )


def test_the_bar_is_dark_on_a_light_page_and_its_menus_too(serve, page):
    from sifti.shell import AppBar, AppPage, BarMenu, menu_group
    from sifti.theme import DARK

    bar = AppBar(
        "SIFTI",
        left=[
            BarMenu(
                "File",
                [
                    dmc.MenuItem("New"),
                    *menu_group("Examples", [dmc.MenuItem("Sanctions")]),
                ],
            ),
        ],
    )
    page.goto(serve(AppPage(bar, html.Div("The view"))))
    page.locator(".sifti-bar").wait_for()

    def background(selector):
        return page.locator(selector).first.evaluate(
            "element => getComputedStyle(element).backgroundColor",
        )

    red, green, blue = (int(DARK.surface[index : index + 2], 16) for index in (1, 3, 5))
    assert background(".sifti-bar") == f"rgb({red}, {green}, {blue})"
    page.locator(".sifti-bar-menu-trigger").click()
    page.locator(".sifti-bar-menu").first.wait_for()
    assert background(".sifti-bar-menu") == f"rgb({red}, {green}, {blue})"
    # The group: a submenu, or (older Mantine Components) a labeled group.
    shown = page.locator(".sifti-bar-menu").first.inner_text()
    assert "New" in shown and "Examples" in shown


def test_a_dock_shows_and_hides_from_its_button(serve, page):
    from sifti.shell import Sheet, Sheets

    sheets = Sheets(
        [
            Sheet("chat", "Chat", html.P("The chat"), kind="dock", side="left"),
            Sheet("tools", "Tools", html.P("The tools"), kind="dock", side="left"),
        ],
    )
    page.goto(serve(shell_page(sheets)))
    page.locator("#view").wait_for()
    chat, tools = page.get_by_text("The chat"), page.get_by_text("The tools")
    assert not chat.is_visible() and not tools.is_visible()
    page.get_by_role("button", name="Chat").click()
    chat.wait_for(state="visible", timeout=5000)
    view_width = page.locator("#view").bounding_box()["width"]
    page.get_by_role("button", name="Tools").click()  # replaces the chat
    tools.wait_for(state="visible", timeout=5000)
    assert not chat.is_visible()
    page.get_by_role("button", name="Tools").click()  # showing: closes the dock
    tools.wait_for(state="hidden", timeout=5000)
    # The view takes the dock's width back.
    assert page.locator("#view").bounding_box()["width"] > view_width


def test_a_drawer_closed_by_its_own_button_opens_again_with_one_click(serve, page):
    from sifti.shell import Sheet, Sheets

    sheets = Sheets([Sheet("lexicon", "Lexicon", html.P("The lexicon"))])
    page.goto(serve(shell_page(sheets)))
    page.locator("#view").wait_for()
    lexicon = page.get_by_text("The lexicon")
    page.get_by_role("button", name="Lexicon").click()
    lexicon.wait_for(state="visible", timeout=5000)
    page.locator(".mantine-Drawer-close").click()
    lexicon.wait_for(state="hidden", timeout=5000)
    # The store heard it close: one click opens it again, not two.
    page.get_by_role("button", name="Lexicon").click()
    lexicon.wait_for(state="visible", timeout=5000)


def test_a_callback_opens_a_sheet_and_what_was_typed_in_it_survives(serve, page):
    from sifti.shell import Sheet, Sheets, open_sheet

    sheets = Sheets(
        [
            Sheet(
                "theme",
                "Theme",
                dmc.TextInput(id="theme-name", placeholder="A name"),
                kind="modal",
            ),
        ],
    )
    asker = html.Button("Pick a theme", id="ask", n_clicks=0)

    def callbacks(app):
        @app.callback(
            Output("asked", "children"),
            Input("ask", "n_clicks"),
            prevent_initial_call=True,
        )
        def ask(clicks):
            open_sheet("theme")
            return f"asked {clicks}"

    layout = shell_page(sheets, extra=[asker, html.Span(id="asked")])
    page.goto(serve(layout, callbacks))
    page.locator("#ask").click()
    name = page.locator("#theme-name")
    name.wait_for(state="visible", timeout=5000)
    name.fill("Dusk")
    page.locator(".mantine-Modal-close").click()
    name.wait_for(state="hidden", timeout=5000)
    page.locator("#ask").click()  # asked again: opens again
    name.wait_for(state="visible", timeout=5000)
    assert name.input_value() == "Dusk"  # kept mounted while closed


def test_a_window_floats_and_closes_from_its_header(serve, page):
    from sifti.shell import Sheet, Sheets, windows_available

    if not windows_available():
        pytest.skip("floating windows need dash-mantine-components 3.1 or later")
    sheets = Sheets([Sheet("notes", "Notes", html.P("The notes"), kind="window")])
    page.goto(serve(shell_page(sheets)))
    page.locator("#view").wait_for()
    notes = page.get_by_text("The notes")
    assert not notes.is_visible()
    page.get_by_role("button", name="Notes").click()
    notes.wait_for(state="visible", timeout=5000)
    page.locator(".sifti-window-header button").click()
    notes.wait_for(state="hidden", timeout=5000)


def test_choosing_a_theme_draws_the_page_again_in_it(serve, page):
    from sifti.dash import Panel
    from sifti.mantine import ThemeChooser
    from sifti.theme import DARK

    def layout():  # drawn for each page load, in its user's theme
        return html.Div([ThemeChooser(["light", "dark"]), Panel("Hello", id="hello")])

    page.goto(serve(layout))
    page.locator("#hello").wait_for()

    def scheme():
        return page.evaluate(
            "document.documentElement.getAttribute('data-mantine-color-scheme')",
        )

    assert scheme() == "light"
    page.get_by_label("Dark").check()
    # The page reloads, drawn in the dark theme: Mantine's scheme, and
    # sifti's own colors (the panel's), and the choice selected.
    page.wait_for_function(
        "document.documentElement.getAttribute('data-mantine-color-scheme') "
        "=== 'dark'",
        timeout=5000,
    )
    page.locator("#hello").wait_for()
    red, green, blue = (int(DARK.text[index : index + 2], 16) for index in (1, 3, 5))
    color = page.locator("#hello").evaluate(
        "element => getComputedStyle(element).color",
    )
    assert color == f"rgb({red}, {green}, {blue})"  # the panel's text: amber
    assert page.get_by_label("Dark").is_checked()


def test_a_theme_kept_in_a_session_profile_is_forgotten_from_the_panel(serve, page):
    # Nobody signed in: the browser's own session profile keeps the theme
    # chosen; the profile panel lists it, and forgetting it draws the page
    # again in the app's default. Each step says which failed: the panel's
    # callback's answers and the page's errors are kept for the message.
    pytest.importorskip("dash_ag_grid")
    from sifti import profile as profiles
    from sifti.mantine import ThemeChooser
    from sifti.profile import MemoryProfileStore, install_profile
    from sifti.profile_panel import ProfilePanel

    def layout():
        return html.Div([ThemeChooser(["light", "dark"]), ProfilePanel()])

    def callbacks(app):
        install_profile(app.server, store=MemoryProfileStore())

    answers, errors = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "response",
        lambda response: (
            answers.append(
                (response.status, response.headers.get("set-cookie", "")),
            )
            if "_dash-update-component" in response.url
            else None
        ),
    )

    def scheme():
        return page.evaluate(
            "document.documentElement.getAttribute('data-mantine-color-scheme')",
        )

    def theme_cookie():
        return [
            cookie["value"]
            for cookie in page.context.cookies()
            if cookie["name"] == "sifti_theme"
        ]

    try:
        page.goto(serve(layout, callbacks))
        page.get_by_text("this profile lasts until you close").wait_for()
        page.get_by_label("Dark").check()
        page.wait_for_function(
            "document.documentElement.getAttribute('data-mantine-color-scheme') "
            "=== 'dark'",
            timeout=5000,
        )
        # The panel lists the theme, kept in this browser's profile.
        row = page.locator(".ag-row", has_text="Theme")
        row.wait_for()
        row.locator(".ag-checkbox-input").check()
        # The grid has taken the selection (and told Dash) before the click.
        page.locator(".ag-row.ag-row-selected", has_text="Theme").wait_for()
        page.wait_for_timeout(200)
        answers.clear()
        page.get_by_role("button", name="Forget selected").click()
        try:
            page.wait_for_function(
                "document.documentElement.getAttribute("
                "'data-mantine-color-scheme') === 'light'",
                timeout=5000,
            )
        except Exception:
            pytest.fail(
                "still dark after Forget selected: "
                f"the panel's callback answered {answers}, "
                f"the theme cookie is {theme_cookie()}, "
                f"the page's errors: {errors}",
            )
        assert scheme() == "light"
        assert theme_cookie() == []  # cleared, or it would bring dark back
    finally:
        profiles._reset()


def test_pins_flip_at_once_and_are_kept(serve, page):
    # A pin toggle and a grid's pin column, clicked as a person would: each
    # shows the pin at once and the person's profile keeps it.
    pytest.importorskip("dash_ag_grid")
    from sifti import profile as profiles
    from sifti.grid import Grid, text_column
    from sifti.pins import PinToggle, pin_column, pin_rows
    from sifti.profile import MemoryProfileStore, install_profile

    store = MemoryProfileStore()
    rows = [{"id": "s-1", "text": "One"}, {"id": "s-2", "text": "Two"}]

    def layout():
        return html.Div(
            [
                html.Div(PinToggle("statement", "s-9", title="Nine"), id="toggle"),
                Grid(
                    pin_rows(rows, kind="statement"),
                    [pin_column("statement", title_field="text"), text_column("text")],
                    id="grid",
                    row_id="id",
                ),
            ],
        )

    def callbacks(app):
        install_profile(app.server, store=store)

    def pinned():
        return {pin.item for owner in owners() for pin in store.pins(owner, "", None)}

    def owners():
        rows = store._connection().execute("SELECT kind, id FROM owners").fetchall()
        return [profiles.Owner(kind, owner) for kind, owner in rows]

    try:
        page.goto(serve(layout, callbacks))
        toggle = page.locator("#toggle .sifti-pin")
        toggle.wait_for()
        assert toggle.get_attribute("aria-pressed") == "false"
        toggle.click()
        assert toggle.get_attribute("aria-pressed") == "true"  # at once
        page.wait_for_timeout(300)  # the request lands
        assert pinned() == {"s-9"}
        # The grid: an unpinned row's pin shows on hover; a click pins it.
        row = page.locator('.ag-row[row-id="s-2"]')
        row.hover()
        row.locator(".sifti-pin").click()
        page.wait_for_timeout(300)
        assert pinned() == {"s-9", "s-2"}
        assert row.locator(".sifti-pin").get_attribute("aria-pressed") == "true"
        # Drawn again: as kept.
        page.reload()
        page.locator('.ag-row[row-id="s-2"] .sifti-pin[aria-pressed="true"]').wait_for()
        assert page.locator("#toggle .sifti-pin").get_attribute("aria-pressed") == (
            "true"
        )
    finally:
        profiles._reset()


def test_pin_events_tell_the_app_s_callbacks_once_saved(serve, page):
    # PinEvents in the layout: a toggle's click and a grid pin's each reach
    # a callback of the app's, after the server saved them; a second store
    # with a pattern-matching id hears the same.
    pytest.importorskip("dash_ag_grid")
    import json

    from dash import Input, Output

    from sifti import profile as profiles
    from sifti.grid import Grid, text_column
    from sifti.pins import PIN_EVENTS, PinEvents, PinToggle, pin_column, pin_rows
    from sifti.profile import MemoryProfileStore, install_profile

    store = MemoryProfileStore()
    rows = [{"id": "s-1", "text": "One"}]
    matched = {"type": "pins-heard", "name": "side"}

    def layout():
        return html.Div(
            [
                PinEvents(),
                PinEvents(id=matched),
                html.Div(PinToggle("statement", "s-9", title="Nine"), id="toggle"),
                Grid(
                    pin_rows(rows, kind="statement"),
                    [pin_column("statement", title_field="text"), text_column("text")],
                    id="grid",
                    row_id="id",
                ),
                html.Pre(id="heard"),
                html.Pre(id="heard-too"),
            ],
        )

    def callbacks(app):
        install_profile(app.server, store=store)

        @app.callback(
            Output("heard", "children"),
            Input(PIN_EVENTS, "data"),
            prevent_initial_call=True,
        )
        def hear(event):
            return json.dumps([event["kind"], event["item"], event["on"]])

        @app.callback(
            Output("heard-too", "children"),
            Input(matched, "data"),
            prevent_initial_call=True,
        )
        def hear_too(event):
            return event["item"]

    def heard(text):
        page.wait_for_function(
            "([text]) => document.querySelector('#heard').textContent === text",
            arg=[text],
            timeout=5000,
        )

    try:
        page.goto(serve(layout, callbacks))
        toggle = page.locator("#toggle .sifti-pin")
        toggle.wait_for()
        toggle.click()
        heard('["statement", "s-9", true]')
        assert page.locator("#heard-too").text_content() == "s-9"
        toggle.click()
        heard('["statement", "s-9", false]')
        row = page.locator('.ag-row[row-id="s-1"]')
        row.hover()
        row.locator(".sifti-pin").click()
        heard('["statement", "s-1", true]')
    finally:
        profiles._reset()


def test_remembered_docks_open_as_left_and_as_wide(serve, page):
    # A group with remember=True: the dock a person opens, and the width
    # they drag it to, come back when the page is drawn again.
    from sifti import profile as profiles
    from sifti.profile import MemoryProfileStore, install_profile
    from sifti.shell import Sheet, Sheets

    def layout():  # drawn for each page load: each person's own docks
        sheets = Sheets(
            [
                Sheet("chat", "Chat", html.Div("the chat"), kind="dock", side="left"),
                Sheet(
                    "tools", "Tools", html.Div("the tools"), kind="dock", side="left"
                ),
            ],
            group="remembering",
            opened=["chat"],
            remember=True,
        )
        return html.Div(
            [sheets.buttons(), sheets.around(html.Div("the view"))],
            style={"height": "600px", "display": "flex", "flexDirection": "column"},
        )

    def callbacks(app):
        install_profile(app.server, store=MemoryProfileStore())

    try:
        page.goto(serve(layout, callbacks))
        page.get_by_text("the chat").wait_for()
        page.get_by_role("button", name="Tools").click()
        page.get_by_text("the tools").wait_for()
        dock = page.locator(".sifti-dock-left")
        # Drag its corner 100 px wider, then let go: the width is saved.
        box = dock.bounding_box()
        corner = (box["x"] + box["width"] - 3, box["y"] + box["height"] - 3)
        page.mouse.move(*corner)
        page.mouse.down()
        page.mouse.move(corner[0] + 100, corner[1], steps=8)
        page.mouse.up()
        widened = round(dock.bounding_box()["width"])
        assert widened > round(box["width"]) + 50
        page.wait_for_timeout(600)  # the width's request lands
        page.reload()
        page.get_by_text("the tools").wait_for()
        assert not page.get_by_text("the chat").is_visible()
        assert (
            abs(
                round(page.locator(".sifti-dock-left").bounding_box()["width"])
                - widened
            )
            <= 2
        )
    finally:
        profiles._reset()


def test_a_rows_button_tells_a_callback_which_row(serve, page):
    # An action column: rows naming a label get a button, others none; a
    # click reaches a callback through cellRendererData, with the row's id,
    # and leaves the row's selection alone.
    pytest.importorskip("dash_ag_grid")
    import json

    from dash import Input, Output

    from sifti.grid import ACTION_CLASS, Grid, action_column, text_column

    rows = [
        {"id": "c-1", "text": "Swept already", "sweep": None},
        {"id": "c-2", "text": "Not swept yet", "sweep": "Sweep"},
    ]

    def layout():
        return html.Div(
            [
                Grid(
                    rows,
                    [action_column("sweep", action="sweep"), text_column("text")],
                    id="grid",
                    row_id="id",
                    selection="multiple",
                ),
                html.Pre(id="asked"),
            ],
        )

    def callbacks(app):
        @app.callback(
            Output("asked", "children"),
            Input("grid", "cellRendererData"),
            prevent_initial_call=True,
        )
        def asked(data):
            return json.dumps([data["value"], data["rowId"]])

    page.goto(serve(layout, callbacks))
    page.locator('.ag-row[row-id="c-2"]').wait_for()
    assert page.locator(f'.ag-row[row-id="c-1"] .{ACTION_CLASS}').count() == 0
    button = page.locator(f'.ag-row[row-id="c-2"] .{ACTION_CLASS}')
    assert button.text_content() == "Sweep"
    button.click()
    page.wait_for_function(
        "() => document.querySelector('#asked').textContent !== ''",
        timeout=5000,
    )
    assert json.loads(page.locator("#asked").text_content()) == ["sweep", "c-2"]
    assert page.locator(".ag-row.ag-row-selected").count() == 0
    # It reads as a button (a border, not bare text), and the checkbox column
    # is only as wide as its box needs.
    border = button.evaluate("node => getComputedStyle(node).borderLeftWidth")
    assert border == "1px"
    from sifti.grid import SELECTION_PX

    boxes = page.locator('.ag-header-cell[col-id="ag-Grid-SelectionColumn"]')
    assert boxes.bounding_box()["width"] <= SELECTION_PX + 1


def test_a_rows_menu_tells_a_callback_the_choice_and_the_row(serve, page):
    # A menu column: rows with choices get a menu, others none; a choice
    # reaches a callback through cellRendererData, with the row's id; the
    # row isn't selected, and the menu shows its prompt again.
    pytest.importorskip("dash_ag_grid")
    import json

    from dash import Input, Output

    from sifti.grid import MENU_CLASS, Grid, menu_column, text_column

    rows = [
        {"id": "c-1", "text": "Nothing to do", "actions": []},
        {
            "id": "c-2",
            "text": "Swept",
            "actions": [
                {"value": "continue", "label": "Continue sweep"},
                {"value": "clear", "label": "Clear sweep"},
            ],
        },
    ]

    def layout():
        return html.Div(
            [
                Grid(
                    rows,
                    [menu_column("actions", prompt="Sweep…"), text_column("text")],
                    id="grid",
                    row_id="id",
                    selection="multiple",
                ),
                html.Pre(id="asked"),
            ],
        )

    def callbacks(app):
        @app.callback(
            Output("asked", "children"),
            Input("grid", "cellRendererData"),
            prevent_initial_call=True,
        )
        def asked(data):
            return json.dumps([data["value"], data["rowId"]])

    page.goto(serve(layout, callbacks))
    page.locator('.ag-row[row-id="c-2"]').wait_for()
    assert page.locator(f'.ag-row[row-id="c-1"] .{MENU_CLASS}').count() == 0
    menu = page.locator(f'.ag-row[row-id="c-2"] .{MENU_CLASS}')
    menu.select_option("clear")
    page.wait_for_function(
        "() => document.querySelector('#asked').textContent !== ''",
        timeout=5000,
    )
    assert json.loads(page.locator("#asked").text_content()) == ["clear", "c-2"]
    assert menu.input_value() == ""  # its prompt again
    assert page.locator(".ag-row.ag-row-selected").count() == 0
