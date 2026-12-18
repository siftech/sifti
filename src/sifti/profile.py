"""Profiles: what belongs to a person using the app, kept between visits.

A profile holds a person's preferences (registered by the app: a theme, a
label mode, the defaults a new piece of work starts with), the things
they've pinned, and the work they've opened lately. It's small and
personal: an app's own work (its sessions, its saved views) stays with the
app's data, never here; recent work holds only a reference to it and a link
that opens it.

Whose profile:

- A signed-in user's (sifti.users), keyed by their bare User.id, so an app
  attributing work to `person:{id}` and sifti agree, even after a rename.
- Nobody signed in: a session profile, made just in time. Each browser
  gets a random token in an HttpOnly cookie that lasts until the browser
  closes; nothing is stored until the person saves something. The store
  keeps the token's SHA-256, never the token, so a copy of the database
  can't be used to take over a session. Idle session profiles are pruned.

Background callbacks find the same profile: current_user() reads the
request's headers there, and the session cookie comes with them.

The store is SQLite (SqliteProfileStore), one file per deployment, in WAL
mode with a short transaction per change, since background callbacks write
from other processes; or in memory (MemoryProfileStore, for tests and
development). Its schema is versioned, migrated in order on open.

What's unknown is ignored, never an error: a saved preference the app no
longer registers, or a value no longer allowed, is skipped and the default
used. It stays saved, hidden, until the person resets their preferences.

    from sifti.profile import Preference, preference, register_preferences

    register_preferences(
        {
            "flows.edge_labels": Preference(
                "hover",
                choices=("always", "hover", "off"),
                label="Edge labels",
                group="Display",
            ),
        },
    )
    preference("flows.edge_labels")  # the person's choice, else "hover"

Pins say "I care about this", never a judgment: an item's kind and id (the
app's own, opaque here), in a space (install_profile's space: the app's
workspace or corpus), with its title as pinned. Private to the person.

    pin("statement", "s-81", title="The rebate pays back in four years")
    pinned_first(rows, kind="statement", key="id")  # pinned rows first
    note_recent("session", "a1b2", title="Payback", href="/sessions/a1b2")

mount_dash installs profiles from its settings (profile_path,
session_profiles, session_profile_days); an app made another way calls
install_profile(app.server, store=...) after install_user.
"""

from __future__ import annotations

import contextlib
import contextvars
import hashlib
import json
import logging
import secrets
import sqlite3
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

logger = logging.getLogger(__name__)

# The session profile's cookie: a random token, HttpOnly, until the browser
# closes.
SESSION_COOKIE = "sifti_profile"
# Idle session profiles are pruned after this many days, by default.
SESSION_PROFILE_DAYS = 7
# How often a store prunes idle session profiles while running, in seconds.
PRUNE_EVERY = 3600


@dataclass(frozen=True)
class Owner:
    """Whose profile: kind "user" (id: the User.id) or "session" (id: the
    SHA-256 of the session's token). Two kinds, so a user's id and a
    token's hash can never be taken for each other."""

    kind: str
    id: str


@dataclass(frozen=True)
class Pin:
    """An item pinned: its kind and id (the app's, opaque to sifti), its
    title when pinned (so a list of pins needs no lookup), and when, in
    seconds since the epoch."""

    kind: str
    item: str
    title: str | None
    pinned: float


@dataclass(frozen=True)
class Recent:
    """Work opened lately: its kind and the app's reference to it (the work
    itself stays with the app's data), its title, a link that opens it, and
    when, in seconds since the epoch."""

    kind: str
    ref: str
    title: str | None
    href: str | None
    opened: float


# ---------------------------------------------------------------- stores


class ProfileStore(Protocol):
    """Where profiles are kept. SqliteProfileStore is sifti's; another (a
    database server's) needs these methods."""

    def preferences(self, owner: Owner) -> dict[str, Any]:
        """The owner's saved preferences, {key: value}, whatever their keys."""
        ...

    def save_preference(self, owner: Owner, key: str, value: Any) -> None:
        """Save one preference (any value JSON holds)."""
        ...

    def forget_preferences(self, owner: Owner, keys: Iterable[str] | None) -> None:
        """Forget some of the owner's preferences, or (keys None) all."""
        ...

    def pins(self, owner: Owner, space: str, kind: str | None) -> list[Pin]:
        """The owner's pins in a space (of one kind, or all), latest first."""
        ...

    def save_pin(
        self,
        owner: Owner,
        space: str,
        kind: str,
        item: str,
        title: str | None,
    ) -> None:
        """Pin an item (again: its title refreshed, its time kept)."""
        ...

    def delete_pin(self, owner: Owner, space: str, kind: str, item: str) -> None:
        """Unpin an item (nothing if it wasn't)."""
        ...

    def recent(
        self,
        owner: Owner,
        space: str,
        kind: str | None,
        limit: int | None,
    ) -> list[Recent]:
        """The owner's recent work in a space (of one kind, or all), latest
        first, at most `limit` entries."""
        ...

    def save_recent(self, owner: Owner, space: str, entry: Recent, keep: int) -> None:
        """Note work opened (an entry already there moves to the top),
        keeping the owner's latest `keep` entries in the space."""
        ...

    def forget_recent(
        self,
        owner: Owner,
        space: str,
        entries: Iterable[tuple[str, str]] | None,
    ) -> None:
        """Forget some recent entries ((kind, ref) pairs), or (None) all."""
        ...

    def prune_sessions(self, idle_seconds: float) -> int:
        """Forget session profiles idle longer than this; how many."""
        ...


# The schema, version by version: each step's statements run once, in
# order, and PRAGMA user_version records how far a file has come. Version 1
# holds every table, pins and recent work included (sifti 0.28.0), so they
# need no migration of their own.
MIGRATIONS: tuple[tuple[int, str], ...] = (
    (
        1,
        """
        CREATE TABLE owners (
            kind TEXT NOT NULL,
            id TEXT NOT NULL,
            seen REAL NOT NULL,
            PRIMARY KEY (kind, id)
        );
        CREATE TABLE preferences (
            owner_kind TEXT NOT NULL,
            owner_id TEXT NOT NULL,
            key TEXT NOT NULL,
            value TEXT NOT NULL,
            saved REAL NOT NULL,
            PRIMARY KEY (owner_kind, owner_id, key)
        );
        CREATE TABLE pins (
            owner_kind TEXT NOT NULL,
            owner_id TEXT NOT NULL,
            space TEXT NOT NULL,
            kind TEXT NOT NULL,
            item TEXT NOT NULL,
            title TEXT,
            visibility TEXT NOT NULL DEFAULT 'private',
            pinned REAL NOT NULL,
            PRIMARY KEY (owner_kind, owner_id, space, kind, item)
        );
        CREATE TABLE recent (
            owner_kind TEXT NOT NULL,
            owner_id TEXT NOT NULL,
            space TEXT NOT NULL,
            kind TEXT NOT NULL,
            ref TEXT NOT NULL,
            title TEXT,
            href TEXT,
            opened REAL NOT NULL,
            PRIMARY KEY (owner_kind, owner_id, space, kind, ref)
        );
        """,
    ),
)
SCHEMA_VERSION = MIGRATIONS[-1][0]
# The tables holding an owner's rows, for forgetting a pruned session's.
OWNED_TABLES = ("preferences", "pins", "recent")


class SqliteProfileStore:
    """Profiles in a SQLite file: one per deployment, shared by every process
    (web workers, background callbacks). WAL mode lets readers carry on
    while one process writes; each change is one short transaction, waiting
    up to `timeout` seconds for another's to finish. The folder is made if
    it's missing. path ":memory:" keeps them in this process only (see
    MemoryProfileStore)."""

    def __init__(self, path: str | Path, *, timeout: float = 5.0) -> None:
        self.path = str(path)
        self.timeout = timeout
        self.memory = self.path == ":memory:"
        # In memory, one connection is the database, shared by every thread
        # (behind a lock); in a file, each thread its own connection.
        self._lock = threading.RLock()
        self._local = threading.local()
        self._shared: sqlite3.Connection | None = None
        self._last_prune = 0.0
        if not self.memory:
            Path(self.path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._transaction() as connection:
            self._migrate(connection)

    # ------------------------------------------------------------ plumbing

    def _connection(self) -> sqlite3.Connection:
        if self.memory:
            if self._shared is None:
                self._shared = self._connect()
            return self._shared
        connection = getattr(self._local, "connection", None)
        if connection is None:
            connection = self._connect()
            self._local.connection = connection
        return connection

    def _connect(self) -> sqlite3.Connection:
        # isolation_level None: transactions begin and end where this class
        # says (BEGIN IMMEDIATE below), not where the sqlite3 module guesses.
        connection = sqlite3.connect(
            self.path if self.memory else str(Path(self.path).expanduser()),
            timeout=self.timeout,
            isolation_level=None,
            check_same_thread=not self.memory,
        )
        connection.execute(f"PRAGMA busy_timeout = {int(self.timeout * 1000)}")
        if not self.memory:
            connection.execute("PRAGMA journal_mode = WAL")
            # WAL's own recommendation: durable at each checkpoint, and far
            # fewer waits on the disk than FULL.
            connection.execute("PRAGMA synchronous = NORMAL")
        return connection

    @contextlib.contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        """One short transaction, taking the write lock at once (IMMEDIATE),
        so two processes changing the same profile wait rather than fail."""
        with self._lock:
            connection = self._connection()
            connection.execute("BEGIN IMMEDIATE")
            try:
                yield connection
            except BaseException:
                connection.execute("ROLLBACK")
                raise
            connection.execute("COMMIT")

    def _migrate(self, connection: sqlite3.Connection) -> None:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise RuntimeError(
                f"the profile store {self.path} is at schema version {version}, "
                f"newer than this sifti's ({SCHEMA_VERSION}): upgrade sifti",
            )
        for step, statements in MIGRATIONS:
            if step > version:
                for statement in statements.split(";"):
                    if statement.strip():
                        connection.execute(statement)
                connection.execute(f"PRAGMA user_version = {step}")

    def _seen(self, connection: sqlite3.Connection, owner: Owner) -> None:
        connection.execute(
            "INSERT INTO owners (kind, id, seen) VALUES (?, ?, ?) "
            "ON CONFLICT (kind, id) DO UPDATE SET seen = excluded.seen",
            (owner.kind, owner.id, time.time()),
        )

    # ---------------------------------------------------------- preferences

    def preferences(self, owner: Owner) -> dict[str, Any]:
        with self._lock:
            rows = (
                self._connection()
                .execute(
                    "SELECT key, value FROM preferences "
                    "WHERE owner_kind = ? AND owner_id = ?",
                    (owner.kind, owner.id),
                )
                .fetchall()
            )
        found: dict[str, Any] = {}
        for key, text in rows:
            try:
                found[key] = json.loads(text)
            except ValueError:  # written by hand, or damaged: as if unsaved
                continue
        return found

    def save_preference(self, owner: Owner, key: str, value: Any) -> None:
        text = json.dumps(value, ensure_ascii=False, sort_keys=True)
        with self._transaction() as connection:
            self._seen(connection, owner)
            connection.execute(
                "INSERT INTO preferences (owner_kind, owner_id, key, value, saved) "
                "VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT (owner_kind, owner_id, key) "
                "DO UPDATE SET value = excluded.value, saved = excluded.saved",
                (owner.kind, owner.id, key, text, time.time()),
            )

    def forget_preferences(self, owner: Owner, keys: Iterable[str] | None) -> None:
        with self._transaction() as connection:
            if keys is None:
                connection.execute(
                    "DELETE FROM preferences WHERE owner_kind = ? AND owner_id = ?",
                    (owner.kind, owner.id),
                )
                return
            connection.executemany(
                "DELETE FROM preferences "
                "WHERE owner_kind = ? AND owner_id = ? AND key = ?",
                [(owner.kind, owner.id, key) for key in keys],
            )

    # ----------------------------------------------------------------- pins

    def pins(self, owner: Owner, space: str, kind: str | None) -> list[Pin]:
        query = (
            "SELECT kind, item, title, pinned FROM pins "
            "WHERE owner_kind = ? AND owner_id = ? AND space = ?"
        )
        values: list[Any] = [owner.kind, owner.id, space]
        if kind is not None:
            query += " AND kind = ?"
            values.append(kind)
        with self._lock:
            rows = self._connection().execute(
                query + " ORDER BY pinned DESC, item",
                values,
            )
            return [Pin(*row) for row in rows.fetchall()]

    def save_pin(
        self,
        owner: Owner,
        space: str,
        kind: str,
        item: str,
        title: str | None,
    ) -> None:
        with self._transaction() as connection:
            self._seen(connection, owner)
            connection.execute(
                "INSERT INTO pins "
                "(owner_kind, owner_id, space, kind, item, title, pinned) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT (owner_kind, owner_id, space, kind, item) "
                "DO UPDATE SET title = coalesce(excluded.title, title)",
                (owner.kind, owner.id, space, kind, item, title, time.time()),
            )

    def delete_pin(self, owner: Owner, space: str, kind: str, item: str) -> None:
        with self._transaction() as connection:
            connection.execute(
                "DELETE FROM pins WHERE owner_kind = ? AND owner_id = ? "
                "AND space = ? AND kind = ? AND item = ?",
                (owner.kind, owner.id, space, kind, item),
            )

    # ---------------------------------------------------------- recent work

    def recent(
        self,
        owner: Owner,
        space: str,
        kind: str | None,
        limit: int | None,
    ) -> list[Recent]:
        query = (
            "SELECT kind, ref, title, href, opened FROM recent "
            "WHERE owner_kind = ? AND owner_id = ? AND space = ?"
        )
        values: list[Any] = [owner.kind, owner.id, space]
        if kind is not None:
            query += " AND kind = ?"
            values.append(kind)
        query += " ORDER BY opened DESC, ref"
        if limit is not None:
            query += " LIMIT ?"
            values.append(int(limit))
        with self._lock:
            rows = self._connection().execute(query, values).fetchall()
        return [Recent(*row) for row in rows]

    def save_recent(self, owner: Owner, space: str, entry: Recent, keep: int) -> None:
        with self._transaction() as connection:
            self._seen(connection, owner)
            connection.execute(
                "INSERT INTO recent "
                "(owner_kind, owner_id, space, kind, ref, title, href, opened) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT (owner_kind, owner_id, space, kind, ref) "
                "DO UPDATE SET title = coalesce(excluded.title, title), "
                "href = coalesce(excluded.href, href), opened = excluded.opened",
                (
                    owner.kind,
                    owner.id,
                    space,
                    entry.kind,
                    entry.ref,
                    entry.title,
                    entry.href,
                    entry.opened,
                ),
            )
            # The latest `keep` stay; older ones go.
            connection.execute(
                "DELETE FROM recent WHERE owner_kind = ? AND owner_id = ? "
                "AND space = ? AND rowid NOT IN ("
                "SELECT rowid FROM recent WHERE owner_kind = ? AND owner_id = ? "
                "AND space = ? ORDER BY opened DESC LIMIT ?)",
                (owner.kind, owner.id, space) * 2 + (keep,),
            )

    def forget_recent(
        self,
        owner: Owner,
        space: str,
        entries: Iterable[tuple[str, str]] | None,
    ) -> None:
        with self._transaction() as connection:
            if entries is None:
                connection.execute(
                    "DELETE FROM recent WHERE owner_kind = ? AND owner_id = ? "
                    "AND space = ?",
                    (owner.kind, owner.id, space),
                )
                return
            connection.executemany(
                "DELETE FROM recent WHERE owner_kind = ? AND owner_id = ? "
                "AND space = ? AND kind = ? AND ref = ?",
                [(owner.kind, owner.id, space, kind, ref) for kind, ref in entries],
            )

    # -------------------------------------------------------------- pruning

    def prune_sessions(self, idle_seconds: float) -> int:
        cutoff = time.time() - idle_seconds
        with self._transaction() as connection:
            idle = connection.execute(
                "SELECT id FROM owners WHERE kind = 'session' AND seen < ?",
                (cutoff,),
            ).fetchall()
            for table in OWNED_TABLES:
                connection.executemany(
                    f"DELETE FROM {table} "  # noqa: S608  (our own table names)
                    "WHERE owner_kind = 'session' AND owner_id = ?",
                    idle,
                )
            connection.executemany(
                "DELETE FROM owners WHERE kind = 'session' AND id = ?",
                idle,
            )
        self._last_prune = time.time()
        return len(idle)

    def prune_now_and_then(self, idle_seconds: float) -> None:
        """Prune idle session profiles, at most once every PRUNE_EVERY
        seconds (called on writes, so a long-running app keeps tidy)."""
        if time.time() - self._last_prune >= PRUNE_EVERY:
            self.prune_sessions(idle_seconds)

    def close(self) -> None:
        """Close this thread's connection (and the shared one, in memory)."""
        with self._lock:
            connection = getattr(self._local, "connection", None)
            if connection is not None:
                connection.close()
                self._local.connection = None
            if self._shared is not None:
                self._shared.close()
                self._shared = None


class MemoryProfileStore(SqliteProfileStore):
    """Profiles kept in this process's memory, gone when it ends: for tests
    and development. Background callbacks running in other processes don't
    see it."""

    def __init__(self) -> None:
        super().__init__(":memory:")


# --------------------------------------------------------- installation

_store: SqliteProfileStore | ProfileStore | None = None
_session_profiles = True
_session_days = SESSION_PROFILE_DAYS
_cookie = SESSION_COOKIE
# Where pins and recent work belong (a function of the request, or one
# name): the app's workspace, corpus, or project; "" for one space.
_space: Callable[[], str] | str | None = None
# Pin controls with no profile to pin to: "hide" or "disable".
_pins_without_profile = "hide"
# use_owner's: _UNSET when nothing set it.
_UNSET: Any = object()
_owner_var: contextvars.ContextVar[Any] = contextvars.ContextVar(
    "sifti_profile_owner",
    default=_UNSET,
)


def install_profile(
    server: Any,
    *,
    store: ProfileStore | None = None,
    session_profiles: bool = True,
    session_profile_days: float = SESSION_PROFILE_DAYS,
    cookie: str = SESSION_COOKIE,
    space: Callable[[], str] | str | None = None,
    pins_without_profile: str = "hide",
) -> ProfileStore:
    """Keep profiles for a Dash app's server (app.server) in `store` (none:
    in memory, with a warning: set a path for profiles that outlast the
    process). session_profiles: give people who aren't signed in a profile
    of their own, until their browser closes (a cookie); without, they have
    none (preferences fall back to their defaults, and to the theme's and
    language's cookies). Idle session profiles are pruned after
    session_profile_days. space: where pins and recent work belong, a
    function of the request (the app's workspace or corpus, say) or a name;
    none for one space. pins_without_profile: pin controls when there's no
    profile to pin to, "hide" or "disable". Install after install_user
    (mount_dash does both, in order), so each request's user is known; it
    also serves the pin controls' route. Returns the store."""
    global _store, _session_profiles, _session_days, _cookie
    global _space, _pins_without_profile
    if pins_without_profile not in ("hide", "disable"):
        raise ValueError(
            f'pins_without_profile is "hide" or "disable"; got {pins_without_profile!r}',
        )
    _space = space
    _pins_without_profile = pins_without_profile
    if store is None:
        logger.warning(
            "profiles are kept in memory and lost when the app stops: set "
            "profile_path (in settings) to keep them",
        )
        store = MemoryProfileStore()
    _store = store
    _session_profiles = session_profiles
    _session_days = session_profile_days
    _cookie = cookie
    store.prune_sessions(session_profile_days * 86400)
    _serve_pins(server)
    _serve_preferences(server)
    if not session_profiles:
        return store

    @server.before_request
    def _start_session_profile() -> None:
        import flask

        from .users import current_user

        # A browser without the cookie, and nobody signed in: a token now,
        # sent with this response, and this request's profile already.
        if flask.request.cookies.get(cookie) or current_user() is not None:
            return
        flask.g.sifti_profile_token = secrets.token_urlsafe(32)

    @server.after_request
    def _send_session_cookie(response: Any) -> Any:
        import flask

        token = flask.g.pop("sifti_profile_token", None)
        if token is not None:
            response.set_cookie(
                cookie,
                token,
                httponly=True,  # never read by the page's scripts
                samesite="Lax",
                secure=flask.request.is_secure,
            )
        return response

    return store


def profile_store() -> ProfileStore | None:
    """The store install_profile set, or None (profiles aren't installed)."""
    return _store


def current_owner() -> Owner | None:
    """Whose profile this request is (or use_owner's block's): the signed-in
    user's; else, with session profiles, this browser's; else None. In a
    background callback, the user or browser that started it. None too
    when profiles aren't installed."""
    chosen = _owner_var.get()
    if chosen is not _UNSET:
        return chosen
    if _store is None:
        return None
    from .users import current_user

    user = current_user()
    if user is not None:
        return Owner("user", user.id)
    if not _session_profiles:
        return None
    token = _session_token()
    if not token:
        return None
    return Owner("session", hashlib.sha256(token.encode("utf-8")).hexdigest())


def is_session_profile() -> bool:
    """Whether this request's profile is a session's (lasting until the
    browser closes), for saying so where it matters (the profile panel)."""
    owner = current_owner()
    return owner is not None and owner.kind == "session"


@contextlib.contextmanager
def use_owner(owner: Owner | None) -> Iterator[Owner | None]:
    """Make `owner` the current profile's inside the block (None: no
    profile), for tests, scripts, and background jobs outside requests."""
    token = _owner_var.set(owner)
    try:
        yield owner
    finally:
        _owner_var.reset(token)


def _session_token() -> str | None:
    """This browser's session token: issued in this request, else its
    cookie; in a background callback, the cookie of the request that
    started it (Dash copies its headers)."""
    try:
        import flask

        if flask.has_request_context():
            issued = flask.g.get("sifti_profile_token")
            return issued or flask.request.cookies.get(_cookie) or None
    except ImportError:
        pass
    return _callback_cookie(_cookie)


def _callback_cookie(name: str) -> str | None:
    """A cookie of the request that started this callback, from the headers
    Dash copies onto a background callback's context; None outside one."""
    from http.cookies import CookieError, SimpleCookie

    from .users import _callback_headers

    headers = _callback_headers()
    if not headers:
        return None
    raw = next(
        (value for key, value in headers.items() if key.lower() == "cookie"),
        None,
    )
    if not raw:
        return None
    try:
        morsel = SimpleCookie(raw).get(name)
    except CookieError:  # a malformed header: as if none
        return None
    return morsel.value if morsel is not None else None


def _reset() -> None:
    """Forget the installed store and settings (for tests)."""
    global _store, _session_profiles, _session_days, _cookie
    global _space, _pins_without_profile
    _store = None
    _session_profiles = True
    _session_days = SESSION_PROFILE_DAYS
    _cookie = SESSION_COOKIE
    _space = None
    _pins_without_profile = "hide"


# -------------------------------------------------------------- spaces


def current_space() -> str:
    """Where this request's pins and recent work belong: install_profile's
    space (called, if it's a function), else "" (one space)."""
    if _space is None:
        return ""
    found = _space() if callable(_space) else _space
    return "" if found is None else str(found)


def pins_without_profile() -> str:
    """What pin controls do with no profile to pin to: "hide" or "disable"."""
    return _pins_without_profile


# ---------------------------------------------------------------- pins

# The route pin controls send their clicks to (sifti.js), from the page:
# no Dash callback, so a pin flips at once, in a grid's cells too.
PINS_ROUTE = "/_sifti/pins"
# A header the route requires: a page on another site can't send it without
# the browser asking this server first (which it never allows), so another
# site can't pin things for the person.
PINS_HEADER = "X-Sifti-Pin"


def pin(kind: str, item: str, title: str | None = None) -> bool:
    """Pin an item (kind and id, the app's own) for the current profile, in
    the current space, with its title as shown now. False with no profile."""
    owner = current_owner()
    if owner is None or _store is None:
        return False
    _store.save_pin(owner, current_space(), str(kind), str(item), title)
    _prune_now_and_then()
    return True


def unpin(kind: str, item: str) -> bool:
    """Unpin an item for the current profile. False with no profile."""
    owner = current_owner()
    if owner is None or _store is None:
        return False
    _store.delete_pin(owner, current_space(), str(kind), str(item))
    return True


def pins(kind: str | None = None) -> list[Pin]:
    """The current profile's pins in the current space (of one kind, or
    all), latest first; none with no profile. For an app's lists and, if it
    chooses, a model's context: sifti itself sends nothing to a model."""
    owner = current_owner()
    if owner is None or _store is None:
        return []
    return _store.pins(owner, current_space(), kind)


def pinned_items(kind: str) -> set[str]:
    """The ids of the current profile's pinned items of one kind."""
    return {found.item for found in pins(kind)}


def is_pinned(kind: str, item: str) -> bool:
    """Whether the current profile has pinned this item."""
    return str(item) in pinned_items(kind)


def _item_of(key: str | Callable[[Any], Any]) -> Callable[[Any], str]:
    if callable(key):
        return lambda row: str(key(row))
    return lambda row: str(row[key])


def pinned_first(
    rows: Iterable[Any],
    *,
    kind: str,
    key: str | Callable[[Any], Any] = "id",
) -> list[Any]:
    """`rows` with the current profile's pinned ones first, each part in its
    own order. key: the field holding a row's id, or a function giving it."""
    pinned = pinned_items(kind)
    item_of = _item_of(key)
    listed = list(rows)
    return [row for row in listed if item_of(row) in pinned] + [
        row for row in listed if item_of(row) not in pinned
    ]


def pinned_only(
    rows: Iterable[Any],
    *,
    kind: str,
    key: str | Callable[[Any], Any] = "id",
) -> list[Any]:
    """The rows the current profile has pinned, in their order."""
    pinned = pinned_items(kind)
    item_of = _item_of(key)
    return [row for row in rows if item_of(row) in pinned]


def _serve_pins(server: Any) -> None:
    """The pin controls' route: POST {kind, item, title, on} as JSON, with
    PINS_HEADER; answers {on}, or 403 with no profile to pin to."""
    if "sifti_pins" in getattr(server, "view_functions", {}):
        return
    add_rule = getattr(server, "add_url_rule", None)
    if add_rule is None:  # a stand-in server, in tests
        return

    def pin_route() -> Any:
        import flask

        request = flask.request
        body = request.get_json(silent=True)
        if (
            not request.headers.get(PINS_HEADER)
            or not isinstance(body, dict)
            or not isinstance(body.get("kind"), str)
            or not isinstance(body.get("item"), str | int)
            or not isinstance(body.get("on"), bool)
        ):
            return flask.jsonify({"error": "not a pin"}), 400
        title = body.get("title")
        title = title if isinstance(title, str) and title else None
        if body["on"]:
            done = pin(body["kind"], str(body["item"]), title)
        else:
            done = unpin(body["kind"], str(body["item"]))
        if not done:
            return flask.jsonify({"error": "no profile to pin to"}), 403
        return flask.jsonify({"on": body["on"]})

    add_rule(PINS_ROUTE, "sifti_pins", pin_route, methods=["POST"])


# The route the page saves a preference through, for preferences registered


# with browser=True only (a dock's width, as the person lets go of it).
PREFERENCE_ROUTE = "/_sifti/preference"
PREFERENCE_HEADER = "X-Sifti-Preference"  # as PINS_HEADER: not from other sites


def _serve_preferences(server: Any) -> None:
    """The preference route: POST {key, value} as JSON, with
    PREFERENCE_HEADER, for a preference registered with browser=True; answers
    {saved: true}, 400 for anything else, or 403 with no profile."""
    if "sifti_preference" in getattr(server, "view_functions", {}):
        return
    add_rule = getattr(server, "add_url_rule", None)
    if add_rule is None:  # a stand-in server, in tests
        return

    def preference_route() -> Any:
        import flask

        request = flask.request
        body = request.get_json(silent=True)
        key = body.get("key") if isinstance(body, dict) else None
        spec = _registered.get(key) if isinstance(key, str) else None
        if (
            not request.headers.get(PREFERENCE_HEADER)
            or spec is None
            or not spec.browser
            or "value" not in body
            or not spec.allows(body["value"])
        ):
            return flask.jsonify({"error": "not a preference the page may save"}), 400
        if not set_preference(key, body["value"]):
            return flask.jsonify({"error": "no profile to save to"}), 403
        return flask.jsonify({"saved": True})

    add_rule(PREFERENCE_ROUTE, "sifti_preference", preference_route, methods=["POST"])


# ---------------------------------------------------------- recent work

# Recent entries kept per profile and space; the oldest go.
RECENT_KEEP = 50


def note_recent(
    kind: str,
    ref: str,
    *,
    title: str | None = None,
    href: str | None = None,
) -> bool:
    """Note work opened or saved (its kind and the app's reference to it,
    its title, a link that opens it) at the top of the current profile's
    recent work; again, it moves to the top. False with no profile."""
    owner = current_owner()
    if owner is None or _store is None:
        return False
    entry = Recent(str(kind), str(ref), title, href, time.time())
    _store.save_recent(owner, current_space(), entry, RECENT_KEEP)
    _prune_now_and_then()
    return True


def recent(kind: str | None = None, *, limit: int | None = None) -> list[Recent]:
    """The current profile's recent work in the current space (of one kind,
    or all), latest first."""
    owner = current_owner()
    if owner is None or _store is None:
        return []
    return _store.recent(owner, current_space(), kind, limit)


def forget_recent(entries: Iterable[tuple[str, str]] | None = None) -> bool:
    """Forget some of the current profile's recent work ((kind, ref) pairs),
    or all of it in the current space. False with no profile."""
    owner = current_owner()
    if owner is None or _store is None:
        return False
    _store.forget_recent(
        owner, current_space(), None if entries is None else list(entries)
    )
    return True


# ----------------------------------------------------------- preferences


@dataclass(frozen=True)
class Preference:
    """A preference an app offers: its default; the values allowed
    (`choices`, a sequence or a function giving one, for choices known only
    later, such as the themes registered), else `check` (a function saying
    whether a value is allowed), else any value of the default's type (any
    JSON value, with a default of None); `label`, its name as people read it
    (translated with tr() where shown); `group`, a heading it's listed
    under ("Display", "New sessions"); `show`, how its value reads (default:
    the value as text); `browser`, whether the page may save it itself,
    through the preference route (PREFERENCE_ROUTE)."""

    default: Any = None
    choices: Sequence[Any] | Callable[[], Sequence[Any]] | None = None
    check: Callable[[Any], bool] | None = None
    label: str | None = None
    group: str | None = None
    show: Callable[[Any], str] | None = None
    # Whether the page may save it itself, through the preference route
    # (sifti.js does, for a dock's width as the person lets go of it).
    browser: bool = False

    def allows(self, value: Any) -> bool:
        """Whether `value` may be saved: JSON can hold it, and it's among the
        choices (else passes the check, else is of the default's type)."""
        try:
            json.dumps(value)
        except (TypeError, ValueError):
            return False
        if self.choices is not None:
            choices = self.choices() if callable(self.choices) else self.choices
            return value in list(choices)
        if self.check is not None:
            return bool(self.check(value))
        return _same_type(value, self.default)

    def shown(self, value: Any) -> str:
        """`value` as people read it."""
        if self.show is not None:
            return self.show(value)
        if isinstance(value, str):
            return value
        if isinstance(value, bool):
            return "on" if value else "off"
        return json.dumps(value, ensure_ascii=False)


def _same_type(value: Any, default: Any) -> bool:
    """Whether `value` has the default's type, as JSON sees types: any value
    for a default of None; numbers for a number (never a bool); lists for a
    list or a tuple (JSON brings tuples back as lists)."""
    if default is None:
        return True
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, int | float):
        return isinstance(value, int | float) and not isinstance(value, bool)
    if isinstance(default, list | tuple):
        return isinstance(value, list | tuple)
    return isinstance(value, type(default))


_registered: dict[str, Preference] = {}


def register_preferences(preferences: Mapping[str, Preference]) -> None:
    """Offer these preferences, {key: Preference}, added to (or replacing)
    those registered. Keys are the app's own; sifti's start "sifti."."""
    for key, spec in preferences.items():
        if not isinstance(key, str) or not key:
            raise ValueError(f"a preference's key is a non-empty string; got {key!r}")
        if not isinstance(spec, Preference):
            raise TypeError(f"{key!r} is not a Preference: {spec!r}")
    _registered.update(preferences)


def registered_preferences() -> dict[str, Preference]:
    """Every registered preference, {key: Preference}, in registration order."""
    return dict(_registered)


def _spec(key: str) -> Preference:
    try:
        return _registered[key]
    except KeyError:
        raise KeyError(
            f"no preference {key!r} is registered (register_preferences)",
        ) from None


def _saved() -> dict[str, Any]:
    """The current profile's saved preferences, whatever their keys."""
    owner = current_owner()
    if owner is None or _store is None:
        return {}
    return _store.preferences(owner)


def saved_preference(key: str) -> Any:
    """The current profile's saved value for `key`, if it's registered and
    still allowed; else None (nothing saved, no profile, or profiles not
    installed). For code that falls back to something else, as the theme
    falls back to its cookie."""
    spec = _registered.get(key)
    if spec is None:
        return None
    saved = _saved()
    if key in saved and spec.allows(saved[key]):
        return saved[key]
    return None


def preference(key: str) -> Any:
    """The current profile's value for `key`: saved, if still allowed; else
    the preference's default. KeyError for a key not registered."""
    spec = _spec(key)
    saved = _saved()
    if key in saved and spec.allows(saved[key]):
        return saved[key]
    return spec.default


def saved_preferences() -> dict[str, Any]:
    """The current profile's saved preferences that are registered and still
    allowed, {key: value}, in registration order."""
    saved = _saved()
    return {
        key: saved[key]
        for key, spec in _registered.items()
        if key in saved and spec.allows(saved[key])
    }


def set_preference(key: str, value: Any) -> bool:
    """Save the current profile's `key` (registered; ValueError for a value
    it doesn't allow). True once saved; False with no profile to save to
    (nobody signed in, without session profiles; or profiles not
    installed)."""
    spec = _spec(key)
    if not spec.allows(value):
        raise ValueError(f"{value!r} isn't allowed for the preference {key!r}")
    owner = current_owner()
    if owner is None or _store is None:
        return False
    _store.save_preference(owner, key, value)
    _prune_now_and_then()
    return True


def forget_preference(key: str) -> bool:
    """Forget the current profile's `key` (back to its default). False with
    no profile."""
    return forget_preferences([key])


def forget_preferences(keys: Iterable[str]) -> bool:
    """Forget some of the current profile's preferences. False with no
    profile."""
    owner = current_owner()
    if owner is None or _store is None:
        return False
    _store.forget_preferences(owner, list(keys))
    return True


def reset_preferences() -> bool:
    """Forget every preference the current profile saved, those no longer
    registered too: everything back to its default. False with no profile."""
    owner = current_owner()
    if owner is None or _store is None:
        return False
    _store.forget_preferences(owner, None)
    return True


def _prune_now_and_then() -> None:
    prune = getattr(_store, "prune_now_and_then", None)
    if prune is not None:
        prune(_session_days * 86400)


# ------------------------------------------------- sifti's own preferences


def _theme_choices() -> list[str]:
    from .theme import theme_names

    return theme_names()


def _show_theme(name: Any) -> str:
    try:
        from .mantine import theme_label
    except ImportError:  # without Mantine: the name as registered
        return str(name)
    return theme_label(str(name))


def _a_locale(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


THEME_PREFERENCE = "sifti.theme"
LANGUAGE_PREFERENCE = "sifti.language"
register_preferences(
    {
        # The theme a person chose (ThemeChooser), by its registered name;
        # None: the app's default.
        THEME_PREFERENCE: Preference(
            None,
            choices=_theme_choices,
            label="Theme",
            group="Display",
            show=_show_theme,
        ),
        # The language a person chose (set_user_locale); None: the browser's.
        LANGUAGE_PREFERENCE: Preference(
            None,
            check=_a_locale,
            label="Language",
            group="Display",
        ),
    },
)
