"""Users: who is using the app, for each request, from wherever the app
learns it.

sifti doesn't log anyone in. Signing in is the deployment's work (an
identity provider, oauth2-proxy, or a reverse proxy in front of the app):
a UI kit handling passwords or OAuth flows would take on a security
surface it shouldn't own, and every site's identity provider differs.
What sifti does is carry the answer: a resolver turns each request into a
User (or None), install_user runs it once per request, and current_user()
reads it anywhere in that request, the way current_locale() does. A
background callback, which runs in another process with no request, gets
its request's user too: Dash copies the request's headers onto the
callback's context, and current_user() reads them there. An API route
(FastAPI's) gets its request's user the same way, through
install_route_users: as a dependency, user_of(), and from current_user().

Two resolvers come with sifti:
- fixed_user: one user for the whole process, named in settings. A
  single-user app, or development.
- header_user: the user a trusted proxy names in request headers. It
  trusts whatever arrives, so it belongs only behind a proxy that sets
  those headers itself (and strips any the browser sent): an app reachable
  any other way lets a visitor claim to be anyone.

A User's id is its identity, stable for the life of its records: what an
app attributes work to. A name changes; the id mustn't. The fixed user's id
is its name as a slug (user_slug) unless one is set, so a renamed user
needs an id set to keep their records. roles are carried, never
interpreted: what a role allows is the app's business.
"""

from __future__ import annotations

import contextlib
import contextvars
import functools
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class User:
    """Who is using the app: an id (stable, from the identity source; see
    the module's notes), a display name, and optionally an email, an
    avatar image's URL (initials are shown without one), roles, and
    anything else the app wants carried (extra)."""

    id: str
    name: str
    email: str | None = None
    image: str | None = None
    roles: tuple[str, ...] = ()
    # Not part of equality or hashing: a dict can't be hashed, and two
    # records of the same person differ only in what's carried.
    extra: Mapping[str, Any] = field(default_factory=dict, compare=False)

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("a user needs an id")
        if not self.name:
            raise ValueError("a user needs a name")


def user_slug(name: str) -> str:
    """A name as an id: lowercase, each run of anything but letters and
    digits one hyphen, none at either end ("Rosa Siftie" -> "rosa-siftie").
    Letters keep their accents ("José Núñez" -> "josé-núñez"): folding them
    to ASCII would give two people one id, and change ids an app already
    keeps."""
    spaced = "".join(char if char.isalnum() else " " for char in name)
    slug = "-".join(spaced.lower().split())
    if not slug:
        raise ValueError(f"a user's name needs a letter or digit; got {name!r}")
    return slug


# A resolver: the request (Flask's) in, its User out, or None for nobody.
Resolver = Callable[[Any], "User | None"]


@dataclass(frozen=True)
class FixedUser:
    """A resolver giving every request the same user: one user per process.
    Also the process's user outside requests (background jobs, scripts) once
    installed, since it doesn't depend on the request."""

    user: User

    def __call__(self, request: Any) -> User:
        return self.user


def fixed_user(
    name: str,
    *,
    id: str | None = None,
    email: str | None = None,
    image: str | None = None,
    roles: tuple[str, ...] = (),
) -> FixedUser:
    """One user for every request: a single-user app, or development. id:
    their stable id; default, their name as a slug (user_slug), so set it to
    keep their records when the name changes."""
    user = User(
        id=id or user_slug(name),
        name=name,
        email=email,
        image=image,
        roles=tuple(roles),
    )
    return FixedUser(user)


@dataclass(frozen=True)
class HeaderUser:
    """A resolver reading the user a trusted proxy names in request headers
    (see the module's notes: only behind such a proxy). No id header, or an
    empty one: nobody. The name defaults to the id."""

    id_header: str = "X-Forwarded-User"
    name_header: str | None = "X-Forwarded-Preferred-Username"
    email_header: str | None = "X-Forwarded-Email"

    def __call__(self, request: Any) -> User | None:
        headers = request.headers
        user_id = _header(headers, self.id_header)
        if not user_id:
            return None
        name = _header(headers, self.name_header) or user_id
        return User(id=user_id, name=name, email=_header(headers, self.email_header))


def _header(headers: Any, name: str | None) -> str | None:
    """A header's value, stripped, or None: found whatever the case of its
    name, as HTTP has it (a request's headers already ignore case; the copy a
    background callback gets is a plain dict, and HTTP/2 proxies send names
    in lowercase)."""
    if not name:
        return None
    value = headers.get(name)
    if value is None:
        wanted = name.lower()
        value = next(
            (found for key, found in headers.items() if key.lower() == wanted),
            None,
        )
    return (value or "").strip() or None


def header_user(
    *,
    id_header: str = "X-Forwarded-User",
    name_header: str | None = "X-Forwarded-Preferred-Username",
    email_header: str | None = "X-Forwarded-Email",
) -> HeaderUser:
    """The user a trusted proxy names in request headers (oauth2-proxy's
    header names by default). Only behind a proxy that sets these headers
    itself: see the module's notes."""
    return HeaderUser(
        id_header=id_header,
        name_header=name_header,
        email_header=email_header,
    )


# A request's user, set by install_user (or use_user). _UNSET, not None,
# when nothing set it: None means "nobody is signed in", a real answer
# that mustn't fall back to the process's user.
_UNSET: Any = object()
_current: contextvars.ContextVar[Any] = contextvars.ContextVar(
    "sifti_user",
    default=_UNSET,
)
# The fixed user, once installed: the answer outside any request.
_process_user: User | None = None
# The resolver install_user was given: for a background callback, which
# runs with no request but with a copy of its request's headers.
_resolver: Resolver | None = None
_logout_url: str | None = None


class _CopiedRequest:
    """What a resolver reads of a request, from the headers Dash copies
    onto a callback's context."""

    def __init__(self, headers: Mapping[str, str]) -> None:
        self.headers = headers


def _callback_headers() -> Mapping[str, str] | None:
    """The headers of the request that started this callback, as Dash
    copies them onto its context (background callbacks too, which run in
    another process with no request of their own). None outside a callback,
    or inside a request, whose user install_user has already set."""
    try:
        import flask

        if flask.has_request_context():
            return None
    except ImportError:
        pass
    try:
        from dash import callback_context

        headers = callback_context.headers
    except Exception:  # outside any callback, or a Dash without the copy
        return None
    return dict(headers) if headers else None


def current_user() -> User | None:
    """The user of this request (or of use_user's block); in a background
    callback, its request's user, from the headers Dash copies to it; else
    the process's fixed user; else None: nobody signed in, or no user
    configured."""
    user = _current.get()
    if user is not _UNSET:
        return user
    if _resolver is not None and not isinstance(_resolver, FixedUser):
        headers = _callback_headers()
        if headers is not None:
            return _resolver(_CopiedRequest(headers))
    return _process_user


@contextlib.contextmanager
def use_user(user: User | None) -> Iterator[User | None]:
    """Make `user` current inside the block (None: nobody), for tests,
    scripts, and background jobs, which run outside any request."""
    token = _current.set(user)
    try:
        yield user
    finally:
        _current.reset(token)


def install_user(server: Any, resolver: Resolver | None) -> None:
    """Give every request to a Dash app's server (app.server) its user, from
    `resolver`: set before each request (layouts and callbacks alike) and
    cleared after it, so one user never leaks into another's request on the
    same worker. A fixed user is also the process's user, outside requests.
    None: no users (current_user() is None)."""
    global _process_user, _resolver
    _process_user = resolver.user if isinstance(resolver, FixedUser) else None
    _resolver = resolver
    if resolver is None:
        return

    @server.before_request
    def _set_user() -> None:
        import flask

        flask.g.sifti_user_token = _current.set(resolver(flask.request))

    @server.teardown_request
    def _clear_user(_error: BaseException | None) -> None:
        import flask

        token = flask.g.pop("sifti_user_token", None)
        if token is not None:
            _current.reset(token)


# The server's attribute (server.state) holding its resolver, for user_of.
RESOLVER_ATTRIBUTE = "sifti_user_resolver"


class RouteUsers:
    """ASGI middleware giving each request to a FastAPI server its user,
    from `resolver`: set for the request's duration, so current_user()
    reads it anywhere in an API route (sync ones too, which run in a thread
    with a copy of the request's context), and cleared after it."""

    def __init__(self, app: Any, resolver: Resolver) -> None:
        self.app = app
        self.resolver = resolver

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        from starlette.requests import HTTPConnection

        token = _current.set(self.resolver(HTTPConnection(scope)))
        try:
            await self.app(scope, receive, send)
        finally:
            _current.reset(token)


def install_route_users(server: Any, resolver: Resolver | None) -> None:
    """Give every request to a FastAPI server (its API routes) its user,
    from `resolver`, as install_user does for a Dash app's: kept on the
    server for user_of(), and set for each request (RouteUsers) for
    current_user(). None: no users (user_of() and current_user() give
    None, or the process's fixed user outside requests). mount_dash calls
    it with the resolver its settings name."""
    state = getattr(server, "state", None)
    if state is not None:
        setattr(state, RESOLVER_ATTRIBUTE, resolver)
    if resolver is not None and hasattr(server, "add_middleware"):
        server.add_middleware(RouteUsers, resolver=resolver)


@functools.cache
def user_of() -> Callable[..., Any]:
    """A FastAPI dependency giving an API route its request's user (None:
    nobody), from its own server's resolver:

        CurrentUser = Annotated[User | None, Depends(user_of())]

        @router.get("/mine")
        def mine(user: CurrentUser): ...

    The same callable every time, so a test can replace it:
    server.dependency_overrides[user_of()] = lambda: User(id="rosa", ...).
    (That changes what routes are given; current_user() deeper down still
    reads the request: send the proxy's headers to change both.) On a
    server without users installed, current_user()'s answer."""
    from starlette.requests import Request

    def request_user(request: Request) -> User | None:
        state = getattr(request.app, "state", None)
        resolver = getattr(state, RESOLVER_ATTRIBUTE, _UNSET)
        if resolver is _UNSET:  # not installed: whatever's current
            return current_user()
        return resolver(request) if resolver is not None else None

    # The class itself, not the string this module's postponed annotations
    # make it: FastAPI resolves strings in this module, where it isn't.
    request_user.__annotations__["request"] = Request
    return request_user


def configure_users(*, logout_url: Any = _UNSET) -> None:
    """Set, for the whole app, what users' interface needs: logout_url, where
    Sign out goes (a proxy's sign-out address; None for no Sign out item).
    mount_dash sets it from its settings. Each call changes only what it's
    given."""
    global _logout_url
    if logout_url is not _UNSET:
        _logout_url = logout_url or None


def logout_url() -> str | None:
    """Where Sign out goes, or None for no Sign out item."""
    return _logout_url


def resolver_from(
    *,
    user: Any = None,
    user_header: str | None = None,
    user_name: str | None = None,
    user_id: str | None = None,
) -> Resolver | None:
    """The resolver an app asked for, given directly or by settings: a
    resolver or a User as given (a User is fixed), else the header resolver
    when a header is named, else the fixed user when a name is given, else
    None. The header wins over a name: a deployment behind a proxy may keep
    a development user's name in a shared .env file."""
    if isinstance(user, User):
        return FixedUser(user)
    if user is not None:
        return user
    if user_header:
        return header_user(id_header=user_header)
    if user_name:
        return fixed_user(user_name, id=user_id or None)
    return None


def _reset() -> None:
    """Forget the process's user and the logout address (for tests)."""
    global _process_user, _resolver, _logout_url
    _process_user = None
    _resolver = None
    _logout_url = None


CURRENT: Any = object()  # a default meaning "current_user()": UserMenu, user_speaker
