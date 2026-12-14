"""Users: who is using the app, for each request, from wherever the app
learns it.

sifti doesn't log anyone in. Signing in is the deployment's work (an
identity provider, oauth2-proxy, or a reverse proxy in front of the app):
a UI kit handling passwords or OAuth flows would take on a security
surface it shouldn't own, and every site's identity provider differs.
What sifti does is carry the answer: a resolver turns each request into a
User (or None), install_user runs it once per request, and current_user()
reads it anywhere in that request, the way current_locale() does.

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
        user_id = (headers.get(self.id_header) or "").strip()
        if not user_id:
            return None
        name = _header(headers, self.name_header) or user_id
        return User(id=user_id, name=name, email=_header(headers, self.email_header))


def _header(headers: Any, name: str | None) -> str | None:
    if not name:
        return None
    return (headers.get(name) or "").strip() or None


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
_logout_url: str | None = None


def current_user() -> User | None:
    """The user of this request (or of use_user's block), else the process's
    fixed user, else None: nobody signed in, or no user configured."""
    user = _current.get()
    return _process_user if user is _UNSET else user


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
    global _process_user
    _process_user = resolver.user if isinstance(resolver, FixedUser) else None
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
    global _process_user, _logout_url
    _process_user = None
    _logout_url = None


CURRENT: Any = object()  # a default meaning "current_user()": UserMenu, user_speaker
