"""Profiles (sifti.profile): each person's preferences, kept in a store
shared by every process, for a signed-in user or, with nobody signed in, a
session profile of the browser's own; unknown values ignored; the theme and
language read from them first."""

import hashlib
import sqlite3
import types

import pytest

from sifti import profile as profiles
from sifti import theme as themes
from sifti import users
from sifti.profile import (
    LANGUAGE_PREFERENCE,
    MIGRATIONS,
    SCHEMA_VERSION,
    SESSION_COOKIE,
    THEME_PREFERENCE,
    MemoryProfileStore,
    Owner,
    Preference,
    SqliteProfileStore,
    current_owner,
    forget_preference,
    install_profile,
    preference,
    register_preferences,
    reset_preferences,
    saved_preference,
    saved_preferences,
    set_preference,
    use_owner,
)
from sifti.users import User, header_user, install_user, use_user

ROSA = Owner("user", "rosa-siftie")
PAT = Owner("user", "pat")


@pytest.fixture(autouse=True)
def clean_profiles():
    """Each test starts with no profiles installed and sifti's own
    preferences alone registered, and leaves it so."""
    registered = dict(profiles._registered)
    profiles._reset()
    yield
    profiles._reset()
    profiles._registered.clear()
    profiles._registered.update(registered)
    users._reset()


@pytest.fixture
def store():
    """A memory store, installed, with session profiles off (no Flask)."""
    made = MemoryProfileStore()
    install_profile(_StandInServer(), store=made, session_profiles=False)
    register_preferences(
        {
            "flows.edge_labels": Preference(
                "hover",
                choices=("always", "hover", "off"),
                label="Edge labels",
                group="Display",
            ),
            "flows.zoom": Preference(1.0, label="Zoom"),
        },
    )
    return made


# ----------------------------------------------------------------- the store


def test_a_new_store_is_at_the_schema_s_latest_version(tmp_path):
    path = tmp_path / "data" / "profiles.sqlite"  # its folder is made
    SqliteProfileStore(path)
    with sqlite3.connect(path) as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        tables = {
            name
            for (name,) in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'",
            )
        }
        journal = connection.execute("PRAGMA journal_mode").fetchone()[0]
    assert version == SCHEMA_VERSION == MIGRATIONS[-1][0]
    assert {"owners", "preferences", "pins", "recent"} <= tables
    assert journal == "wal"  # readers carry on while another process writes


def test_a_store_newer_than_this_sifti_is_refused(tmp_path):
    path = tmp_path / "profiles.sqlite"
    SqliteProfileStore(path)
    with sqlite3.connect(path) as connection:
        connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
    with pytest.raises(RuntimeError, match="upgrade sifti"):
        SqliteProfileStore(path)


def test_two_stores_on_one_file_see_each_other_s_changes(tmp_path):
    # As two processes would: a web worker and a background callback's.
    path = tmp_path / "profiles.sqlite"
    first, second = SqliteProfileStore(path), SqliteProfileStore(path)
    first.save_preference(ROSA, "flows.zoom", 1.5)
    assert second.preferences(ROSA) == {"flows.zoom": 1.5}
    second.forget_preferences(ROSA, ["flows.zoom"])
    assert first.preferences(ROSA) == {}


def test_values_keep_their_json_and_owners_their_own():
    made = MemoryProfileStore()
    made.save_preference(ROSA, "layout", {"docks": ["chat"], "width": 480})
    made.save_preference(PAT, "layout", None)
    made.save_preference(ROSA, "layout", {"docks": [], "width": 360})  # replaced
    assert made.preferences(ROSA) == {"layout": {"docks": [], "width": 360}}
    assert made.preferences(PAT) == {"layout": None}
    made.forget_preferences(ROSA, None)
    assert made.preferences(ROSA) == {}
    assert made.preferences(PAT) == {"layout": None}


def test_idle_session_profiles_are_pruned_and_users_never(monkeypatch):
    made = MemoryProfileStore()
    session = Owner("session", "0" * 64)
    made.save_preference(session, "flows.zoom", 2.0)
    made.save_preference(ROSA, "flows.zoom", 3.0)
    later = profiles.time.time() + 8 * 86400
    monkeypatch.setattr(profiles.time, "time", lambda: later)
    assert made.prune_sessions(7 * 86400) == 1
    assert made.preferences(session) == {}
    assert made.preferences(ROSA) == {"flows.zoom": 3.0}


# ---------------------------------------------------------- preferences


def test_what_a_preference_allows():
    choice = Preference("hover", choices=("always", "hover", "off"))
    assert choice.allows("off") and not choice.allows("sometimes")
    later = Preference(None, choices=lambda: ["light", "dark"])
    assert later.allows("dark") and not later.allows("sepia")
    checked = Preference(0, check=lambda value: value in (0, 1, 2))
    assert checked.allows(2) and not checked.allows(3)
    number = Preference(1.0)
    assert number.allows(2) and number.allows(0.5)
    assert not number.allows(True)  # a bool isn't a number here
    assert not number.allows("1.0")
    assert Preference(False).allows(True) and not Preference(False).allows(1)
    assert Preference([]).allows(["a"]) and Preference(()).allows(["a"])
    assert Preference(None).allows({"any": ["json"]})
    assert not Preference(None).allows({1, 2})  # JSON can't hold a set


def test_a_preference_reads_as_people_read_it():
    assert Preference(True).shown(False) == "off"
    assert Preference(1.0).shown(1.5) == "1.5"
    assert Preference("x", show=str.upper).shown("hover") == "HOVER"


def test_keys_are_strings_and_specs_preferences():
    with pytest.raises(ValueError, match="non-empty string"):
        register_preferences({"": Preference()})
    with pytest.raises(TypeError, match="not a Preference"):
        register_preferences({"flows.zoom": 1.0})


def test_a_preference_is_its_default_until_saved(store):
    with use_owner(ROSA):
        assert preference("flows.edge_labels") == "hover"
        assert set_preference("flows.edge_labels", "always") is True
        assert preference("flows.edge_labels") == "always"
        assert saved_preference("flows.edge_labels") == "always"
        assert saved_preferences() == {"flows.edge_labels": "always"}
    with use_owner(PAT):  # one person's choice is theirs alone
        assert preference("flows.edge_labels") == "hover"
        assert saved_preference("flows.edge_labels") is None


def test_a_value_not_allowed_is_refused_and_an_unregistered_key_too(store):
    with use_owner(ROSA):
        with pytest.raises(ValueError, match="isn't allowed"):
            set_preference("flows.edge_labels", "sometimes")
        with pytest.raises(KeyError, match="register_preferences"):
            set_preference("flows.retired", 1)
        with pytest.raises(KeyError):
            preference("flows.retired")
        assert saved_preference("flows.retired") is None  # never an error


def test_what_s_no_longer_known_is_ignored_and_kept_until_reset(store):
    # Saved under an older version of the app: a key it stopped registering,
    # and a value it no longer allows.
    store.save_preference(ROSA, "flows.retired", "yes")
    store.save_preference(ROSA, "flows.edge_labels", "sometimes")
    with use_owner(ROSA):
        assert preference("flows.edge_labels") == "hover"  # the default
        assert saved_preferences() == {}
        assert set(store.preferences(ROSA)) == {"flows.retired", "flows.edge_labels"}
        assert reset_preferences() is True
    assert store.preferences(ROSA) == {}


def test_forgetting_one_preference_brings_back_its_default(store):
    with use_owner(ROSA):
        set_preference("flows.edge_labels", "off")
        set_preference("flows.zoom", 2)
        assert forget_preference("flows.edge_labels") is True
        assert saved_preferences() == {"flows.zoom": 2}


def test_without_a_profile_nothing_is_saved(store):
    with use_owner(None):
        assert set_preference("flows.zoom", 2.0) is False
        assert forget_preference("flows.zoom") is False
        assert reset_preferences() is False
        assert preference("flows.zoom") == 1.0
    profiles._reset()  # profiles not installed at all: no owner
    with use_user(User(id="rosa-siftie", name="Rosa")):
        assert current_owner() is None
        assert preference("flows.zoom") == 1.0


def test_a_signed_in_user_s_profile_is_keyed_by_their_id(store):
    with use_user(User(id="u-1842", name="Rosa Siftie")):
        assert current_owner() == Owner("user", "u-1842")
        set_preference("flows.zoom", 2.0)
    assert store.preferences(Owner("user", "u-1842")) == {"flows.zoom": 2.0}


def test_sifti_registers_its_theme_and_language():
    registered = profiles.registered_preferences()
    assert registered[THEME_PREFERENCE].allows("dark")
    assert not registered[THEME_PREFERENCE].allows("retired")
    assert registered[LANGUAGE_PREFERENCE].allows("es")
    assert not registered[LANGUAGE_PREFERENCE].allows("")


# --------------------------------------------------- requests, with Flask


def _app(**options):
    """A Flask app with users (a proxy's header) and profiles in memory."""
    flask = pytest.importorskip("flask")
    server = flask.Flask("profile-test")
    install_user(server, header_user())
    store = install_profile(server, store=MemoryProfileStore(), **options)

    @server.route("/whose")
    def whose():
        owner = current_owner()
        return f"{owner.kind}:{owner.id}" if owner else "nobody"

    @server.route("/save/<int:zoom>")
    def save(zoom):
        return str(set_preference("flows.zoom", float(zoom)))

    @server.route("/zoom")
    def zoom():
        return str(preference("flows.zoom"))

    register_preferences({"flows.zoom": Preference(1.0)})
    return server, store


def test_a_browser_with_nobody_signed_in_gets_a_session_profile():
    server, store = _app()
    client = server.test_client()
    first = client.get("/whose")
    owner = first.get_data(as_text=True)
    cookie = client.get_cookie(SESSION_COOKIE)
    assert cookie is not None and cookie.http_only
    token = cookie.value
    # This request's profile already, and the next request's the same one.
    assert owner == "session:" + hashlib.sha256(token.encode()).hexdigest()
    assert client.get("/whose").get_data(as_text=True) == owner
    client.get("/save/3")
    assert client.get("/zoom").get_data(as_text=True) == "3.0"
    # The store keeps the token's hash, never the token.
    kept = store._connection().execute("SELECT id FROM owners").fetchall()
    assert kept == [(owner.split(":", 1)[1],)]
    assert token not in str(kept)
    # Another browser: a profile of its own.
    assert server.test_client().get("/zoom").get_data(as_text=True) == "1.0"


def test_a_signed_in_user_gets_no_session_cookie():
    server, _store = _app()
    client = server.test_client()
    answer = client.get("/whose", headers={"X-Forwarded-User": "u-1842"})
    assert answer.get_data(as_text=True) == "user:u-1842"
    assert client.get_cookie(SESSION_COOKIE) is None


def test_without_session_profiles_nobody_signed_in_has_none():
    server, _store = _app(session_profiles=False)
    client = server.test_client()
    assert client.get("/whose").get_data(as_text=True) == "nobody"
    assert client.get_cookie(SESSION_COOKIE) is None
    assert client.get("/save/3").get_data(as_text=True) == "False"


def test_a_background_callback_finds_its_browser_s_profile(monkeypatch, store):
    profiles._session_profiles = True
    token = "a-browser-token"
    monkeypatch.setattr(
        users,
        "_callback_headers",
        lambda: {"Cookie": f"{SESSION_COOKIE}={token}; other=1"},
    )
    expected = hashlib.sha256(token.encode()).hexdigest()
    assert current_owner() == Owner("session", expected)


def test_the_profile_s_theme_and_language_win_over_their_cookies(monkeypatch):
    flask = pytest.importorskip("flask")
    from sifti import i18n

    monkeypatch.setattr(themes, "_theme_cookie", None)  # put back after
    server = flask.Flask("profile-theme-test")
    install_user(server, header_user())
    install_profile(server, store=MemoryProfileStore())
    i18n.install_locale(server)
    themes.install_theme(server)

    @server.route("/drawn")
    def drawn():
        return f"{themes.current_theme().app.name}/{i18n.current_locale()}"

    @server.route("/choose")
    def choose():
        set_preference(THEME_PREFERENCE, "dark")
        set_preference(LANGUAGE_PREFERENCE, "es")
        return "ok"

    client = server.test_client()
    signed_in = {"X-Forwarded-User": "u-1842"}
    client.set_cookie(themes.THEME_COOKIE, "light")
    client.set_cookie(i18n.DEFAULT_COOKIE, "ja")
    assert client.get("/drawn", headers=signed_in).get_data(as_text=True) == (
        "light/ja"
    )
    client.get("/choose", headers=signed_in)
    assert client.get("/drawn", headers=signed_in).get_data(as_text=True) == ("dark/es")
    # Nobody signed in, this browser's own profile has no choice: the cookies.
    assert client.get("/drawn").get_data(as_text=True) == "light/ja"


def test_data_path_finds_the_app_s_data(tmp_path, monkeypatch):
    from sifti.server import data_path

    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    root = tmp_path / "app"
    # No data_dir: the root.
    assert data_path("profiles.sqlite", root=root) == root / "profiles.sqlite"
    assert data_path(root=root) == root
    # A relative data_dir, from the root; an absolute one, as given; ~ too.
    relative = types.SimpleNamespace(data_dir="../data")
    assert data_path("p.sqlite", settings=relative, root=root) == (
        root / ".." / "data" / "p.sqlite"
    )
    outside = types.SimpleNamespace(data_dir=str(tmp_path / "var"))
    assert data_path("p.sqlite", settings=outside, root=root) == (
        tmp_path / "var" / "p.sqlite"
    )
    assert data_path("p.sqlite", root=root, data_dir="~/state") == (
        tmp_path / "home" / "state" / "p.sqlite"
    )
    # Given wins over the settings, None included.
    assert data_path("p.sqlite", settings=outside, root=root, data_dir=None) == (
        root / "p.sqlite"
    )
    # An absolute name ignores both.
    assert data_path(tmp_path / "x.sqlite", settings=outside, root=root) == (
        tmp_path / "x.sqlite"
    )


def test_a_relative_profile_path_is_found_in_data_dir(tmp_path):
    pytest.importorskip("flask")
    import flask

    from sifti import server as sifti_server

    app = flask.Flask("profile-data-dir-test")
    settings = types.SimpleNamespace(
        data_dir=str(tmp_path / "state"),
        profile_path="profiles.sqlite",
        session_profiles=False,
    )
    folder = sifti_server.data_path(settings=settings, root=tmp_path / "app")
    sifti_server._install_profiles(app, None, settings, folder)
    # Outside the app's tree, its folder made for it.
    assert (tmp_path / "state" / "profiles.sqlite").exists()
    assert not (tmp_path / "app").exists()


def test_mount_dash_s_profiles_come_from_settings(tmp_path):
    pytest.importorskip("flask")
    import flask

    from sifti import server as sifti_server

    app = flask.Flask("profile-settings-test")
    settings = types.SimpleNamespace(
        profile_path="data/profiles.sqlite",
        session_profiles=False,
        session_profile_days=2,
    )
    sifti_server._install_profiles(app, None, settings, tmp_path)
    store = profiles.profile_store()
    assert isinstance(store, SqliteProfileStore)
    assert (tmp_path / "data" / "profiles.sqlite").exists()  # beside the app
    assert profiles._session_profiles is False
    assert profiles._session_days == 2.0
    # No path in the settings: in memory, with a warning.
    sifti_server._install_profiles(app, None, types.SimpleNamespace(), tmp_path)
    assert profiles.profile_store().memory


class _StandInServer:
    """A Flask server's request hooks, unused: for installing profiles
    without Flask."""

    def before_request(self, function):
        return function

    def after_request(self, function):
        return function

    def teardown_request(self, function):
        return function


# ------------------------------------------------------------------ pins


def test_pins_are_kept_by_space_latest_first(store, monkeypatch):
    clock = iter(range(1000, 2000))
    monkeypatch.setattr(profiles.time, "time", lambda: float(next(clock)))
    space = {"name": "corpus-a"}
    profiles._space = lambda: space["name"]
    with use_owner(ROSA):
        assert profiles.pin("statement", "s-1", "First") is True
        profiles.pin("statement", "s-2", "Second")
        profiles.pin("source", "d-9", "A report")
        found = profiles.pins("statement")
        assert [(pin.item, pin.title) for pin in found] == [
            ("s-2", "Second"),
            ("s-1", "First"),
        ]
        assert profiles.is_pinned("statement", "s-1")
        assert profiles.pinned_items("source") == {"d-9"}
        space["name"] = "corpus-b"  # another corpus: pins of its own
        assert profiles.pins() == []
        space["name"] = "corpus-a"
        assert profiles.unpin("statement", "s-1") is True
        assert not profiles.is_pinned("statement", "s-1")
    with use_owner(PAT):  # private to each person
        assert profiles.pins() == []


def test_pinning_again_keeps_the_time_and_refreshes_the_title(store, monkeypatch):
    clock = iter(range(10, 100, 10))  # each reading of the clock, later
    monkeypatch.setattr(profiles.time, "time", lambda: float(next(clock)))
    with use_owner(ROSA):
        profiles.pin("statement", "s-1", "Old words")
        (first,) = profiles.pins()
        profiles.pin("statement", "s-1", "New words")
        (again,) = profiles.pins()
    assert (first.title, again.title) == ("Old words", "New words")
    assert again.pinned == first.pinned  # when it was first pinned


def test_pinned_rows_first_or_alone(store):
    rows = [{"id": "a"}, {"id": "b"}, {"id": "c"}, {"id": "d"}]
    with use_owner(ROSA):
        profiles.pin("tool", "c")
        profiles.pin("tool", "a")
        assert [row["id"] for row in profiles.pinned_first(rows, kind="tool")] == [
            "a",
            "c",
            "b",
            "d",
        ]
        only = profiles.pinned_only(rows, kind="tool", key=lambda row: row["id"])
        assert [row["id"] for row in only] == ["a", "c"]
    with use_owner(None):  # no profile: nothing pinned, nothing saved
        assert profiles.pinned_first(rows, kind="tool") == rows
        assert profiles.pin("tool", "a") is False


def test_the_pins_route_pins_for_the_requests_profile():
    server, store = _app()
    client = server.test_client()
    signed_in = {"X-Forwarded-User": "u-1842", profiles.PINS_HEADER: "1"}
    answer = client.post(
        profiles.PINS_ROUTE,
        json={"kind": "statement", "item": "s-1", "title": "Words", "on": True},
        headers=signed_in,
    )
    assert answer.status_code == 200 and answer.get_json() == {"on": True}
    (found,) = store.pins(Owner("user", "u-1842"), "", None)
    assert (found.kind, found.item, found.title) == ("statement", "s-1", "Words")
    client.post(
        profiles.PINS_ROUTE,
        json={"kind": "statement", "item": "s-1", "on": False},
        headers=signed_in,
    )
    assert store.pins(Owner("user", "u-1842"), "", None) == []


def test_the_pins_route_wants_its_header_and_a_pin():
    server, store = _app()
    client = server.test_client()
    pin = {"kind": "statement", "item": "s-1", "on": True}
    headers = {"X-Forwarded-User": "u-1842"}
    # Without the header (a form on another site could send this): refused.
    assert client.post(profiles.PINS_ROUTE, json=pin, headers=headers).status_code == (
        400
    )
    headers[profiles.PINS_HEADER] = "1"
    bad = client.post(profiles.PINS_ROUTE, json={"kind": 3}, headers=headers)
    assert bad.status_code == 400
    assert store.pins(Owner("user", "u-1842"), "", None) == []


def test_the_pins_route_refuses_with_no_profile():
    server, _store = _app(session_profiles=False)
    answer = server.test_client().post(
        profiles.PINS_ROUTE,
        json={"kind": "statement", "item": "s-1", "on": True},
        headers={profiles.PINS_HEADER: "1"},
    )
    assert answer.status_code == 403


def test_pins_without_a_profile_are_hidden_or_disabled():
    assert profiles.pins_without_profile() == "hide"
    install_profile(
        _StandInServer(),
        store=MemoryProfileStore(),
        pins_without_profile="disable",
    )
    assert profiles.pins_without_profile() == "disable"
    with pytest.raises(ValueError, match="hide"):
        install_profile(_StandInServer(), pins_without_profile="grey")


# ----------------------------------------------------------- recent work


def test_recent_work_moves_to_the_top_and_keeps_the_latest(store, monkeypatch):
    clock = iter(range(1000, 2000))
    monkeypatch.setattr(profiles.time, "time", lambda: float(next(clock)))
    monkeypatch.setattr(profiles, "RECENT_KEEP", 3)
    with use_owner(ROSA):
        for ref in ("a", "b", "c"):
            profiles.note_recent("session", ref, title=ref.upper(), href=f"/s/{ref}")
        profiles.note_recent("session", "a")  # opened again: to the top
        assert [entry.ref for entry in profiles.recent()] == ["a", "c", "b"]
        (top,) = profiles.recent(limit=1)
        assert (top.title, top.href) == ("A", "/s/a")  # kept when not given
        profiles.note_recent("context", "d", title="D")  # a fourth: b goes
        assert [entry.ref for entry in profiles.recent()] == ["d", "a", "c"]
        assert [entry.ref for entry in profiles.recent("session")] == ["a", "c"]
        assert profiles.forget_recent([("session", "a")]) is True
        assert [entry.ref for entry in profiles.recent()] == ["d", "c"]
        profiles.forget_recent()
        assert profiles.recent() == []
    with use_owner(None):
        assert profiles.note_recent("session", "x") is False
        assert profiles.recent() == []
