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
