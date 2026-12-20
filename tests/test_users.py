"""Users: ids from names, the resolvers, and each request's user."""

import pytest

from sifti import users
from sifti.users import (
    FixedUser,
    HeaderUser,
    User,
    current_user,
    fixed_user,
    header_user,
    install_user,
    resolver_from,
    use_user,
    user_slug,
)


@pytest.fixture(autouse=True)
def no_process_user():
    """Each test starts, and leaves, with no process user or logout address:
    both are process-wide, so one test's would otherwise be another's."""
    users._reset()
    yield
    users._reset()


# --------------------------------------------------------------- ids


def test_a_names_slug_is_its_words_lowercased_and_hyphenated():
    assert user_slug("Rosa Siftie") == "rosa-siftie"
    assert user_slug("  O'Brien,  Pat ") == "o-brien-pat"  # every run: one hyphen
    assert user_slug("R2-D2") == "r2-d2"


def test_a_slug_keeps_accented_letters_as_they_are():
    # Folding to ASCII would change ids an app already keeps, and could give
    # two people one id.
    assert user_slug("José Núñez") == "josé-núñez"
    assert user_slug("Zoë Ångström") == "zoë-ångström"
    assert user_slug("王 小明") == "王-小明"


def test_a_slug_matches_the_rule_apps_already_keep_ids_by():
    # The rule an app's records were keyed by before sifti had users, as
    # written there: sifti's slug must give the same ids, or they'd split.
    def recorded_rule(name):
        return "-".join(
            "".join(char if char.isalnum() else " " for char in name).lower().split(),
        )

    names = [
        "Rosa Siftie",
        "José Núñez",
        "Ana-María  de la Cruz",
        "ÉLODIE   d'Arc",
        "user_42",
        "Straße 7",
        "İstanbul Ölçer",
    ]
    for name in names:
        assert user_slug(name) == recorded_rule(name), name


def test_a_name_without_letters_or_digits_has_no_slug():
    with pytest.raises(ValueError, match="letter or digit"):
        user_slug(" -- ")


def test_a_user_needs_an_id_and_a_name():
    with pytest.raises(ValueError, match="an id"):
        User(id="", name="Rosa Siftie")
    with pytest.raises(ValueError, match="a name"):
        User(id="rosa-siftie", name="")


def test_users_compare_by_who_they_are_not_by_what_they_carry():
    first = User(id="rosa-siftie", name="Rosa Siftie", extra={"team": "blue"})
    second = User(id="rosa-siftie", name="Rosa Siftie", extra={"team": "red"})
    assert first == second and hash(first) == hash(second)


# ---------------------------------------------------------- resolvers


def test_the_fixed_users_id_is_their_names_slug_unless_set():
    assert fixed_user("Rosa Siftie").user.id == "rosa-siftie"
    renamed = fixed_user("Rosa Siftie-Okafor", id="rosa-siftie")
    assert renamed.user.id == "rosa-siftie"  # records kept across a rename
    assert renamed.user.name == "Rosa Siftie-Okafor"
    assert renamed(object()) is renamed.user  # every request: the same user


class Request:
    """A request's headers, as a resolver reads them."""

    def __init__(self, **headers):
        self.headers = headers


def test_the_header_user_is_whoever_the_proxy_names():
    resolver = header_user()
    user = resolver(
        Request(
            **{
                "X-Forwarded-User": "u-1842",
                "X-Forwarded-Preferred-Username": "Rosa Siftie",
                "X-Forwarded-Email": "rosa@example.org",
            },
        ),
    )
    assert user == User(id="u-1842", name="Rosa Siftie", email="rosa@example.org")


def test_without_a_name_header_the_name_is_the_id():
    user = header_user()(Request(**{"X-Forwarded-User": "u-1842"}))
    assert user.name == "u-1842" and user.email is None


def test_without_the_id_header_nobody_is_signed_in():
    resolver = header_user(id_header="X-Remote-User")
    assert resolver(Request(**{"X-Forwarded-User": "u-1842"})) is None
    assert resolver(Request(**{"X-Remote-User": "  "})) is None  # empty: nobody


def test_settings_choose_the_header_over_a_name_and_a_name_over_nothing():
    chosen = resolver_from(user_header="X-Remote-User", user_name="Rosa Siftie")
    assert chosen == HeaderUser(id_header="X-Remote-User")
    chosen = resolver_from(user_name="Rosa Siftie", user_id="rosa")
    assert chosen == FixedUser(User(id="rosa", name="Rosa Siftie"))
    assert resolver_from() is None


def test_a_user_given_directly_is_the_fixed_user():
    rosa = User(id="rosa-siftie", name="Rosa Siftie")
    assert resolver_from(user=rosa) == FixedUser(rosa)
    resolver = header_user()
    assert resolver_from(user=resolver) is resolver  # a resolver, as given


# ------------------------------------------------------ each request


def test_outside_any_request_there_is_no_user_until_one_is_fixed():
    assert current_user() is None
    rosa = fixed_user("Rosa Siftie")
    install_user(_StandInServer(), rosa)
    assert current_user() == rosa.user  # background jobs, scripts
    install_user(_StandInServer(), None)  # no users again
    assert current_user() is None


def test_use_user_sets_a_user_for_its_block_and_restores_the_last():
    rosa = User(id="rosa-siftie", name="Rosa Siftie")
    install_user(_StandInServer(), FixedUser(rosa))
    pat = User(id="pat", name="Pat")
    with use_user(pat):
        assert current_user() == pat
        with use_user(None):
            assert current_user() is None  # nobody: not the process's user
        assert current_user() == pat
    assert current_user() == rosa


def test_each_request_gets_its_own_user_and_none_leaks_after():
    flask = pytest.importorskip("flask")
    server = flask.Flask("users-test")
    install_user(server, header_user())

    @server.route("/")
    def page():
        user = current_user()
        return user.id if user else "nobody"

    client = server.test_client()
    signed_in = client.get("/", headers={"X-Forwarded-User": "u-1842"})
    assert signed_in.get_data(as_text=True) == "u-1842"
    assert client.get("/").get_data(as_text=True) == "nobody"
    assert current_user() is None  # nothing leaked out of the requests


def test_a_header_users_app_has_no_user_outside_requests():
    # Unlike a fixed user, the header's user exists only in a request:
    # outside one, nobody, never a stale user from the last request.
    install_user(_StandInServer(), header_user())
    assert current_user() is None


def test_the_logout_address_is_set_once_for_the_app():
    assert users.logout_url() is None
    users.configure_users(logout_url="/oauth2/sign_out")
    users.configure_users()  # changes nothing it isn't given
    assert users.logout_url() == "/oauth2/sign_out"
    users.configure_users(logout_url="")
    assert users.logout_url() is None


class _StandInServer:
    """A Flask server's request hooks, unused: for installing a resolver
    without Flask."""

    def before_request(self, function):
        return function

    def teardown_request(self, function):
        return function


# ------------------------------------------------- background callbacks


def test_a_background_callback_gets_its_requests_user(monkeypatch):
    # A background callback runs with no request; Dash copies the request's
    # headers onto its context, as a plain dict.
    install_user(_StandInServer(), header_user())
    monkeypatch.setattr(
        users,
        "_callback_headers",
        lambda: {"X-Forwarded-User": "u-1842", "X-Forwarded-Email": "r@example.org"},
    )
    assert current_user() == User(id="u-1842", name="u-1842", email="r@example.org")


def test_header_names_are_found_whatever_their_case():
    # HTTP/2 proxies send names in lowercase, and the copied headers are a
    # plain dict, which doesn't ignore case as a request's headers do.
    user = header_user()(
        Request(
            **{
                "x-forwarded-user": "u-1842",
                "x-forwarded-preferred-username": "Rosa Siftie",
            },
        ),
    )
    assert user == User(id="u-1842", name="Rosa Siftie")


def test_a_background_callback_without_the_header_has_nobody(monkeypatch):
    install_user(_StandInServer(), header_user())
    monkeypatch.setattr(users, "_callback_headers", lambda: {"Accept": "*/*"})
    assert current_user() is None


def test_use_user_wins_over_a_callbacks_headers(monkeypatch):
    install_user(_StandInServer(), header_user())
    monkeypatch.setattr(users, "_callback_headers", lambda: {"X-Forwarded-User": "a"})
    pat = User(id="pat", name="Pat")
    with use_user(pat):
        assert current_user() == pat


def test_a_fixed_user_needs_no_headers(monkeypatch):
    rosa = fixed_user("Rosa Siftie")
    install_user(_StandInServer(), rosa)
    monkeypatch.setattr(users, "_callback_headers", lambda: {"X-Forwarded-User": "a"})
    assert current_user() == rosa.user  # one user per process, headers or not


def test_outside_any_callback_there_are_no_copied_headers():
    # No request and no callback: nothing to read, and no error.
    assert users._callback_headers() is None


# ------------------------------------------------------------- API routes


def asgi_request(app, headers=(), path="/mine"):
    """Starlette's request for `app`, as a route would get it."""
    from starlette.requests import Request

    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": path,
            "headers": [
                (name.lower().encode(), value.encode()) for name, value in headers
            ],
            "query_string": b"",
            "app": app,
        },
    )


def proxied_server():
    """A server whose routes' users come from a proxy's header."""
    from starlette.applications import Starlette

    server = Starlette()
    users.install_route_users(server, header_user())
    return server


def test_a_routes_user_is_whoever_its_servers_proxy_names():
    pytest.importorskip("starlette")
    server = proxied_server()
    request_user = users.user_of()
    rosa = request_user(asgi_request(server, [("X-Forwarded-User", "rosa")]))
    assert rosa == User(id="rosa", name="rosa")
    assert request_user(asgi_request(server)) is None  # no header: nobody


def test_user_of_is_one_dependency_so_tests_can_override_it():
    pytest.importorskip("starlette")
    from starlette.requests import Request

    assert users.user_of() is users.user_of()
    # FastAPI is given the class, not the string `from __future__` makes.
    assert users.user_of().__annotations__["request"] is Request


def test_a_server_without_users_installed_gives_the_current_user():
    pytest.importorskip("starlette")
    from starlette.applications import Starlette

    bare = Starlette()
    with use_user(User(id="sam", name="Sam")):
        assert users.user_of()(asgi_request(bare)).id == "sam"
    nobody = Starlette()
    users.install_route_users(nobody, None)  # installed: no users
    assert users.user_of()(asgi_request(nobody)) is None


def run_to_end(coroutine):
    """A coroutine that never waits, run to its end without an event loop:
    anyio.run can't start one in a thread already running one (the
    browser tests' Playwright leaves its loop running in pytest's)."""
    try:
        coroutine.send(None)
    except StopIteration as finished:
        return finished.value
    raise AssertionError("the coroutine waited on something")


def test_each_routes_request_sets_its_user_and_none_leaks_after():
    seen = []

    async def route(scope, receive, send):
        # What current_user() says inside the request.
        seen.append(current_user())

    middleware = users.RouteUsers(route, header_user())
    for headers in ([(b"x-forwarded-user", b"rosa")], []):
        scope = {"type": "http", "headers": headers, "path": "/mine"}
        run_to_end(middleware(scope, None, None))
        assert current_user() is None  # cleared after each
    run_to_end(middleware({"type": "lifespan"}, None, None))  # passed straight on
    assert [user.id if user else None for user in seen] == ["rosa", None, None]
