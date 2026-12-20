"""Chat: entries (messages, with reasoning, attachments, and footers), the
history holding them, the input (text, actions, attachments), and streaming
replies into an entry. Re-exported by sifti.mantine; needs the mantine extra.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ._optional import require
from .theme import Theme, current_theme, mix
from .users import CURRENT, current_user

dmc = require("dash_mantine_components", extra="mantine")


def _icon(*args: Any, **kwargs: Any) -> Any:
    """sifti.mantine's Icon, imported when drawn (sifti.mantine imports this
    module, so not at load)."""
    from .mantine import Icon

    return Icon(*args, **kwargs)


# ------------------------------------------------------------------- chat


# How quiet a speaker's header tint is: the theme's usual readable fill of
# their color, moved this far toward the page background. Always more
# readable than the fill (lighter on light pages, deeper on dark ones), and
# always half the color, whatever the theme; a contrast target instead
# would push dark themes' tints almost to black.
CHAT_TINT_SOFTEN = 0.5


def chat_tint(color: str, theme: Theme | None = None) -> str:
    """A speaker's header band: their color as a quiet fill the page's own
    text reads well on (CHAT_TINT_SOFTEN)."""
    active = current_theme(theme)
    return mix(active.text_fill(color), active.app.background, CHAT_TINT_SOFTEN)


@dataclass(frozen=True)
class ChatSpeaker:
    """How one participant in a chat looks, defined once and passed to each
    of their entries: name, avatar image (initials when there's none), color
    (their header's tint and name; default: the theme's text color), side
    ("left" or "right"), and an optional subtitle (a model name, a role)."""

    name: str | None = None
    image: str | None = None
    color: str | None = None
    align: str = "left"
    subtitle: str | None = None


def user_speaker(
    user: Any = CURRENT,
    *,
    color: str | None = None,
    align: str = "right",
    subtitle: str | None = None,
) -> ChatSpeaker:
    """The person's ChatSpeaker, from a User (sifti.users; default: the
    current one): their name and avatar image, on the right by default, as
    chats show the person. With no user: "You", translated. color: the
    app's color for the person (sifti picks none)."""
    from .i18n import tr

    who = current_user() if user is CURRENT else user
    if who is None:
        return ChatSpeaker(name=tr("You"), color=color, align=align, subtitle=subtitle)
    return ChatSpeaker(
        name=who.name,
        image=who.image,
        color=color,
        align=align,
        subtitle=subtitle,
    )


def ChatEntry(
    content: Any = None,
    *,
    speaker: ChatSpeaker | None = None,
    subtitle: str | None = None,
    actions: Sequence[Any] | None = None,
    time: Any = None,
    time_format: Any = "time",
    thinking: str | None = None,
    thinking_seconds: float | None = None,
    thinking_open: bool = False,
    math: bool | None = None,
    escape_currency: bool | None = None,
    footer: Any = None,
    footer_bleed: bool = False,
    attachments: Sequence[Mapping[str, Any]] | None = None,
    markdown: bool = True,
    w: int | str = "85%",
    id: Any = None,
    pending: bool = False,
    theme: Theme | None = None,
    **card_props: Any,
) -> Any:
    """One message: a compact card with a header (the speaker's avatar,
    name, and subtitle on a tint of their color) over the message.

    content: Markdown text (markdown=False: shown as written), or components;
    with none, the entry has no body: its title bar and footer only (for
    events like "You approved post_summary", told by a footer card).
    subtitle: this entry's own, else the speaker's.
    actions: components at the header's right end (a copy button, ...).
    time: when (a datetime, date, or ISO text), at the header's right, with
    the class sifti-chat-time and the full date and time on hover.
    time_format: "time" (hour and minute), "datetime", or "date", in the
    user's locale; or a strftime pattern; or a function of the datetime.
    thinking: a model's reasoning, in a section above the message, closed
    until opened (thinking_open=True: open), labeled "Thought for 12 s" with
    thinking_seconds, else "Thinking". A pending entry with an id has the
    section hidden, ready for stream_reply to fill.
    math: render LaTeX in the message and its reasoning ($...$ inline,
    $$...$$ displayed). escape_currency: escape a "$" before a digit first,
    so amounts of money aren't read as math. None for either: the app's
    default (sifti.dash.configure_markdown); both off unless set.
    footer: components below the message (sources, feedback, ...).
    footer_bleed: the footer reaches the card's edges and corners, with no
    padding around it (it keeps any padding of its own), for tinted footers.
    attachments: what was sent with the message (attachment records, as the
    chat input's files hold them), as small cards below it: name, size,
    type, and a thumbnail for images. Display only.
    w: the card's widest (CSS, or pixels); it sits on the speaker's side.
    id: the card's; with text content, its text and pending indicator get ids
    of their own (chat_part_id), for stream_reply to update.
    pending: a small loader where the message will appear (a reply on its
    way), hidden when its first text arrives.
    Other keyword arguments reach the card (dmc.Card).

    Arguments: speaker: who's speaking (a ChatSpeaker: name, avatar, color, side);
    thinking_seconds: how long the model thought, for its label ("Thought for 12 s");
    thinking_open: the reasoning section starts open; markdown: content is Markdown
    (False: shown as written); card_props: more props for the message's card.
    """
    from dash import html

    from .dash import Markdown

    who = speaker or ChatSpeaker()
    active = current_theme(theme)
    app = active.app
    color = who.color or app.text
    shown_subtitle = subtitle or who.subtitle
    if who.align not in ("left", "right"):
        raise ValueError(f"a speaker's align is left or right; got {who.align!r}")

    identity: list[Any] = [
        dmc.Avatar(
            src=who.image,
            name=who.name,
            color=color,
            radius="sm" if who.image else "xl",  # initials in a circle
            size=22,
        ),
    ]
    # The page's own text colors on the speaker's tint: the color sits behind
    # the words, in the band and the avatar, rather than competing with them.
    if who.name:
        identity.append(dmc.Text(who.name, fw=700, size="sm", c=app.text))
    if shown_subtitle:
        identity.append(dmc.Text(shown_subtitle, size="xs", c=app.muted_text))
    ending = list(actions or [])
    if time is not None:
        ending.insert(0, chat_time(time, time_format, theme=active))
    header = dmc.Group(
        [
            dmc.Group(identity, gap=6, wrap="nowrap"),
            dmc.Group(ending, gap=6, wrap="nowrap"),
        ],
        justify="space-between",
        wrap="nowrap",
        gap="xs",
    )
    if isinstance(content, str):
        # With an id, the text and the pending indicator can be updated
        # (stream_reply): each gets an id of its own.
        text_id = {"id": chat_part_id(id, "text")} if id is not None else {}
        body: Any = (
            Markdown(
                content.strip(),
                math=math,
                escape_currency=escape_currency,
                className="sifti-chat-markdown",
                **text_id,
            )
            if markdown
            else dmc.Text(
                content.strip(),
                size="sm",
                style={"whiteSpace": "pre-wrap"},  # line breaks as written
                **text_id,
            )
        )
        if pending or id is not None:
            indicator = html.Div(
                dmc.Loader(size="sm", type="dots"),
                hidden=not pending,
                **({"id": chat_part_id(id, "pending")} if id is not None else {}),
            )
            body = [indicator, body]
    else:
        body = content
    # No content (and nothing to stream into): no body block at all.
    bodiless = (content is None or content == "") and not pending and id is None
    # A waiting entry (the streaming pattern) gets the section hidden, to fill.
    streamable = id is not None and pending and isinstance(content, str)
    reasoning = (
        _thinking_section(
            thinking or "",
            thinking_seconds,
            thinking_open,
            id,
            hidden=not thinking,
            math=math,
            escape_currency=escape_currency,
        )
        if thinking or streamable
        else None
    )
    # Laid out by hand, not with Card.Section: the card has no padding and
    # clips its contents to its rounded corners, so the header band starts
    # at the very top edge and follows the corners, wherever Mantine would
    # place a section.
    children: list[Any] = [
        dmc.Box(
            header,
            className="sifti-chat-header",
            px=10,
            py=4,
            style={
                "backgroundColor": chat_tint(color, active),
                "borderBottom": f"1px solid {app.border}",
            },
        ),
    ]
    if reasoning is not None:
        children.append(dmc.Box(reasoning, px=10, pt=6))
    if not bodiless:
        children.append(
            dmc.Box(
                body,
                className="sifti-chat-body",
                px=10,
                pt=6,
                pb=6,
                fz="sm",
            ),
        )
    if attachments:
        children.append(
            dmc.Group(attachment_cards(attachments), gap=6, px=10, pb=6),
        )
    if footer is not None:
        if footer_bleed:
            # Edge to edge: the card clips it to its rounded corners.
            children.append(dmc.Box(footer, className="sifti-chat-footer"))
        else:
            # Below a body, its spacing already separates them; directly
            # under the header, the footer needs its own.
            top = 6 if bodiless and not attachments else 0
            children.append(
                dmc.Box(footer, px=10, pt=top, pb=6, className="sifti-chat-footer"),
            )
    # The card sits on its speaker's side: the free margin on the other.
    side = {"marginLeft": "auto"} if who.align == "right" else {"marginRight": "auto"}
    props: dict[str, Any] = {
        "padding": 0,
        "radius": "md",
        "withBorder": True,
        "shadow": "xs",
        "maw": w,
        "className": "sifti-chat-entry",
        **card_props,
        "style": {
            **side,
            # Clip to the rounded corners, and never shrink: in a scrolling
            # flex column, a clipping item would otherwise be squeezed
            # (cutting its content off) instead of the list scrolling.
            "overflow": "hidden",
            "flexShrink": 0,
            **card_props.get("style", {}),
        },
    }
    if id is not None:
        props["id"] = id
    return dmc.Card(children, **props)


def chat_time(
    moment: Any,
    time_format: Any = "time",
    *,
    theme: Theme | None = None,
) -> Any:
    """A chat entry's time: an HTML <time> with the class sifti-chat-time,
    its text formatted as time_format says ("time", "datetime", "date", a
    strftime pattern, or a function), the full date and time on hover, and
    the exact moment in its datetime attribute."""
    from datetime import date, datetime

    from dash import html

    from .i18n import format_date

    if isinstance(moment, str):
        moment = datetime.fromisoformat(moment)
    if not isinstance(moment, (date, datetime)):
        raise TypeError(f"time is a datetime, date, or ISO text; got {moment!r}")
    is_datetime = isinstance(moment, datetime)
    if callable(time_format):
        shown = str(time_format(moment))
    elif time_format == "time":
        shown = f"{moment:%H:%M}" if is_datetime else format_date(moment)
    elif time_format == "datetime":
        shown = format_date(moment, time=is_datetime)
    elif time_format == "date":
        shown = format_date(moment)
    elif isinstance(time_format, str) and "%" in time_format:
        shown = moment.strftime(time_format)
    else:
        raise ValueError(
            "time_format is time, datetime, date, a strftime pattern, or a "
            f"function; got {time_format!r}",
        )
    app = current_theme(theme).app
    return html.Time(
        shown,
        dateTime=moment.isoformat(),
        title=format_date(moment, time=is_datetime),
        className="sifti-chat-time",
        style={"fontSize": "12px", "color": app.muted_text, "whiteSpace": "nowrap"},
    )


def chat_part_id(entry_id: Any, part: str) -> Any:
    """The id of a part ("text" or "pending") of the ChatEntry with
    `entry_id`: the entry's id with a part added ({..., "part": "text"}), or
    for a string id, "<id>-text"."""
    if isinstance(entry_id, Mapping):
        return {**entry_id, "part": part}
    return f"{entry_id}-{part}"


@dataclass(frozen=True)
class StreamedReply:
    """A streamed reply: its whole text, the stream's closing details
    (a ("done", details) event: finish reason, token usage), if it sent any, and
    a thinking model's reasoning, if it sent any."""

    text: str
    details: Mapping[str, Any] | None = None
    thinking: str = ""


def stream_reply(
    entry_id: Any,
    chunks: Any,
    *,
    interval: float = 0.25,
    escape_currency: bool | None = None,
    set_props: Any = None,
) -> StreamedReply:
    """Show a reply in the ChatEntry with `entry_id` as it arrives, from a
    background callback: the text so far, as Markdown, at most every
    `interval` seconds (each update is a round trip to the browser), and the
    whole text at the end. The entry's pending indicator is hidden when the
    first text arrives (or at the end, for an empty reply).

    chunks: text pieces, as strings or ("text", piece) events; a
    ("done", details) event's details are kept. With a Stop action
    (cancel=[...] on the callback), the text shown so far stays.
    set_props: None for dash.set_props (replaceable, for tests).
    """
    import time

    if set_props is None:
        from dash import set_props
    from .dash import escape_currency as escaped_money
    from .dash import markdown_default
    from .i18n import tr

    # Money escaped in what's sent, never in what's compared or returned.
    if markdown_default("escape_currency", escape_currency):
        show = escaped_money
    else:
        show = str
    text_id = chat_part_id(entry_id, "text")
    pending_id = chat_part_id(entry_id, "pending")
    pieces: list[str] = []
    thoughts: list[str] = []
    details: Mapping[str, Any] | None = None
    shown = shown_thinking = ""
    last_sent = last_thought = float("-inf")
    waiting = True  # the pending indicator still shows
    thinking_since: float | None = None  # when reasoning began, until it ends
    for chunk in chunks:
        kind, value = _chunk(chunk)
        if kind == "done":
            details = value
            continue
        if kind not in ("text", "thinking") or not value:
            continue
        if waiting:
            set_props(pending_id, {"hidden": True})
            waiting = False
        moment = time.monotonic()
        if kind == "thinking":
            thoughts.append(value)
            if thinking_since is None and not pieces:
                thinking_since = moment
                set_props(chat_part_id(entry_id, "thinking"), {"hidden": False})
                set_props(
                    chat_part_id(entry_id, "thinking-label"),
                    {"children": tr("Thinking…")},
                )
            if moment - last_thought >= interval:
                shown_thinking = "".join(thoughts)
                set_props(
                    chat_part_id(entry_id, "thinking-text"),
                    {"children": show(shown_thinking)},
                )
                last_thought = moment
            continue
        if thinking_since is not None:  # the reply has begun: reasoning's done
            _finish_thinking(
                set_props,
                entry_id,
                thoughts,
                shown_thinking,
                thinking_since,
                show,
            )
            shown_thinking, thinking_since = "".join(thoughts), None
        pieces.append(value)
        if moment - last_sent >= interval:
            shown = "".join(pieces)
            set_props(text_id, {"children": show(shown)})
            last_sent = moment
    text = "".join(pieces)
    if waiting:
        set_props(pending_id, {"hidden": True})  # an empty reply: nothing to wait for
    if thinking_since is not None:  # reasoning, then no reply
        _finish_thinking(
            set_props,
            entry_id,
            thoughts,
            shown_thinking,
            thinking_since,
            show,
        )
    if text != shown:
        set_props(text_id, {"children": show(text)})  # the whole reply, at the end
    return StreamedReply(text, details, "".join(thoughts))


def _finish_thinking(
    set_props: Any,
    entry_id: Any,
    thoughts: list[str],
    shown: str,
    since: float,
    show: Any = str,
) -> None:
    """Reasoning's done: all of it shown, and how long it took."""
    import time

    whole = "".join(thoughts)
    if whole != shown:
        set_props(chat_part_id(entry_id, "thinking-text"), {"children": show(whole)})
    seconds = time.monotonic() - since
    set_props(
        chat_part_id(entry_id, "thinking-label"),
        {"children": _thinking_label(seconds)},
    )


def _thinking_label(seconds: float | None) -> str:
    """ "Thought for 12 s", or "Thinking" when how long isn't known."""
    from .i18n import format_number, tr

    if seconds is None:
        return tr("Thinking")
    return tr("Thought for {seconds} s", seconds=format_number(max(round(seconds), 1)))


def _thinking_section(
    text: str,
    seconds: float | None,
    open_: bool,
    entry_id: Any,
    *,
    hidden: bool,
    math: bool | None = None,
    escape_currency: bool | None = None,
) -> Any:
    """A model's reasoning, in HTML's own collapsible <details>: opened and
    closed in the browser, with no callback."""
    from dash import html

    from .dash import Markdown

    def part(name: str) -> dict[str, Any]:
        return {"id": chat_part_id(entry_id, name)} if entry_id is not None else {}

    return html.Details(
        [
            html.Summary(
                _thinking_label(seconds),
                className="sifti-chat-thinking-label",
                **part("thinking-label"),
            ),
            Markdown(
                text,
                math=math,
                escape_currency=escape_currency,
                className="sifti-chat-thinking-text",
                **part("thinking-text"),
            ),
        ],
        open=open_,
        hidden=hidden,
        className="sifti-chat-thinking",
        **part("thinking"),
    )


def _chunk(chunk: Any) -> tuple[str, Any]:
    """A stream's chunk as (kind, value): a string is text; events are
    (kind, value) already."""
    if isinstance(chunk, str):
        return "text", chunk
    if isinstance(chunk, tuple) and len(chunk) == 2 and isinstance(chunk[0], str):
        return chunk
    return "other", chunk


def ChatHistory(
    id: Any,
    entries: Sequence[Any] = (),
    *,
    h: int | str | None = None,
    spacing: str | int = "sm",
    autoscroll: bool | str = True,
    **panel_options: Any,
) -> Any:
    """A conversation's entries in a column, in a Panel (title, description,
    and the rest from panel_options). The id is on the list itself, so a
    callback adds to it with append_chat: Output(id, "children").
    h: a height to scroll within (the list's own scroll box), or "fill": the
    container's remaining height, scrolling within it, for layouts that pin
    the input at the bottom. The container must be a flex column with a
    height (a dmc.Stack with h="100vh", say); the history takes what the
    other children leave.

    autoscroll keeps the newest entry in view (sifti.js, served with
    sifti.css): True follows new entries while the reader is at the
    bottom, so scrolling up to reread isn't interrupted; "always" follows
    regardless; False never scrolls by itself.

    Arguments: entries: the conversation's ChatEntrys, oldest first; spacing: the space
    between entries; autoscroll: keeps the newest entry in view while the reader is at
    the bottom.
    """
    if autoscroll not in (True, False, "always"):
        raise ValueError(f"autoscroll is True, False, or 'always'; got {autoscroll!r}")
    marks = {}
    if autoscroll:
        marks["data-autoscroll"] = "always" if autoscroll == "always" else "pinned"
    from dash import html

    from .dash import Panel
    from .dash import spacing as spacing_css

    fill = h == "fill"
    listing = html.Div(
        list(entries),
        id=id,
        className="sifti-chat-history",
        style={
            "display": "flex",
            "flexDirection": "column",
            "gap": spacing_css(spacing),
            **(
                {"maxHeight": spacing_css(h), "overflowY": "auto"}
                if h and not fill
                else {}
            ),
        },
        **marks,
    )
    if fill:
        # sifti.css: the panel, its body, and the list grow into the space
        # left, and the list scrolls within it.
        given = panel_options.pop("className", None)
        panel_options["className"] = " ".join(filter(None, ["sifti-chat-fill", given]))
    return Panel(listing, **panel_options)


def append_chat(*entries: Any) -> Any:
    """A dash.Patch adding entries to a ChatHistory, for its Output(id,
    "children"): only the new entries travel, not the whole conversation."""
    from dash import Patch

    history = Patch()
    for entry in entries:
        history.append(entry)
    return history


# -------------------------------------------------------------- chat input

CHAT_TEXT = "sifti-chat-text"
CHAT_ACTION = "sifti-chat-action"
CHAT_UPLOAD = "sifti-chat-upload"
CHAT_FILES = "sifti-chat-files"
CHAT_TRAY = "sifti-chat-tray"
CHAT_FILE_REMOVE = "sifti-chat-file-remove"
# Up to two actions sit beside the text box; more go in a row beneath it.
SIDE_ACTIONS = 2


@dataclass(frozen=True)
class ChatAction:
    """One button of a chat input: its key (for callbacks), label, Iconify
    icon, color (default: the theme's), and Mantine variant. The primary
    action is the one Ctrl+Enter (⌘+Enter) presses. Without a label, it's a
    compact icon button."""

    key: str
    label: str | None = None
    icon: str | None = None
    color: str | None = None
    variant: str = "filled"
    primary: bool = False


@dataclass(frozen=True)
class ChatInputIds:
    """A chat input's ids, from its name: the text box (value), its files
    (a store: data, a list of {name, content}), the upload, the tray of
    attached files, and each action (n_clicks)."""

    text: dict[str, str]
    files: dict[str, str]
    upload: dict[str, str]
    tray: dict[str, str]
    key: str

    def action(self, key: str) -> dict[str, str]:
        return {"type": CHAT_ACTION, "input": self.key, "action": key}

    def actions(self) -> dict[str, Any]:
        """Every action's id, for one callback handling them all."""
        from dash import ALL

        return {"type": CHAT_ACTION, "input": self.key, "action": ALL}


def chat_input_ids(name: str) -> ChatInputIds:
    """The ids of ChatInput(name, ...), for callbacks."""
    from .ids import id_values_safe

    key = id_values_safe({"input": name})["input"]  # non-ASCII encoded
    return ChatInputIds(
        text={"type": CHAT_TEXT, "input": key},
        files={"type": CHAT_FILES, "input": key},
        upload={"type": CHAT_UPLOAD, "input": key},
        tray={"type": CHAT_TRAY, "input": key},
        key=key,
    )


def ChatInput(
    name: str,
    actions: Sequence[ChatAction] | None = None,
    *,
    placeholder: str | None = None,
    value: str | None = None,
    min_rows: int = 2,
    max_rows: int = 10,
    size: str = "md",
    actions_layout: str = "auto",
    actions_justify: str = "end",
    action_width: int | str = 180,
    attach: bool = False,
    accept: str | None = None,
    max_size: int = 10_000_000,
    theme: Theme | None = None,
    **panel_options: Any,
) -> Any:
    """Where a user writes to an AI agent: a growing text box and its
    actions, in a Panel (panel_options).

    actions: ChatAction buttons (default: one primary Send). Ctrl+Enter
    (⌘+Enter) presses the primary one; Enter adds a line.
    actions_layout: "side" (a column beside the text box), "below" (a row
    beneath it), "group" (joined as one button group beneath it, for actions
    that are alternatives, like Discuss, Propose, Revise), or "auto": beside
    for up to two actions, below for more. Every layout keeps each action's
    id, color, variant, and icon, and Ctrl+Enter's primary action.
    actions_justify: where the actions sit beneath the text box ("start",
    "center", or "end"), in the "below" and "group" layouts; with attach,
    the paperclip sits at the left either way.
    attach: a paperclip that attaches files (accept: their types, as
    "image/*,.pdf"; max_size: per file, in bytes), shown as removable chips
    above the text box. sifti manages them (a callback it registers): your
    send callback reads State(ids.files, "data"), a list of {name,
    content} with content as a data URL.

    Ids come from chat_input_ids(name); clicked_action(name) says which
    action fired.

    Arguments: name: the input's name, its ids' key (chat_input_ids(name)); placeholder:
    the box's hint while empty; value: the text it starts with; min_rows: the box's
    height empty, in rows; max_rows: how tall it grows before scrolling, in rows; size:
    Mantine's size for the box and buttons; action_width: with actions at the side,
    their column's width.
    """
    from dash import dcc, html

    from .dash import Panel
    from .i18n import tr

    ids = chat_input_ids(name)
    app = current_theme(theme).app
    buttons = (
        list(actions)
        if actions
        else [
            ChatAction("send", tr("Send"), icon="tabler:send", primary=True),
        ]
    )
    if actions_layout not in ("auto", "side", "below", "group"):
        raise ValueError(
            f"actions_layout is auto, side, below, or group; got {actions_layout!r}",
        )
    grouped = actions_layout == "group"
    justify_to = {"start": "flex-start", "center": "center", "end": "flex-end"}
    if actions_justify not in justify_to:
        raise ValueError(
            f"actions_justify is start, center, or end; got {actions_justify!r}",
        )
    side = actions_layout == "side" or (
        actions_layout == "auto" and len(buttons) <= SIDE_ACTIONS
    )

    def button(action: ChatAction) -> Any:
        color = action.color or app.marks
        common = {
            "id": ids.action(action.key),
            "color": color,
            "variant": action.variant,
            "n_clicks": 0,
            # Ctrl+Enter finds the primary action by this class (sifti.js).
            "className": ("sifti-chat-primary" if action.primary else None),
        }
        icon = _icon(action.icon) if action.icon else None
        if action.label is None:
            if grouped:  # ActionIcon doesn't join a ButtonGroup's borders
                return dmc.Button(icon, size="sm", px="xs", **common)
            return dmc.ActionIcon(icon, size="lg", **common)
        return dmc.Button(
            action.label,
            leftSection=icon,
            size="sm",
            fullWidth=side,
            w=action_width if side else None,
            **common,
        )

    controls = [button(action) for action in buttons]
    if grouped:
        controls = [dmc.ButtonGroup(controls)]  # the alternatives, joined
    paperclip = None
    if attach:
        # Outside any group, and at the left below: it isn't one of the actions.
        paperclip = dcc.Upload(
            # A Tooltip for the hover hint: ActionIcon takes no title.
            dmc.Tooltip(
                dmc.ActionIcon(
                    _icon("tabler:paperclip"),
                    variant="subtle",
                    color=app.muted_text,
                    size="lg",
                ),
                label=tr("Attach files"),
            ),
            id=ids.upload,
            accept=accept,
            multiple=True,
            max_size=max_size,
        )
    text_box = dmc.Textarea(
        id=ids.text,
        placeholder=placeholder if placeholder is not None else tr("Write a message…"),
        value=value,
        autosize=True,
        minRows=min_rows,
        maxRows=max_rows,
        size=size,
        style={"flex": 1, "width": "100%"},
    )
    if side:
        column = [paperclip, *controls] if paperclip is not None else controls
        body = dmc.Group(
            [text_box, dmc.Stack(column, gap=6, align="stretch")],
            align="center",
            wrap="nowrap",
            gap="sm",
        )
    else:
        # Below: the actions where actions_justify says, the paperclip (if
        # any) at the left, the actions placed within the rest of the row.
        actions_row = dmc.Group(
            controls,
            justify=justify_to[actions_justify],
            gap=6,
            style={"flex": 1},
        )
        row = (
            dmc.Group([paperclip, actions_row], wrap="nowrap", gap=6)
            if paperclip is not None
            else actions_row
        )
        body = dmc.Stack([text_box, row], gap=6)
    parts = [body]
    if attach:
        parts = [
            html.Div([], id=ids.tray, className="sifti-chat-tray"),
            body,
            dcc.Store(id=ids.files, data=[]),
        ]
    return Panel(
        html.Div(parts, className="sifti-chat-input"),
        theme=theme,
        **panel_options,
    )


def clicked_action(name: str, *, triggered: Any = None) -> str | None:
    """The key of the chat input's action that fired the callback, or None
    (another input did, or nothing was clicked)."""
    import dash

    fired = dash.ctx.triggered if triggered is None else triggered
    key = chat_input_ids(name).key
    for event in fired or []:
        raw_id = event.get("prop_id", "").rsplit(".", 1)[0]
        try:
            component = json.loads(raw_id)
        except ValueError:
            continue
        is_action = (
            isinstance(component, dict)
            and component.get("type") == CHAT_ACTION
            and component.get("input") == key
        )
        if is_action and event.get("value"):
            return component["action"]
    return None


def updated_attachments(
    files: list[dict[str, Any]] | None,
    *,
    contents: Any = None,
    filenames: Any = None,
    removed: str | None = None,
) -> list[dict[str, Any]]:
    """A chat input's files after an upload (contents and filenames, as
    dcc.Upload gives them) or a removal (a file's name).

    Uploads are stored on the server (sifti.attachments) and become signed
    records: {"id", "name", "size", "type", "sig"}, plus "preview" for
    images. A file too large, or unreadable, becomes {"name", "error", ...}
    instead, shown in the tray so the user sees why. An upload replaces a
    file of the same name; a removal drops it, deleting its stored file
    unless a sent message refers to it (mark_sent).
    """
    from . import attachments as stored

    current = [dict(file) for file in files or []]
    if removed is not None:
        for file in current:
            if file["name"] == removed and "id" in file:
                stored.discard(file)
        return [file for file in current if file["name"] != removed]
    if contents is None:
        return current
    many = isinstance(contents, (list, tuple))
    pairs = zip(
        contents if many else [contents],
        filenames if many else [filenames],
        strict=True,
    )
    for content, name in pairs:
        try:
            data, kind = stored.from_data_url(content)
            record = stored.attachment_record(data, name, media_type=kind)
        except stored.AttachmentError:
            limit = stored._settings.max_size
            too_large = len(content or "") * 3 // 4 > limit  # base64: 4 per 3
            record = (
                {"name": name, "error": "too_large", "limit": limit}
                if too_large
                else {"name": name, "error": "unreadable"}
            )
        for earlier in current:
            replaced = earlier.get("id") not in (None, record.get("id"))
            if earlier["name"] == name and replaced:
                stored.discard(earlier)  # replaced by a different file
        current = [file for file in current if file["name"] != name]
        current.append(record)
    return current


def attachment_cards(records: Sequence[Mapping[str, Any]]) -> list[Any]:
    """Attachments as small cards: a thumbnail for images (or an icon for the
    file's type), the name, and the size and type. Records that couldn't be
    attached (with an "error") are left out."""
    from dash import html

    from .attachments import format_size

    app = current_theme().app
    cards = []
    for record in records:
        if record.get("error") or "id" not in record:
            continue
        kind = str(record.get("type") or "")
        if record.get("preview"):
            picture: Any = html.Img(
                src=record["preview"],
                alt="",
                style={
                    "width": 36,
                    "height": 36,
                    "objectFit": "cover",
                    "borderRadius": 4,
                    "flexShrink": 0,
                },
            )
        else:
            picture = _icon(_type_icon(kind), width=28, color=app.muted_text)
        details = " · ".join(
            part for part in (format_size(int(record.get("size", 0))), kind) if part
        )
        cards.append(
            dmc.Paper(
                dmc.Group(
                    [
                        picture,
                        dmc.Stack(
                            [
                                dmc.Text(
                                    str(record.get("name", "")),
                                    size="xs",
                                    fw=500,
                                    truncate="end",
                                ),
                                dmc.Text(details, size="xs", c=app.muted_text),
                            ],
                            gap=0,
                            style={"minWidth": 0},
                        ),
                    ],
                    gap=8,
                    wrap="nowrap",
                ),
                withBorder=True,
                radius="sm",
                p=6,
                maw=240,
                className="sifti-attachment-card",
            ),
        )
    return cards


def _type_icon(kind: str) -> str:
    """An icon for a media type."""
    if kind.startswith("image/"):
        return "tabler:photo"
    if kind == "application/pdf":
        return "tabler:file-type-pdf"
    if kind.startswith("text/"):
        return "tabler:file-text"
    return "tabler:file"


def attachment_tray(name: str, files: Sequence[Mapping[str, Any]]) -> list[Any]:
    """The tray's chips: each file's name, with a button removing it; a file
    that couldn't be attached says why, in red."""
    from .attachments import format_size
    from .i18n import tr

    key = chat_input_ids(name).key if name else ""
    app = current_theme().app

    def label(file: Mapping[str, Any]) -> str:
        if file.get("error") == "too_large":
            return tr(
                "{name} is too large (the limit is {limit})",
                name=str(file["name"]),
                limit=format_size(int(file.get("limit", 0))),
            )
        if file.get("error"):
            return tr("{name} couldn't be attached", name=str(file["name"]))
        return str(file["name"])

    return [
        dmc.Badge(
            label(file),
            variant="light",
            color="red" if file.get("error") else app.muted_text,
            radius="sm",
            rightSection=dmc.ActionIcon(
                _icon("tabler:x", width=12),
                id={"type": CHAT_FILE_REMOVE, "input": key, "name": str(file["name"])},
                variant="transparent",
                size="xs",
                n_clicks=0,
            ),
        )
        for file in files
    ]


# The attachment callback, once registered, and its outputs. It's on sifti's
# own list (sifti.callbacks), not Dash's global one: Dash moves that list into
# the first app that sets itself up, so a second app in the process never got
# it. mount_dash (or sifti.install) adds sifti's list to every app.
_attachments_callback: Any = None
ATTACHMENT_OUTPUTS: tuple[Any, ...] = ()


def _register_attachments() -> None:
    """One callback, registered at import, managing every chat input's files:
    uploads add them, chips' buttons remove them, and the tray follows."""
    global _attachments_callback, ATTACHMENT_OUTPUTS
    import dash
    from dash import ALL, MATCH, Input, Output, State

    from .callbacks import sifti_callback

    outputs = (
        Output({"type": CHAT_FILES, "input": MATCH}, "data"),
        Output({"type": CHAT_TRAY, "input": MATCH}, "children"),
    )

    @sifti_callback(
        *outputs,
        Input({"type": CHAT_UPLOAD, "input": MATCH}, "contents"),
        Input({"type": CHAT_FILE_REMOVE, "input": MATCH, "name": ALL}, "n_clicks"),
        State({"type": CHAT_UPLOAD, "input": MATCH}, "filename"),
        State({"type": CHAT_FILES, "input": MATCH}, "data"),
        prevent_initial_call=True,
    )
    def _attachments_changed(contents, removals, filenames, files):
        triggered = dash.ctx.triggered_id
        removed = None
        if isinstance(triggered, dict) and triggered.get("type") == CHAT_FILE_REMOVE:
            if not any(removals or []):
                raise dash.exceptions.PreventUpdate  # chips drawn, not clicked
            removed = triggered["name"]
            contents = None
        updated = updated_attachments(
            files,
            contents=contents,
            filenames=filenames,
            removed=removed,
        )
        return updated, _tray_of(triggered, updated)

    def _tray_of(triggered: Any, files: list[dict[str, Any]]) -> list[Any]:
        from .ids import from_id

        key = triggered.get("input") if isinstance(triggered, dict) else ""
        return attachment_tray(from_id(key), files)

    _attachments_callback = _attachments_changed
    ATTACHMENT_OUTPUTS = outputs


try:
    _register_attachments()
except ImportError:  # sifti.mantine imported without Dash: nothing to manage
    pass
