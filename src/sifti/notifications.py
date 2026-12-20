"""Notifications: brief messages in a corner of the page, from any callback.

    from sifti.notifications import NotificationCenter, notify, success, error

    layout = [NotificationCenter(), ...]  # once (sifti.server's default has it)

    @callback(Output("saved", "children"), Input("save", "n_clicks"))
    def save(clicks):
        try:
            store(...)
        except OSError as problem:
            notify(error(str(problem), title="Not saved"))
            raise PreventUpdate
        notify(success("Saved."))
        return ...

notify uses Dash's set_props, so a callback needn't declare an output for
it, and background callbacks can notify too. Long work can show progress and
then its outcome, in the same place:

    notify(progress("Exporting 12,000 documents...", id="export"))
    ...
    notify(update("export", "Exported.", kind="success"))

Kinds set a notification's color, icon, and how long it stays: success,
info, warning, error (which stays until closed), and progress (a spinner,
staying until updated). register_kind changes them, or adds kinds, for the
whole app; any option given to one notification wins over its kind.

Built on Mantine Components' NotificationContainer (2.0 and later), which
replaced its older NotificationProvider and Notification components.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from ._optional import require

# Notifications carry icons (Dash Iconify), usually made in callbacks: the
# library must be imported before any page is served, or the browser gets no
# code to draw them (Dash sends only libraries already imported).
require("dash_iconify", extra="mantine")

# The container's id: notify sends here unless told otherwise.
NOTIFICATIONS = "sifti-notifications"


@dataclass(frozen=True)
class NotificationKind:
    """How a kind of notification looks and behaves: its color (a Mantine
    color), its icon (an Iconify name, or None), how long it stays
    (milliseconds, or False until closed), and whether it shows a spinner."""

    color: str
    icon: str | None
    auto_close: int | bool
    loading: bool = False


_KINDS: dict[str, NotificationKind] = {
    "success": NotificationKind("green", "tabler:circle-check-filled", 3000),
    "info": NotificationKind("blue", "tabler:info-circle-filled", 4000),
    "warning": NotificationKind("orange", "tabler:alert-triangle-filled", 6000),
    "error": NotificationKind("red", "tabler:alert-octagon-filled", False),
    "progress": NotificationKind("blue", None, False, loading=True),
}


def register_kind(
    name: str,
    *,
    color: str | None = None,
    icon: str | None | bool = None,
    auto_close: int | bool | None = None,
    loading: bool | None = None,
) -> NotificationKind:
    """Change a kind of notification for the whole app, or add one (a new
    kind needs a color): only what's given changes. icon=False removes a
    kind's icon. Returns the kind as it now is."""
    current = _KINDS.get(name)
    if current is None:
        if color is None:
            raise ValueError(f"a new kind of notification ({name!r}) needs a color")
        current = NotificationKind(color, None, 4000)
    changes: dict[str, Any] = {}
    if color is not None:
        changes["color"] = color
    if icon is not None:
        changes["icon"] = None if icon is False else icon
    if auto_close is not None:
        changes["auto_close"] = auto_close
    if loading is not None:
        changes["loading"] = loading
    _KINDS[name] = replace(current, **changes)
    return _KINDS[name]


def kinds() -> dict[str, NotificationKind]:
    """The kinds of notification, by name."""
    return dict(_KINDS)


# --------------------------------------------------------------- the center


def NotificationCenter(  # noqa: N802  (a component, named like one)
    id: str = NOTIFICATIONS,  # noqa: A002  (Dash's name for it)
    *,
    position: str = "bottom-right",
    limit: int = 5,
    **props: Any,
) -> Any:
    """Where notifications appear: place one in the layout, inside Mantine's
    provider. position: top-left, top-right, top-center, bottom-left,
    bottom-right, or bottom-center (a notification may choose its own).
    limit: how many show at once; more wait their turn. Other keyword
    arguments reach Mantine Components' NotificationContainer (zIndex,
    containerWidth, ...)."""
    dmc = require("dash_mantine_components", extra="mantine")
    return dmc.NotificationContainer(id=id, position=position, limit=limit, **props)


# ------------------------------------------------------------- notifications


def notification(
    message: Any,
    kind: str = "info",
    *,
    title: Any = None,
    id: str | None = None,  # noqa: A002
    color: str | None = None,
    icon: Any = None,
    auto_close: int | bool | None = None,
    position: str | None = None,
    loading: bool | None = None,
    **props: Any,
) -> dict[str, Any]:
    """One notification, ready for notify (or for an Output to the center's
    sendNotifications). Its kind sets color, icon, and timing; options given
    here win. id: to update or hide it later (default: a new one). icon: an
    Iconify name, a component, or False for none. Other keyword arguments
    pass to Mantine's notification (withCloseButton, radius, className, ...).
    """
    style = _kind(kind)
    shown: dict[str, Any] = {
        "action": "show",
        "id": id or f"sifti-{uuid.uuid4().hex[:12]}",
        "message": message,
        "color": color or style.color,
        "autoClose": style.auto_close if auto_close is None else auto_close,
        "loading": style.loading if loading is None else loading,
    }
    if title is not None:
        shown["title"] = title
    shown_icon = _icon(style.icon if icon is None else icon)
    if shown_icon is not None and not shown["loading"]:
        shown["icon"] = shown_icon  # a spinner takes the icon's place
    if position is not None:
        shown["position"] = position
    shown.update(props)
    return shown


def update(
    id: str,  # noqa: A002
    message: Any = None,
    *,
    kind: str | None = None,
    **options: Any,
) -> dict[str, Any]:
    """A change to a notification already shown, by its id: a new message,
    and with kind=, that kind's color, icon, and timing (so a progress
    notification can become a success). Other options as for notification;
    what isn't given stays as it was."""
    if kind is not None:
        changed = notification(message, kind, id=id, **options)
    else:
        changed = {"id": id, **_options_as_props(options)}
        if message is not None:
            changed["message"] = message
    changed["action"] = "update"
    return changed


def success(message: Any, **options: Any) -> dict[str, Any]:
    """A success notification (see notification for the options)."""
    return notification(message, "success", **options)


def info(message: Any, **options: Any) -> dict[str, Any]:
    """An informational notification."""
    return notification(message, "info", **options)


def warning(message: Any, **options: Any) -> dict[str, Any]:
    """A warning notification."""
    return notification(message, "warning", **options)


def error(message: Any, **options: Any) -> dict[str, Any]:
    """An error notification: it stays until closed, unless told otherwise."""
    return notification(message, "error", **options)


def progress(message: Any, *, id: str, **options: Any) -> dict[str, Any]:  # noqa: A002
    """A notification with a spinner, staying until updated (see update):
    it needs an id, to be found again."""
    return notification(message, "progress", id=id, **options)


# ------------------------------------------------------------------ sending


def notify(
    *notifications: Mapping[str, Any] | str,
    container: str = NOTIFICATIONS,
    set_props: Callable[[str, dict[str, Any]], Any] | None = None,
) -> None:
    """Show (or update) notifications, from inside any callback, background
    callbacks too. A plain string is an info notification. set_props: None
    for Dash's (replaceable, for tests).

    Arguments: notifications: what to show: success(...), info(...), warning(...),
    error(...), or plain strings (info); container: the NotificationCenter's id.
    """
    sent = [
        notification(item) if isinstance(item, str) else dict(item)
        for item in notifications
    ]
    if sent:
        _setter(set_props)(container, {"sendNotifications": sent})


def hide_notifications(
    *ids: str,
    container: str = NOTIFICATIONS,
    set_props: Callable[[str, dict[str, Any]], Any] | None = None,
) -> None:
    """Close notifications by their ids, from inside a callback."""
    if ids:
        _setter(set_props)(container, {"hideNotifications": list(ids)})


def clear_notifications(
    *,
    queued_only: bool = False,
    container: str = NOTIFICATIONS,
    set_props: Callable[[str, dict[str, Any]], Any] | None = None,
) -> None:
    """Close every notification, or (queued_only=True) drop only those still
    waiting their turn, from inside a callback."""
    prop = "cleanQueue" if queued_only else "clean"
    _setter(set_props)(container, {prop: True})


# ------------------------------------------------------------------- inside


def _kind(name: str) -> NotificationKind:
    try:
        return _KINDS[name]
    except KeyError:
        known = ", ".join(_KINDS)
        raise ValueError(f"no kind of notification {name!r} (have: {known})") from None


def _icon(icon: Any) -> Any:
    """An Iconify name as an icon component; components as they are; None
    or False for none."""
    if icon is None or icon is False:
        return None
    if isinstance(icon, str):
        from .mantine import Icon

        return Icon(icon, width=20)
    return icon


def _options_as_props(options: Mapping[str, Any]) -> dict[str, Any]:
    """An update's options as Mantine's names (auto_close -> autoClose)."""
    names = {"auto_close": "autoClose"}
    props = {names.get(key, key): value for key, value in options.items()}
    if "icon" in props:
        props["icon"] = _icon(props["icon"])
    return props


def _setter(set_props: Any) -> Callable[[str, dict[str, Any]], Any]:
    if set_props is not None:
        return set_props
    dash = require("dash", extra="mantine")
    return dash.set_props
