"""Callback sets an app owns: its callbacks, installed into that app alone,
each running with that app's resources.

Dash keeps callbacks registered with `dash.callback` in a global list, and the
first app that sets itself up moves them all into its own records, emptying
the list: a second app in the same process (a test, or a server mounting two
apps) never gets them, and the first gets every module's, wanted or not. A
set of callbacks avoids both: modules register with the app's set, at module
level, and each app installs the sets it wants:

    # app_callbacks.py
    from sifti.callbacks import Callbacks

    callbacks = Callbacks("myapp")

    # any module
    @callbacks.callback(Output("notes", "children"), Input("add", "n_clicks"))
    def add(clicks):
        notebook = app_resources(MyApp).notebook  # this app's
        ...

    # app.py
    mount_dash(server, settings=settings, resources=MyApp(...), callbacks=[callbacks])

- **Into each app that installs it, through app.callback**, so its background
  callbacks run on that app's manager. A callback registered after a set is
  installed (a page imported later) is added to the apps that installed it.
- **With the app's resources:** each callback is wrapped, as it's installed,
  so app_resources() inside it returns the installing app's resources,
  background callbacks included. Two apps installing one set each get their
  own.
- **Decorated functions come back unchanged**, so tests call them directly
  (with use_app_resources for their resources).
- **Background callbacks run in another process,** forked or pickled
  (spawned) by Dash's manager, depending on the platform and Python: each
  job gets a *copy* of the resources. Keep shared state outside memory
  (files, databases, services), and leave caches out of the pickle
  (__getstate__). Installing a set with background callbacks checks the
  resources pickle, and refuses, naming the attribute, when they don't; a
  copy over a few megabytes is warned of, naming the largest part. Workers
  that never saw the app (Celery's) aren't supported yet.

sifti's own components' callbacks are one such set (SIFTI_CALLBACKS, through
sifti_callback); mount_dash installs it into every app it makes, and an app
made another way calls sifti.install(app).

Pure Python: importing this module needs no Dash.
"""

from __future__ import annotations

import contextvars
import functools
import logging
import pickle
import threading
import weakref
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger("sifti")

# A copy of an app's resources bigger than this, pickled for each background
# job, is warned of (bytes).
LARGE_RESOURCES = 10_000_000

# The resources of the app whose callback is running, set by the callback's
# wrapper as it starts (sifti.server.app_resources reads it).
callback_resources: contextvars.ContextVar[Any] = contextvars.ContextVar(
    "sifti_callback_resources",
    default=None,
)

_UNSET = object()


@dataclass(frozen=True)
class RegisteredCallback:
    """One callback of a set: Dash's arguments for it, and its function
    (None for a clientside callback, whose JavaScript is its first argument)."""

    arguments: tuple[Any, ...]
    options: dict[str, Any] = field(default_factory=dict)
    function: Callable[..., Any] | None = None

    @property
    def clientside(self) -> bool:
        return self.function is None

    @property
    def background(self) -> bool:
        return bool(self.options.get("background"))

    @property
    def first_output(self) -> Any:
        """The callback's first Output (a clientside callback's arguments
        start with its JavaScript)."""
        return self.arguments[1 if self.clientside else 0]


_lock = threading.RLock()  # every set's: installing may register more


class Callbacks:
    """A set of callbacks an app owns (see the module's notes). name: for
    messages."""

    def __init__(self, name: str = "app") -> None:
        self.name = name
        self._registered: list[RegisteredCallback] = []
        # Each app that installed the set: how many of its callbacks the app
        # has, and the resources they run with. Weakly held, so an app that's
        # gone is forgotten.
        self._installed: weakref.WeakKeyDictionary[Any, list[Any]] = (
            weakref.WeakKeyDictionary()
        )

    def __repr__(self) -> str:
        return f"Callbacks({self.name!r}, {len(self._registered)} callbacks)"

    def callback(
        self, *arguments: Any, **options: Any
    ) -> Callable[[Callable], Callable]:
        """A decorator registering a server callback with the set, taking
        Dash's arguments (Outputs, Inputs, States, prevent_initial_call,
        background, ...). Returns the function unchanged, for tests."""

        def register(function: Callable[..., Any]) -> Callable[..., Any]:
            self._register(RegisteredCallback(arguments, dict(options), function))
            return function

        return register

    def clientside_callback(self, *arguments: Any, **options: Any) -> None:
        """Registers a clientside callback with the set: Dash's arguments for
        app.clientside_callback (the JavaScript, then the dependencies)."""
        self._register(RegisteredCallback(arguments, dict(options), None))

    def registered(self) -> tuple[RegisteredCallback, ...]:
        """The set's callbacks, in the order they were registered."""
        with _lock:
            return tuple(self._registered)

    @property
    def background(self) -> bool:
        """Whether any of the set's callbacks run in the background."""
        return any(entry.background for entry in self.registered())

    def installed_in(self, app: Any) -> bool:
        return app in self._installed

    def install(self, app: Any, *, resources: Any = _UNSET) -> Any:
        """Adds the set's callbacks to `app` (a Dash app), once: installing
        again adds only callbacks registered since. Each runs with
        `resources` (by default the app's, as mount_dash or
        set_app_resources gave them; None: none). Refuses resources a
        background callback couldn't be given (see the module's notes).
        Returns the app."""
        if resources is _UNSET:
            from .server import RESOURCES_ATTRIBUTE

            resources = getattr(app, RESOURCES_ATTRIBUTE, None)
        with _lock:
            if app not in self._installed:
                self._installed[app] = [0, resources]
            self._catch_up(app)
        if resources is not None and self.background:
            check_copyable(resources, self.name)
        return app

    def _register(self, entry: RegisteredCallback) -> None:
        with _lock:
            self._registered.append(entry)
            for app in list(self._installed.keys()):
                self._catch_up(app)  # an app already running gets it too
        if entry.background:
            for _app, (_count, resources) in list(self._installed.items()):
                if resources is not None:
                    check_copyable(resources, self.name)

    def _catch_up(self, app: Any) -> None:
        """Adds to `app` the set's callbacks registered since it last caught
        up. Called holding the lock."""
        record = self._installed[app]
        resources = record[1]
        for entry in self._registered[record[0] :]:
            if entry.clientside:
                app.clientside_callback(*entry.arguments, **entry.options)
            else:
                function = with_resources(entry.function, resources)
                app.callback(*entry.arguments, **entry.options)(function)
            record[0] += 1  # counted one by one: a failure leaves the rest


def with_resources(function: Callable[..., Any], resources: Any) -> Callable[..., Any]:
    """`function`, running with `resources` as the app's (app_resources
    returns them inside it, in a background worker too: the wrapper, and
    the resources it holds, go wherever the callback goes). None: as is."""
    if resources is None:
        return function

    @functools.wraps(function)
    def with_app_resources(*arguments: Any, **options: Any) -> Any:
        token = callback_resources.set(resources)
        try:
            return function(*arguments, **options)
        finally:
            callback_resources.reset(token)

    return with_app_resources


def install_callbacks(app: Any, *sets: Callbacks, resources: Any = _UNSET) -> Any:
    """Installs each set's callbacks into `app`, running with the app's
    resources (or `resources`). mount_dash(callbacks=[...]) does this; call
    it for an app made with dash.Dash directly, after set_app_resources."""
    for each in sets:
        each.install(app, resources=resources)
    return app


# ----------------------------------------------------------- copying


def _pickler() -> Any:
    """What Dash's background manager pickles with: dill (multiprocess's),
    when installed; else the standard pickle, which is stricter."""
    try:
        import dill

        return dill
    except ImportError:
        return pickle


def check_copyable(resources: Any, owner: str = "app") -> int:
    """That `resources` can be copied into a background job: pickled whole,
    or a ValueError naming the attribute that can't be (`MyApp.client._lock:
    cannot pickle '_thread.lock' object`). A copy over LARGE_RESOURCES is
    warned of, naming its largest part. Returns the copy's size in bytes."""
    pickler = _pickler()
    try:
        size = len(pickler.dumps(resources))
    except Exception as problem:
        where, reason = _unpicklable(resources, type(resources).__name__, pickler)
        raise ValueError(
            f"{owner}'s background callbacks can't be given the app's resources: "
            f"{where}: {reason or problem}. Each background job gets a copy "
            "(pickled, where its worker is spawned): leave what's this "
            "process's own (locks, sessions, connections) out of the pickle "
            "(a __getstate__ leaving it out, a __setstate__ making it "
            "afresh), or keep it outside the resources.",
        ) from problem
    if size > LARGE_RESOURCES:
        part, part_size = _largest(resources, pickler)
        logger.warning(
            "%s's resources pickle to %.0f MB, copied into every background "
            "job%s: keep data in files, and leave caches out of the pickle "
            "(__getstate__)",
            owner,
            size / 1_000_000,
            f" (most of it {part}, {part_size / 1_000_000:.0f} MB)" if part else "",
        )
    return size


def _parts(thing: Any) -> Iterable[tuple[str, Any]]:
    """A thing's attributes, as its pickle would hold them."""
    state = thing.__getstate__() if hasattr(thing, "__getstate__") else None
    if not isinstance(state, dict):
        state = getattr(thing, "__dict__", None)
    if isinstance(state, dict):
        return state.items()
    if isinstance(thing, dict):
        return ((str(key), value) for key, value in thing.items())
    if isinstance(thing, (list, tuple)):
        return ((f"[{index}]", value) for index, value in enumerate(thing))
    return ()


def _unpicklable(
    thing: Any, path: str, pickler: Any, depth: int = 4
) -> tuple[str, str]:
    """The deepest attribute of `thing` that won't pickle, as a dotted path,
    and why."""
    for name, value in _parts(thing):
        try:
            pickler.dumps(value)
        except Exception as problem:
            where = f"{path}.{name}" if not name.startswith("[") else f"{path}{name}"
            if depth > 0:
                deeper, reason = _unpicklable(value, where, pickler, depth - 1)
                if deeper != where:
                    return deeper, reason
            return where, str(problem)
    return path, ""


def _largest(thing: Any, pickler: Any) -> tuple[str, int]:
    """The attribute of `thing` with the largest pickle, and its size."""
    sized = []
    for name, value in _parts(thing):
        try:
            sized.append((len(pickler.dumps(value)), f"{type(thing).__name__}.{name}"))
        except Exception:  # its whole pickled; a part on its own may not
            continue
    if not sized:
        return "", 0
    size, name = max(sized)
    return name, size


# ------------------------------------------------------ sifti's own set

SIFTI_CALLBACKS = Callbacks("sifti")


def sifti_callback(*arguments: Any, **options: Any) -> Callable[[Callable], Callable]:
    """A decorator registering one of sifti's components' callbacks (taking
    Dash's arguments). Returns the function unchanged, for tests."""
    return SIFTI_CALLBACKS.callback(*arguments, **options)


def sifti_clientside_callback(*arguments: Any, **options: Any) -> None:
    """Registers one of sifti's components' clientside callbacks."""
    SIFTI_CALLBACKS.clientside_callback(*arguments, **options)


def registered_callbacks() -> tuple[RegisteredCallback, ...]:
    """sifti's callbacks, in the order they were registered."""
    return SIFTI_CALLBACKS.registered()


def install(app: Any) -> Any:
    """Adds sifti's callbacks to `app` (a Dash app), once: installing again
    adds only callbacks registered since. Returns the app.

    mount_dash does this for every app it makes; call it for an app made
    with dash.Dash directly."""
    return SIFTI_CALLBACKS.install(app, resources=None)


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
