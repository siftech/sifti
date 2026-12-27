"""Mantine controls: icons and nuggets, and reading nuggets in callbacks."""

import json

import pytest

pytest.importorskip("dash_mantine_components")

pytest.importorskip("dash_iconify")

from sifti.mantine import (
    Icon,
    Nuggets,
    checked_nuggets,
    clicked_nugget,
    nugget_names,
    nugget_pattern,
)


def pieces(component, kind):
    """Every component of a stand-in type within a tree."""
    found = [component] if type(component).__name__ == kind else []
    children = getattr(component, "children", None)
    if children is None or isinstance(children, str):
        return found
    if not isinstance(children, (list, tuple)):
        children = [children]
    return found + [piece for child in children for piece in pieces(child, kind)]


TOPICS = [{"name": "nato"}, {"name": "中国", "color": "#fde"}, {"name": "Kremlin"}]


def test_nuggets_sort_by_name_and_key_their_ids_by_it():
    tray = Nuggets("topic_nugget", TOPICS, delete=True)
    checks = pieces(tray, "Checkbox")
    names = [check.id["name"] for check in checks]
    assert names == ["Kremlin", "nato", "%E4%B8%AD%E5%9B%BD"]  # casefolded order
    first = checks[0].id
    assert set(first) == {"type", "index", "name", "piece"}  # your patterns match
    assert first["type"] == "topic_nugget" and first["piece"] == "check"
    assert [check.id["index"] for check in checks] == [0, 1, 2]
    assert len(pieces(tray, "ActionIcon")) == 6  # info and delete for each
    fills = [paper.bg for paper in pieces(tray, "Paper")]
    assert "#fde" in fills  # an item's own color


def test_nuggets_start_checked_as_asked():
    tray = Nuggets("topic_nugget", TOPICS, checked={"nato"})
    states = {check.id["name"]: check.checked for check in pieces(tray, "Checkbox")}
    assert states == {"Kremlin": False, "nato": True, "%E4%B8%AD%E5%9B%BD": False}


def test_icons_wrap_dash_iconify():
    icon = Icon("tabler:info-circle", width=16)
    # Dash components keep each property as an attribute.
    assert icon.icon == "tabler:info-circle" and icon.width == 16


def test_patterns_match_every_nugget_piece():
    from dash import ALL

    assert nugget_pattern("topic_nugget", "delete") == {
        "type": "topic_nugget",
        "index": ALL,
        "name": ALL,
        "piece": "delete",
    }
    with pytest.raises(ValueError, match="nugget pieces"):
        nugget_pattern("topic_nugget", "trash")


def check_entry(name, checked, index=0):
    return {
        "id": {
            "type": "topic_nugget",
            "index": index,
            "name": name,
            "piece": "check",
        },
        "property": "checked",
        "value": checked,
    }


def test_checked_nuggets_read_the_callback_context():
    grouping = [  # as Dash hands an ALL state: a list of entries
        [
            check_entry("nato", True, 0),
            check_entry("%E4%B8%AD%E5%9B%BD", True, 1),
            check_entry("Kremlin", False, 2),
        ],
        {"id": "other-input", "property": "value", "value": "x"},
    ]
    assert checked_nuggets("topic_nugget", grouping=grouping) == ["nato", "中国"]


def test_clicked_nuggets_name_the_one_clicked():
    def fired(name, clicks, piece="delete"):
        component = {
            "type": "topic_nugget",
            "index": 0,
            "name": name,
            "piece": piece,
        }
        return [{"prop_id": json.dumps(component) + ".n_clicks", "value": clicks}]

    def clicked(events, piece="delete"):
        return clicked_nugget("topic_nugget", piece, triggered=events)

    assert clicked(fired("%E4%B8%AD%E5%9B%BD", 1)) == "中国"
    assert clicked(fired("nato", None)) is None  # drawn, not clicked
    assert clicked(fired("nato", 1, "info")) is None  # another piece
    assert clicked(fired("nato", 1, "info"), "info") == "nato"
    assert clicked([{"prop_id": "button.n_clicks", "value": 1}]) is None


def test_items_override_the_groups_pieces():
    topics = [
        {"name": "nato"},
        {"name": "中国", "info": False},
        {"name": "Kremlin", "checkbox": False, "delete": True},
    ]
    tray = Nuggets("topic_nugget", topics, info=True, checkbox=True)
    checks = {check.id["name"] for check in pieces(tray, "Checkbox")}
    assert checks == {"nato", "%E4%B8%AD%E5%9B%BD"}  # Kremlin opted out
    icons = {(icon.id["name"], icon.id["piece"]) for icon in pieces(tray, "ActionIcon")}
    assert icons == {
        ("nato", "info"),
        ("Kremlin", "info"),
        ("Kremlin", "delete"),  # opted in, though the group has no deletes
    }


def test_every_nugget_has_its_own_id_and_names_come_back_in_order():
    bare = [{"name": "b", "checkbox": False, "info": False}, {"name": "a"}]
    tray = Nuggets("topic_nugget", bare)
    chips = [paper for paper in pieces(tray, "Paper") if getattr(paper, "id", None)]
    assert [chip.id["name"] for chip in chips] == ["a", "b"]  # b has no pieces
    assert {chip.id["piece"] for chip in chips} == {"nugget"}
    grouping = [
        [
            {"id": chip.id, "property": "id", "value": chip.id}
            for chip in reversed(chips)  # Dash's order needn't be display order
        ],
    ]
    assert nugget_names("topic_nugget", grouping=grouping) == ["a", "b"]


def test_chat_entries_are_compact_cards_on_their_speakers_side():
    from sifti.mantine import ChatEntry, ChatSpeaker, chat_tint
    from sifti.theme import current_theme

    claude = ChatSpeaker(name="Claude", color="#7c3aed", subtitle="assistant")
    card = ChatEntry("Hello **there**.\n", speaker=claude)
    # No padding, contents clipped to the corners: the header band starts at
    # the very top and follows the rounding (no Card.Section to rely on).
    assert card.padding == 0 and card.style["overflow"] == "hidden"
    assert not pieces(card, "CardSection")
    assert card.style["marginRight"] == "auto"  # left speakers sit left
    header = next(
        box
        for box in pieces(card, "Box")
        if "sifti-chat-header" in (box.className or "").split()
    )
    assert header.style["backgroundColor"] == chat_tint("#7c3aed")
    (avatar,) = pieces(card, "Avatar")
    assert avatar.radius == "xl" and avatar.name == "Claude"  # initials, round
    assert avatar.color == "#7c3aed"  # the color stays, in the avatar
    name, subtitle = pieces(card, "Text")[:2]
    assert (name.children, subtitle.children) == ("Claude", "assistant")
    app = current_theme().app
    assert name.c == app.text and subtitle.c == app.muted_text  # readable text
    (markdown,) = pieces(card, "Markdown")
    assert markdown.children == "Hello **there**."  # trimmed


def test_chat_entries_take_actions_footers_and_overrides():
    from sifti.mantine import ChatEntry, ChatSpeaker

    you = ChatSpeaker(name="you", align="right", image="/me.png")
    copy = Icon("tabler:copy")
    card = ChatEntry(
        "two\nlines",
        speaker=you,
        subtitle="10:42",
        actions=[copy],
        footer="sources",
        markdown=False,
        style={"opacity": 0.9},
        id={"type": "chat-entry", "index": 3},
    )
    # The side, the corner clipping, no shrinking, and the caller's style.
    assert card.style == {
        "marginLeft": "auto",
        "overflow": "hidden",
        "flexShrink": 0,  # a scrolling history scrolls, not squeezes
        "opacity": 0.9,
    }
    assert card.id == {"type": "chat-entry", "index": 3}
    (avatar,) = pieces(card, "Avatar")
    assert avatar.radius == "sm" and avatar.src == "/me.png"
    texts = [text.children for text in pieces(card, "Text")]
    assert "10:42" in texts and "two\nlines" in texts  # as written
    assert not pieces(card, "Markdown")
    assert copy in pieces(card, "DashIconify")
    assert "sources" in [box.children for box in pieces(card, "Box")]
    with pytest.raises(ValueError, match="left or right"):
        ChatEntry("x", speaker=ChatSpeaker(align="center"))


def test_chat_histories_put_their_id_on_the_list_and_append_by_patch():
    from sifti.mantine import ChatEntry, ChatHistory, append_chat

    first = ChatEntry("hi")
    history = ChatHistory("chat", [first], h=400, title="Conversation")

    def with_id(component):
        if getattr(component, "id", None) == "chat":
            return [component]
        children = getattr(component, "children", None)
        if children is None or isinstance(children, str):
            return []
        children = children if isinstance(children, (list, tuple)) else [children]
        return [found for child in children for found in with_id(child)]

    (listing,) = with_id(history)
    assert listing.children == [first]  # the entries themselves: appendable
    assert listing.style["display"] == "flex" and listing.style["gap"] == "12px"
    assert listing.style["maxHeight"] == "400px"
    second, third = ChatEntry("one"), ChatEntry("two")
    patch = append_chat(second, third)
    # What Dash sends the browser: a real Patch is write-only, so read it
    # the way Dash does.
    appended = [
        operation["params"]["value"]
        for operation in patch.to_plotly_json()["operations"]
        if operation["operation"] == "Append"
    ]
    assert appended == [second, third]


def test_chat_histories_scroll_rather_than_squeeze_their_entries():
    from importlib import resources

    css = resources.files("sifti").joinpath("sifti.css").read_text()
    assert ".sifti-chat-history > *" in css and "flex-shrink: 0" in css


def test_chat_histories_mark_themselves_for_autoscroll():
    from sifti.mantine import ChatHistory

    def listing(history):
        return next(
            component
            for component in pieces(history, "Div")
            if getattr(component, "id", None) == "chat"
        )

    following = listing(ChatHistory("chat", h=300))
    assert getattr(following, "data-autoscroll") == "pinned"  # the default
    always = listing(ChatHistory("chat", h=300, autoscroll="always"))
    assert getattr(always, "data-autoscroll") == "always"
    still = listing(ChatHistory("chat", h=300, autoscroll=False))
    assert not hasattr(still, "data-autoscroll")
    with pytest.raises(ValueError, match="autoscroll"):
        ChatHistory("chat", autoscroll="sometimes")


def test_the_autoscroll_script_ships_with_the_stylesheet():
    from importlib import resources

    import sifti

    (declared,) = sifti._js_dist
    script = resources.files("sifti").joinpath(declared["relative_package_path"])
    assert "data-autoscroll" in script.read_text()


def test_chat_inputs_lay_out_their_actions_by_count():
    from sifti.mantine import ChatAction, ChatInput, chat_input_ids

    ids = chat_input_ids("inquiry")
    default = ChatInput("inquiry")
    (send,) = pieces(default, "Button")
    assert send.id == ids.action("send")
    assert "sifti-chat-primary" in send.className.split()  # Ctrl+Enter finds it
    assert pieces(default, "Group") and send.fullWidth  # one action: beside
    assert pieces(default, "Textarea")[0].id == ids.text
    assert not pieces(default, "Store")  # no attachments unless asked
    three = [
        ChatAction("send", "Submit Inquiry", icon="tabler:send", primary=True),
        ChatAction("discuss", "Discuss", icon="tabler:messages"),
        ChatAction("summarize", "Summarize"),
    ]
    below = ChatInput("inquiry", three)
    assert not any(button.fullWidth for button in pieces(below, "Button"))  # a row
    forced = ChatInput("inquiry", three, actions_layout="side")
    assert all(button.fullWidth for button in pieces(forced, "Button"))
    with pytest.raises(ValueError, match="auto, side, below, or group"):
        ChatInput("inquiry", actions_layout="above")


def test_chat_inputs_attach_files_when_asked():
    from sifti.mantine import ChatInput, chat_input_ids

    ids = chat_input_ids("inquiry")
    area = ChatInput("inquiry", attach=True, accept="image/*,.pdf")
    (upload,) = pieces(area, "Upload")
    assert upload.id == ids.upload and upload.accept == "image/*,.pdf"
    assert upload.multiple is True
    (hint,) = pieces(area, "Tooltip")  # the paperclip's hover hint
    assert hint.label == "Attach files"
    (store,) = pieces(area, "Store")
    assert store.id == ids.files and store.data == []
    tray = [
        part for part in pieces(area, "Div") if getattr(part, "id", None) == ids.tray
    ]
    assert tray and tray[0].children == []


def test_chat_input_ids_and_clicked_actions():
    from sifti.mantine import chat_input_ids, clicked_action

    ids = chat_input_ids("询问")
    assert ids.text["input"].isascii()  # encoded, as next_id does
    assert set(ids.actions()) == {"type", "input", "action"}  # action: ALL

    def fired(action, clicks):
        component = {
            "type": "sifti-chat-action",
            "input": ids.key,
            "action": action,
        }
        return [{"prop_id": json.dumps(component) + ".n_clicks", "value": clicks}]

    assert clicked_action("询问", triggered=fired("discuss", 1)) == "discuss"
    assert clicked_action("询问", triggered=fired("discuss", 0)) is None  # drawn
    assert clicked_action("other", triggered=fired("discuss", 1)) is None


def data_url(data, kind="application/octet-stream"):
    """Contents as dcc.Upload delivers them."""
    import base64

    return f"data:{kind};base64," + base64.b64encode(data).decode("ascii")


def with_store(test):
    """Run a test with attachments stored in a temporary folder."""
    import functools
    import tempfile

    from sifti import attachments
    from sifti.attachments import FolderStore

    @functools.wraps(test)
    def run():
        with tempfile.TemporaryDirectory() as folder:
            attachments._settings.scope = None
            attachments.configure_attachments(
                store=FolderStore(folder),
                secret_key="test-key",
                max_size=1000,
            )
            test()

    return run


@with_store
def test_attachments_add_replace_and_remove():
    from sifti.attachments import AttachmentError, attachment_bytes
    from sifti.mantine import attachment_tray, updated_attachments

    files = updated_attachments(
        [],
        contents=[data_url(b"A", "image/png"), data_url(b"%PDF", "application/pdf")],
        filenames=["a.png", "b.pdf"],
    )
    assert [file["name"] for file in files] == ["a.png", "b.pdf"]
    assert all("content" not in file and file["sig"] for file in files)
    assert [file["type"] for file in files] == ["image/png", "application/pdf"]
    replaced = updated_attachments(
        files,
        contents=data_url(b"A2", "image/png"),
        filenames="a.png",
    )
    assert [file["name"] for file in replaced] == ["b.pdf", "a.png"]
    assert attachment_bytes(replaced[1]) == b"A2"  # the newer upload of that name
    with pytest.raises(AttachmentError):
        attachment_bytes(files[0])  # the file it replaced is gone
    remaining = updated_attachments(replaced, removed="b.pdf")
    assert [file["name"] for file in remaining] == ["a.png"]
    with pytest.raises(AttachmentError, match="no longer stored"):
        attachment_bytes(replaced[0])  # removed from the tray, never sent: deleted
    chips = attachment_tray("inquiry", replaced)
    assert [chip.children for chip in chips] == ["b.pdf", "a.png"]
    remove = chips[0].rightSection
    assert remove.id == {
        "type": "sifti-chat-file-remove",
        "input": "inquiry",
        "name": "b.pdf",
    }


@with_store
def test_files_too_large_say_so_and_sent_messages_show_theirs():
    from sifti.mantine import (
        ChatEntry,
        attachment_cards,
        attachment_tray,
        updated_attachments,
    )

    files = updated_attachments(
        [],
        contents=[data_url(b"x" * 2000), data_url(b"%PDF", "application/pdf")],
        filenames=["huge.bin", "b.pdf"],
    )
    too_large, fine = files
    assert too_large == {"name": "huge.bin", "error": "too_large", "limit": 1000}
    chips = attachment_tray("inquiry", files)
    assert chips[0].color == "red" and "huge.bin is too large" in chips[0].children
    assert "the limit is 1 KB" in chips[0].children
    cards = attachment_cards(files)
    assert len(cards) == 1  # the one attached; the error isn't shown as sent
    texts = [piece.children for piece in pieces(cards[0], "Text")]
    assert texts == ["b.pdf", "4 B · application/pdf"]
    shown = {**fine, "preview": "data:image/png;base64,AAAA", "type": "image/png"}
    (card,) = attachment_cards([shown])
    (thumbnail,) = pieces(card, "Img")
    assert thumbnail.src == shown["preview"]
    entry = ChatEntry("See attached.", attachments=[fine])
    assert len(pieces(entry, "Paper")) >= 1 and "b.pdf" in [
        piece.children for piece in pieces(entry, "Text")
    ]


def test_sifti_manages_every_chat_inputs_attachments():
    """Registered at import: one callback writing both the files and the
    tray, for every chat input (checked from sifti's own record: Dash moves
    registered callbacks into the first app that sets itself up)."""
    from sifti import mantine

    assert mantine._attachments_callback is not None
    assert {output.component_id["type"] for output in mantine.ATTACHMENT_OUTPUTS} == {
        "sifti-chat-files",
        "sifti-chat-tray",
    }


def test_panels_float_with_affix():
    from sifti.dash import Panel

    floating = Panel(["chat"], id="chat-panel", affix=True)
    assert type(floating).__name__ == "Affix"
    assert floating.position == {"bottom": 20, "left": 20}
    (popover,) = pieces(floating, "Popover")
    assert popover.keepMounted is True and popover.opened is True  # survives closing
    assert popover.closeOnClickOutside is False and popover.closeOnEscape is True
    (button,) = pieces(floating, "Button")
    assert button.children == "Show/Hide"
    (dropdown,) = pieces(floating, "PopoverDropdown")
    assert dropdown.children.id == "chat-panel"  # the panel itself, inside
    assert "sifti-panel" in dropdown.children.className.split()


def test_affix_options_reach_the_button_and_popover():
    from sifti.dash import Panel

    floating = Panel(
        ["chat"],
        affix={
            "label": "Chat",
            "icon": "tabler:messages",
            "color": "#123456",
            "opened": False,
            "position": {"bottom": 16, "right": 16},
            "side": "left",
            "w": 520,
            "id": "chat-popover",
        },
    )
    (popover,) = pieces(floating, "Popover")
    assert (popover.opened, popover.position, popover.width, popover.id) == (
        False,
        "left",
        520,
        "chat-popover",
    )
    (button,) = pieces(floating, "Button")
    assert button.children == "Chat" and button.color == "#123456"
    assert button.leftSection.icon == "tabler:messages"
    assert floating.position == {"bottom": 16, "right": 16}
    with pytest.raises(TypeError, match="unknown affix options: lable"):
        Panel(["chat"], affix={"lable": "Chat"})


def test_every_panel_builder_takes_affix():
    from sifti.mantine import ChatInput

    floating = ChatInput("inquiry", affix={"label": "Chat"})
    assert type(floating).__name__ == "Affix"
    assert pieces(floating, "Textarea")  # the whole input, inside


def test_progress_states_render_as_timeline_rows_and_a_percent():
    from datetime import datetime, timedelta

    from sifti.mantine import progress_items
    from sifti.progress import ProgressState, Step

    start = datetime(2026, 11, 2, 9, 0, 0)
    state = ProgressState(
        steps=(
            Step("Loading 12,345 documents", start, start + timedelta(seconds=2.5)),
            Step("Clustering 9,876 points", start + timedelta(seconds=2.5)),
        ),
        fraction=0.42,
        finished=False,
    )
    items, active, percent = progress_items(state)
    assert (active, percent) == (0, 42)  # the line colored through step 0
    first, running = items
    (first_bullet, first_body), (running_bullet, running_body) = (
        first.children,
        running.children,
    )
    message, when = first_body.children
    assert message.children == "Loading 12,345 documents"
    assert when.children == "[09:00:00; 2.50 s]"
    assert type(first_bullet.children).__name__ == "DashIconify"  # a check
    assert type(running_bullet.children).__name__ == "Loader"  # still running
    assert running_body.children[1].children == "[09:00:02]"
    # The line from an ended step is colored (sifti.css), the running one's not.
    assert "sifti-progress-step-ended" in first.className
    assert "ended" not in running.className
    # Plain rows: no Mantine Timeline items, no ids, no components in props
    # (dmc 3's Timeline crashed when progress replaced them quickly).
    assert not any(
        getattr(piece, "id", None) for row in items for piece in pieces(row, "Div")
    )
    finished = ProgressState(state.steps[:1], 1.0, True)
    assert progress_items(finished)[1:] == (0, 100)


def test_progress_panels_and_their_outputs_share_ids():
    from sifti.mantine import ProgressPanel, progress_ids, progress_outputs

    ids = progress_ids("analysis")
    panel = ProgressPanel("analysis", title="Progress / Log", log_height=400)
    (bar,) = pieces(panel, "Progress")
    (timeline,) = [
        div for div in pieces(panel, "Div") if getattr(div, "id", None) == ids.timeline
    ]
    assert bar.id == ids.bar and not pieces(panel, "Timeline")
    assert "sifti-progress-timeline" in timeline.className
    assert pieces(panel, "ScrollArea")[0].h == 400
    targets = [
        (output.component_id, output.component_property)
        for output in progress_outputs("analysis")
    ]
    assert targets == [
        (ids.timeline, "children"),
        (ids.timeline, "data-active"),
        (ids.bar, "value"),
    ]
    # Kept: nothing set (running= can't leave a property as it is when the
    # run ends; no_update there was written into the page and crashed it).
    from sifti.mantine import progress_running

    assert progress_running("analysis") == []
    # Cleared as each run starts and as it ends, for a panel hidden between.
    resets = [
        (output.component_id, output.component_property, starting, after)
        for output, starting, after in progress_running("analysis", after="clear")
    ]
    assert resets == [
        (ids.timeline, "children", [], []),
        (ids.timeline, "data-active", -1, -1),
        (ids.bar, "value", 0, 0),
    ]
    with pytest.raises(ValueError):
        progress_running("analysis", after="hide")


def test_progress_logs_report_through_set_progress():
    from sifti.mantine import progress_log

    calls = []
    log = progress_log(calls.append)
    log.step("Loading 12,345 documents", 0.1)
    log.finish("Done")
    items, active, percent = calls[-1]
    assert len(items) == 2 and (active, percent) == (1, 100)


# --------------------------------------------------------- streaming replies


def test_pending_entries_show_a_loader_and_name_their_parts():
    from sifti.mantine import ChatEntry, chat_part_id

    reply_id = {"type": "reply", "index": 3}
    card = ChatEntry("", id=reply_id, pending=True)
    (indicator,) = [d for d in pieces(card, "Div") if getattr(d, "id", None)]
    assert indicator.id == {"type": "reply", "index": 3, "part": "pending"}
    assert indicator.hidden is False and pieces(indicator, "Loader")
    (text,) = [m for m in pieces(card, "Markdown") if "thinking" not in str(m.id)]
    assert text.id == chat_part_id(reply_id, "text")
    settled = ChatEntry("Done.", id="answer")  # not pending: hidden, but there
    (indicator,) = [d for d in pieces(settled, "Div") if getattr(d, "id", None)]
    assert indicator.hidden is True and indicator.id == "answer-pending"
    plain = ChatEntry("Plain.")  # no id, not pending: no indicator at all
    assert not [d for d in pieces(plain, "Div") if getattr(d, "id", None)]


def stream_into(chunks, interval, moments):
    """stream_reply with recorded updates and a clock moving through moments."""
    import time

    from sifti.mantine import stream_reply

    updates = []
    clock = iter(moments)
    original = time.monotonic
    time.monotonic = lambda: next(clock)
    try:
        reply = stream_reply(
            "answer",
            chunks,
            interval=interval,
            set_props=lambda target, props: updates.append((target, props)),
        )
    finally:
        time.monotonic = original
    return reply, updates


def test_replies_stream_in_throttled_and_end_whole():
    events = [
        ("text", "The dam "),
        ("text", "was shelled "),
        ("text", "on Tuesday."),
        ("done", {"finish_reason": "stop", "usage": {"completion_tokens": 9}}),
    ]
    reply, updates = stream_into(events, interval=1.0, moments=[0.0, 0.2, 0.4])
    assert reply.text == "The dam was shelled on Tuesday."
    assert reply.details["usage"]["completion_tokens"] == 9
    assert updates == [
        ("answer-pending", {"hidden": True}),  # the first text arrived
        ("answer-text", {"children": "The dam "}),  # the first update
        ("answer-text", {"children": "The dam was shelled on Tuesday."}),  # the end
    ]  # the middle piece came too soon after the first: carried by the last


def test_plain_strings_stream_too_and_empty_replies_settle():
    reply, updates = stream_into(["a", "b"], interval=0.0, moments=[0.0, 1.0])
    assert reply.text == "ab" and reply.details is None
    assert updates[-1] == ("answer-text", {"children": "ab"})
    reply, updates = stream_into([("done", {})], interval=0.0, moments=[])
    assert reply.text == "" and updates == [("answer-pending", {"hidden": True})]


# ------------------------------------------------------ grouped chat actions


def test_grouped_actions_join_as_alternatives_keeping_ids_and_primary():
    from sifti.mantine import ChatAction, ChatInput, chat_input_ids

    actions = [
        ChatAction("discuss", "Discuss", icon="tabler:messages", primary=True),
        ChatAction("propose", "Propose", color="teal", variant="light"),
        ChatAction("revise", "Revise", variant="outline"),
        ChatAction("stop", None, icon="tabler:player-stop", color="red"),
    ]
    panel = ChatInput("inquiry", actions, actions_layout="group", attach=True)
    (group,) = pieces(panel, "ButtonGroup")
    buttons = pieces(group, "Button")
    ids = chat_input_ids("inquiry")
    assert [button.id for button in buttons] == [
        ids.action(key) for key in ("discuss", "propose", "revise", "stop")
    ]  # every action, in order, each with its own id
    assert [button.variant for button in buttons][1:3] == ["light", "outline"]
    assert buttons[1].color == "teal" and buttons[3].color == "red"
    assert "sifti-chat-primary" in buttons[0].className  # Ctrl+Enter's target
    assert not pieces(group, "ActionIcon")  # icon-only joins as a Button
    assert not pieces(group, "Upload")  # the paperclip stays outside the group
    assert pieces(panel, "Upload")


# ------------------------------------------------- action alignment and fill


def test_actions_sit_where_asked_with_the_paperclip_at_the_left():
    from sifti.mantine import ChatAction, ChatInput

    actions = [ChatAction("a", "A"), ChatAction("b", "B"), ChatAction("c", "C")]
    for layout in ("below", "group"):
        for where, expected in (
            ("start", "flex-start"),
            ("center", "center"),
            ("end", "flex-end"),
        ):
            panel = ChatInput(
                "inquiry",
                actions,
                actions_layout=layout,
                actions_justify=where,
                attach=True,
            )
            rows = [
                group
                for group in pieces(panel, "Group")
                if getattr(group, "wrap", None) == "nowrap" and pieces(group, "Upload")
            ]
            (row,) = rows  # the paperclip, then the actions
            paperclip, actions_row = row.children
            assert type(paperclip).__name__ == "Upload"
            assert actions_row.justify == expected, (layout, where)
    plain = ChatInput("inquiry", actions, actions_layout="below")
    justified = [
        group.justify
        for group in pieces(plain, "Group")
        if getattr(group, "justify", None)
    ]
    assert justified == ["flex-end"]  # the default, as before
    with pytest.raises(ValueError, match="start, center, or end"):
        ChatInput("inquiry", actions_justify="left")


def test_histories_can_fill_the_remaining_height():
    from pathlib import Path

    import sifti
    from sifti.mantine import ChatHistory

    panel = ChatHistory("chat", h="fill", className="mine")
    assert "sifti-chat-fill" in panel.className and "mine" in panel.className
    (listing,) = [d for d in pieces(panel, "Div") if getattr(d, "id", None) == "chat"]
    assert "maxHeight" not in listing.style  # it grows; the stylesheet scrolls it
    css = (Path(sifti.__file__).parent / "sifti.css").read_text()
    for selector in (
        ".sifti-chat-fill {",
        ".sifti-chat-fill > div:last-child {",
        ".sifti-chat-fill .sifti-chat-history {",
    ):
        assert selector in css
    fixed = ChatHistory("chat", h=400)
    (listing,) = [d for d in pieces(fixed, "Div") if getattr(d, "id", None) == "chat"]
    assert listing.style["maxHeight"] and "sifti-chat-fill" not in fixed.className


# ---------------------------------------------------- times, footers, events


def test_entries_show_styleable_localized_times():
    from datetime import date, datetime

    from sifti.mantine import ChatEntry, chat_time

    moment = datetime(2026, 11, 4, 9, 5)
    entry = ChatEntry("Hi", time=moment)
    (stamp,) = [p for p in pieces(entry, "Time")]
    assert stamp.className == "sifti-chat-time" and stamp.children == "09:05"
    assert stamp.dateTime == "2026-11-04T09:05:00"  # exact, for machines
    assert stamp.title == "2026-11-04 09:05"  # the full date and time on hover
    assert chat_time(moment, "date").children == "2026-11-04"
    assert chat_time(moment, "%b %d").children == "Nov 04"
    assert chat_time(moment, lambda when: "just now").children == "just now"
    assert chat_time("2026-11-04T09:05:00").children == "09:05"  # ISO text
    assert chat_time(date(2026, 11, 4)).children == "2026-11-04"  # no time to show
    with pytest.raises(ValueError, match="time_format is"):
        chat_time(moment, "sometime")


def test_footers_can_reach_the_edges_and_entries_can_be_events():
    from sifti.mantine import ChatEntry

    card = "approved card"
    bleed = ChatEntry("Done.", footer=card, footer_bleed=True)
    footer = bleed.children[-1]
    assert footer.children == card and footer.className == "sifti-chat-footer"
    assert all(getattr(footer, side, None) is None for side in ("px", "pb", "pt"))
    padded = ChatEntry("Done.", footer=card).children[-1]
    assert (padded.px, padded.pb) == (10, 6)
    event = ChatEntry(footer=card, footer_bleed=True)  # no content: an event
    kinds = [getattr(child, "className", "") for child in event.children]
    assert kinds == ["sifti-chat-header", "sifti-chat-footer"]
    assert not [c for c in kinds if "sifti-chat-body" in c]  # no empty block
    awaiting = ChatEntry("", id="reply", pending=True)  # still a body to stream into
    classes = [getattr(child, "className", "") for child in awaiting.children]
    assert any("sifti-chat-body" in each for each in classes)


# ---------------------------------------------------------------- thinking


def test_entries_show_reasoning_in_a_closed_section_above_the_reply():
    from sifti.mantine import ChatEntry

    entry = ChatEntry("It's 4.", thinking="Two and two.", thinking_seconds=12)
    (section,) = pieces(entry, "Details")
    assert section.className == "sifti-chat-thinking"
    assert section.open is False and section.hidden is False  # closed, there
    (label,) = pieces(section, "Summary")
    assert label.children == "Thought for 12 s"
    (text,) = pieces(section, "Markdown")
    assert text.children == "Two and two."
    opened = pieces(ChatEntry("x", thinking="y", thinking_open=True), "Details")[0]
    assert opened.open is True
    unknown = pieces(ChatEntry("x", thinking="y"), "Details")[0]
    assert pieces(unknown, "Summary")[0].children == "Thinking"  # no duration
    assert not pieces(ChatEntry("No reasoning here."), "Details")


def test_streamable_entries_hold_a_hidden_section_ready_to_fill():
    from sifti.mantine import ChatEntry, chat_part_id

    (section,) = pieces(ChatEntry("", id="answer", pending=True), "Details")
    assert section.hidden is True
    assert section.id == chat_part_id("answer", "thinking")
    assert pieces(section, "Summary")[0].id == "answer-thinking-label"
    assert pieces(section, "Markdown")[0].id == "answer-thinking-text"


def test_reasoning_streams_in_then_says_how_long_it_took():
    events = [
        ("thinking", "Two and "),
        ("thinking", "two."),
        ("text", "It's "),
        ("text", "4."),
        ("done", {"finish_reason": "stop"}),
    ]
    # A clock read at each piece, and when reasoning ends (13 s in).
    reply, updates = stream_into(events, interval=0.0, moments=[0, 1, 13, 14, 15])
    assert reply.text == "It's 4." and reply.thinking == "Two and two."
    assert updates == [
        ("answer-pending", {"hidden": True}),
        ("answer-thinking", {"hidden": False}),
        ("answer-thinking-label", {"children": "Thinking…"}),
        ("answer-thinking-text", {"children": "Two and "}),
        ("answer-thinking-text", {"children": "Two and two."}),
        ("answer-thinking-label", {"children": "Thought for 14 s"}),  # 14 - 0
        ("answer-text", {"children": "It's "}),
        ("answer-text", {"children": "It's 4."}),
    ]


def test_reasoning_without_a_reply_still_gets_its_last_label():
    events = [("thinking", "Hmm."), ("done", {"finish_reason": "length"})]
    reply, updates = stream_into(events, interval=0.0, moments=[0, 3])
    assert reply.text == "" and reply.thinking == "Hmm."
    assert updates[-1] == ("answer-thinking-label", {"children": "Thought for 3 s"})


def test_streams_without_reasoning_never_show_the_section():
    reply, updates = stream_into(["Plain", " reply."], interval=0.0, moments=[0, 1])
    assert reply.thinking == ""
    assert not [target for target, _ in updates if "thinking" in str(target)]


def test_a_step_that_ends_shows_its_check_and_duration_at_once():
    """The rows are plain, so they redraw as they change: no keys by run and
    step, as dmc.Timeline's items needed (and dmc 3 crashed on)."""
    from sifti.mantine import progress_items
    from sifti.progress import ProgressLog

    def bullets(log):
        items, _, _ = progress_items(log.state)
        return [type(row.children[0].children).__name__ for row in items]

    log = ProgressLog()
    log.step("Retrieving claim texts.")
    log.step("Scoring 2,000 pairs")
    assert bullets(log) == ["DashIconify", "Loader"]
    log.step("Coloring nodes")
    assert bullets(log) == ["DashIconify", "DashIconify", "Loader"]
    rerun = ProgressLog()  # a rerun's rows are its own
    rerun.step("Retrieving claim texts.")
    assert bullets(rerun) == ["Loader"]
