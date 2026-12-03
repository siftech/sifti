"""What sifti's components look like in a real browser: the checks done by
eye so far, made automatic."""

import pytest

dash = pytest.importorskip("dash")
dmc = pytest.importorskip("dash_mantine_components")

from dash import Input, Output, html  # noqa: E402

from sifti.dash import Markdown  # noqa: E402
from sifti.mantine import ChatEntry, ConfidenceRing  # noqa: E402
from sifti.notifications import NotificationCenter, notify, success  # noqa: E402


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
