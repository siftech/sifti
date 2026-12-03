"""sifti's Markdown: math, the currency safety net, app-wide defaults, and
their use in chat."""

import pytest

from sifti.dash import Markdown, configure_markdown, escape_currency


@pytest.fixture
def defaults():
    """Each test starts, and ends, with sifti's defaults: both off."""
    configure_markdown(math=False, escape_currency=False)
    yield
    configure_markdown(math=False, escape_currency=False)


def pieces(component, kind):
    found = [component] if type(component).__name__ == kind else []
    children = getattr(component, "children", None)
    if children is None or isinstance(children, str):
        return found
    for child in children if isinstance(children, (list, tuple)) else [children]:
        found.extend(pieces(child, kind))
    return found


# ---------------------------------------------------------------- escaping


@pytest.mark.parametrize(
    ("text", "escaped"),
    [
        ("Cost: $21,000. Rebate: $5,000.", "Cost: \\$21,000. Rebate: \\$5,000."),
        ("Already \\$21,000.", "Already \\$21,000."),  # not twice
        ("$$x = \\frac{21000}{3}$$ and $2", "$$x = \\frac{21000}{3}$$ and \\$2"),
        ("$$x = $5$$", "$$x = $5$$"),  # inside displayed math: left alone
        ("Code `price = $5` then $7", "Code `price = $5` then \\$7"),
        ("```\nprice = '$5'\n```\nthen $9", "```\nprice = '$5'\n```\nthen \\$9"),
        ("~~~\n$5\n~~~\n$6", "~~~\n$5\n~~~\n\\$6"),
        ("Streaming $$\\frac{a}{$1", "Streaming $$\\frac{a}{$1"),  # unclosed $$
        ("Inline math $x + 1$, a lone $, US$", "Inline math $x + 1$, a lone $, US$"),
        ("No dollars at all.", "No dollars at all."),
    ],
)
def test_money_is_escaped_and_math_and_code_are_not(text, escaped):
    assert escape_currency(text) == escaped


def test_the_known_misfire_on_math_starting_with_a_digit():
    # Why escape_currency is a separate switch: this was meant as math.
    assert escape_currency("$2x + 1$") == "\\$2x + 1$"


# ------------------------------------------------------- the component


def test_math_and_escaping_are_off_unless_asked(defaults):
    plain = Markdown("Cost: $5", id="note", className="mine")
    assert plain.mathjax is False and plain.children == "Cost: $5"
    assert (plain.id, plain.className) == ("note", "mine")
    both = Markdown("Cost: $5", math=True, escape_currency=True)
    assert both.mathjax is True and both.children == "Cost: \\$5"


def test_apps_set_the_defaults_once(defaults):
    assert configure_markdown(math=True) == {"math": True, "escape_currency": False}
    assert Markdown("$x$").mathjax is True
    configure_markdown(escape_currency=True)  # only what's given changes
    shown = Markdown("Cost: $5")
    assert shown.mathjax is True and shown.children == "Cost: \\$5"
    assert Markdown("Cost: $5", math=False, escape_currency=False).mathjax is False


# ------------------------------------------------------------------ chat


def test_chat_entries_render_math_in_the_message_and_its_reasoning(defaults):
    from sifti.mantine import ChatEntry

    entry = ChatEntry(
        "Payback: $$\\frac{C - R}{V}$$, with C at $21,000.",
        thinking="Rebate is $5,000.",
        math=True,
        escape_currency=True,
    )
    body, reasoning = sorted(pieces(entry, "Markdown"), key=lambda m: m.className)
    assert body.mathjax is True and reasoning.mathjax is True
    assert body.children == "Payback: $$\\frac{C - R}{V}$$, with C at \\$21,000."
    assert reasoning.children == "Rebate is \\$5,000."
    configure_markdown(math=True)
    (default,) = pieces(ChatEntry("$x$"), "Markdown")
    assert default.mathjax is True  # the app's default


def test_streaming_escapes_what_it_shows_not_what_it_returns(defaults):
    from sifti.mantine import stream_reply

    sent = []
    reply = stream_reply(
        "answer",
        [("thinking", "Costs $5,000."), "It's $21", ",000."],
        interval=0.0,
        escape_currency=True,
        set_props=lambda target, props: sent.append((target, props)),
    )
    shown = [props["children"] for target, props in sent if target == "answer-text"]
    assert shown[-1] == "It's \\$21,000."  # escaped as sent, across pieces
    thoughts = [p["children"] for t, p in sent if t == "answer-thinking-text"]
    assert thoughts[-1] == "Costs \\$5,000."
    assert reply.text == "It's $21,000."  # returned as the model wrote it
    assert reply.thinking == "Costs $5,000."
