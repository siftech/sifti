"""sifti's own callbacks, installed into every app that uses them.

Dash keeps callbacks registered with `dash.callback` in a global list, and the
first app that sets itself up moves them all into its own records, emptying
the list: a second app in the same process (a test, or a server mounting two
apps) never gets them. sifti's components that need a callback (chat
attachments, sheets) register here instead, and each app installs the whole
list:

    from sifti.callbacks import sifti_callback

    @sifti_callback(Output(...), Input(...))
    def changed(...): ...

`sifti.server.mount_dash` installs them into every app it makes; an app made
another way calls `sifti.install(app)` once. A callback registered after an
app has installed the list (a module imported late) is added to that app too.

Pure Python: importing this module needs no Dash.
"""

from __future__ import annotations

import threading
import weakref
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class RegisteredCallback:
    """One of sifti's callbacks: Dash's arguments for it, and its function
    (None for a clientside callback, whose JavaScript is its first argument)."""

    arguments: tuple[Any, ...]
    options: dict[str, Any] = field(default_factory=dict)
    function: Callable[..., Any] | None = None

    @property
    def clientside(self) -> bool:
        return self.function is None

    @property
    def first_output(self) -> Any:
        """The callback's first Output (a clientside callback's arguments
        start with its JavaScript)."""
        return self.arguments[1 if self.clientside else 0]


_lock = threading.Lock()
_registered: list[RegisteredCallback] = []
# Each app that installed the list, and how many of the list's callbacks it
# has: weakly held, so an app that's gone is forgotten.
_installed: weakref.WeakKeyDictionary[Any, int] = weakref.WeakKeyDictionary()


def sifti_callback(*arguments: Any, **options: Any) -> Callable[[Callable], Callable]:
    """A decorator registering a server callback with sifti's list, taking
    Dash's arguments (Outputs, Inputs, States, prevent_initial_call, ...).
    Returns the function unchanged, so it can still be called in tests."""

    def register(function: Callable[..., Any]) -> Callable[..., Any]:
        _register(RegisteredCallback(arguments, dict(options), function))
        return function

    return register


def sifti_clientside_callback(*arguments: Any, **options: Any) -> None:
    """Registers a clientside callback with sifti's list: Dash's arguments
    for app.clientside_callback (the JavaScript, then the dependencies)."""
    _register(RegisteredCallback(arguments, dict(options), None))


def registered_callbacks() -> tuple[RegisteredCallback, ...]:
    """sifti's callbacks, in the order they were registered."""
    with _lock:
        return tuple(_registered)


def install(app: Any) -> Any:
    """Adds sifti's callbacks to `app` (a Dash app), once: installing again
    adds only callbacks registered since. Returns the app.

    mount_dash does this for every app it makes; call it for an app made
    with dash.Dash directly."""
    with _lock:
        _installed.setdefault(app, 0)
        _catch_up(app)
    return app


def _register(entry: RegisteredCallback) -> None:
    with _lock:
        _registered.append(entry)
        for app in list(_installed.keys()):
            _catch_up(app)  # an app already running gets the newcomer too


def _catch_up(app: Any) -> None:
    """Adds to `app` the callbacks registered since it last caught up.
    Called holding the lock."""
    for entry in _registered[_installed[app] :]:
        if entry.clientside:
            app.clientside_callback(*entry.arguments, **entry.options)
        else:
            app.callback(*entry.arguments, **entry.options)(entry.function)
        _installed[app] += 1  # counted one by one: a failure leaves the rest


def rising_click(
    inputs: list[dict[str, Any]],
    seen: dict[str, int] | None,
) -> tuple[Any, dict[str, int]]:
    """The component among `inputs` (one pattern's entries from
    dash.ctx.inputs_list: dicts with "id" and "value", a click count) whose
    count rose since `seen`, or None; and the counts now, to keep for next
    time.

    Dash fires a callback on n_clicks when its components appear or
    re-render, too, still showing an old count: only a rise is a click. The
    latest count is kept, not the highest, so a component re-mounted at 0
    counts its next click."""
    import json

    before = dict(seen or {})
    now: dict[str, int] = {}
    risen = None
    for item in inputs or []:
        key = json.dumps(item.get("id"), sort_keys=True)
        count = int(item.get("value") or 0)
        now[key] = count
        if count > before.get(key, 0):
            risen = item.get("id")
    return risen, now
