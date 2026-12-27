"""A web server for Dash apps: FastAPI hosting Dash, run by uvicorn.

    from sifti.server import ServerSettings, create_server, mount_dash, run

    class Settings(ServerSettings):  # the app's own settings, extending these
        model_config = SettingsConfigDict(env_prefix="myapp_")
        service_url: str = "http://localhost:9000"

    settings = Settings()

    def create_app():
        server = create_server(settings=settings, status={"version": VERSION})
        mount_dash(server, settings=settings, root=APP_DIR)
        return server

    if __name__ == "__main__":
        run("app:create_app", settings=settings)

FastAPI serves an app's API routes and a /status route; Dash serves its
pages, mounted inside. Needs `pip install 'sifti[server]'`. Every helper
takes its values from `settings=` (a ServerSettings, or any object with the
same fields), and explicit arguments win over it.

Routes: Starlette matches routes in the order they were added, and Dash
mounted at "/" matches everything. So add API routes to the server *before*
mounting Dash at "/" (or mount Dash under a path, like "/app").
"""

from __future__ import annotations

import functools
import importlib.util
import logging
import os
import platform
import secrets
import sys
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypeVar, overload

from ._optional import require
from .lifecycle import (
    GRACEFUL_SHUTDOWN,
    PARENT_VARIABLE,
    SHUTDOWN_GRACE,
    bound_job,
    exit_after_lifespan,
    load_plotly,
    watch_reloader,
)

logger = logging.getLogger("sifti")

# The secret key's environment variable, read when none is given.
SECRET_KEY_VARIABLE = "SIFTI_SECRET_KEY"


class _FromSettings:
    """A helper argument's default: take the value from settings (or else the
    helper's own default). A marker, since None is a meaningful value: pages=None
    asks for a single page."""

    def __repr__(self) -> str:
        return "FROM_SETTINGS"


FROM_SETTINGS: Any = _FromSettings()


def create_server(
    title: Any = FROM_SETTINGS,
    *,
    settings: Any = None,
    version: Any = FROM_SETTINGS,
    description: str | None = None,
    status: Mapping[str, Any] | Callable[[], Mapping[str, Any]] | None = None,
    status_route: str | None = "/status",
    handle_errors: bool = True,
    shutdown_grace: float | None = SHUTDOWN_GRACE,
) -> Any:
    """A FastAPI server, with a status route.

    The status route answers quickly, without touching the app's heavier
    parts (load balancers and container platforms probe it): "ok", the
    title, when the server started, and its uptime, plus `status` (a dict,
    or a function returning one, for live values). It never includes
    settings unless given them: settings often hold keys and credentials.
    status_route=None leaves it out.

    handle_errors: report routes' unexpected errors safely (see
    add_error_handler), with tracebacks only when settings' debug is on.

    version: the app's version (from settings unless given; see
    package_version), in /status and the API docs. Only the app's: listing
    every library's exact version on a public route would help anyone
    looking for known vulnerabilities (an app can add them via status=).

    With settings holding features, enabled_features() is set here already,
    so features can gate API routers, which go in before mount_dash.

    shutdown_grace: seconds after the server shuts down before threads
    still running are logged, with their stacks, and the process exits
    without them (sifti.lifecycle), so a hung request can't keep the port;
    None to wait on them as Python does. In a reloader's serving process,
    the process also exits once the reloader is gone.
    """
    fastapi = require("fastapi", extra="server")
    if settings is not None and getattr(settings, "features", None) is not None:
        # Known now, so API routers can be gated before Dash is mounted.
        _set_enabled_features(feature_list(settings.features))
    title = chosen(title, settings, "title", None)
    if not title:
        raise ValueError("create_server needs a title (or settings with one)")
    version = chosen(version, settings, "version", None)
    server = fastapi.FastAPI(
        title=title,
        description=description or "",
        **({"version": version} if version else {}),
    )
    started = time.time()
    if status_route:

        @server.get(
            status_route,
            summary="Get the server's status.",
            description="Whether the server is up, since when, and app details.",
        )
        async def get_status() -> dict[str, Any]:
            extra = status() if callable(status) else status
            versioned = {"version": version} if version else {}
            return status_payload(title, started, {**versioned, **dict(extra or {})})

    if handle_errors:
        add_error_handler(server, settings=settings)
    exit_after_lifespan(server, shutdown_grace)
    watch_reloader()  # a reloader's serving process: gone with the reloader
    return server


def add_error_handler(
    server: Any,
    *,
    settings: Any = None,
    show_traceback: Any = FROM_SETTINGS,
    log: logging.Logger | None = None,
) -> None:
    """Answer routes' unexpected errors safely: status 500 with FastAPI's
    error shape, {"detail": "ValueError: ... (error 3f9a2c1b)", "error_id":
    "3f9a2c1b"}, and the full trace in the server's log under that id, so a
    report from a user leads straight to it. The trace goes to the caller too
    only with show_traceback (default: settings' debug): traces reveal file
    paths, code, and sometimes values from inside it.

    HTTPExceptions are untouched (FastAPI answers them first), so deliberate
    errors keep their status and message. create_server adds this itself
    (handle_errors=True).
    """
    responses = require("fastapi.responses", extra="server")
    show = bool(chosen(show_traceback, settings, "debug", False))
    record = log or logger

    @server.exception_handler(Exception)
    async def unexpected_error(request: Any, error: Exception) -> Any:
        error_id = new_error_id()
        record.error(
            "error %s in %s %s",
            error_id,
            request.method,
            request.url.path,
            exc_info=error,
        )
        body = error_body(error, error_id=error_id, show_traceback=show)
        return responses.JSONResponse(body, status_code=500)


def mount_dash(
    server: Any,
    route: str = "/",
    *,
    settings: Any = None,
    title: Any = FROM_SETTINGS,
    root: str | Path | None = None,
    assets: Any = FROM_SETTINGS,
    pages: Any = FROM_SETTINGS,
    layout: Any = None,
    stylesheets: Sequence[str | dict[str, Any]] = (),
    background: Any = True,
    cache_dir: Any = FROM_SETTINGS,
    data_dir: Any = FROM_SETTINGS,
    secret_key: Any = FROM_SETTINGS,
    debug: Any = FROM_SETTINGS,
    react_version: str | None = "auto",
    locale: bool = True,
    themes: bool = True,
    features: Any = FROM_SETTINGS,
    resources: Any = None,
    routers: Sequence[Any] = (),
    callbacks: Sequence[Any] = (),
    attachment_store: Any = None,
    attachment_max_size: int | None = None,
    user: Any = FROM_SETTINGS,
    logout_url: Any = FROM_SETTINGS,
    profiles: bool = True,
    profile_store: Any = None,
    profile_space: Any = None,
    **dash_options: Any,
) -> Any:
    """A Dash app, set up as sifti's components need, mounted in `server` at
    `route`; returns the Dash app.

    root: where the app lives; `assets`, `pages`, and `cache_dir` are found
    from there (searching upward), unless absolute. Default: the working
    directory. Pass your app's own directory (Path(__file__).parent) to be
    independent of where the server is started.
    pages: the pages directory (Dash pages), or None for a single page.
    layout: the app's layout (a component, or a function returning one);
    wrapped in Mantine's provider unless it is one. Default, with pages: the
    pages, in an app shell, with notifications (without pages, a layout is
    needed).
    stylesheets: added to Mantine's own (all of them, always).
    background: the background callback manager: True for diskcache in
    cache_dir (fine for one machine; use Celery for several), a manager of
    your own, or False for none.
    secret_key: Flask's, for anything signed (sessions). Default: the
    SIFTI_SECRET_KEY environment variable, else a random one, with a warning:
    a random key changes on every restart and differs between workers.
    react_version: React's version for Dash's renderer. "auto": 19.2.4 when
    Mantine Components 3 or later is installed (it requires React 19, which
    Dash 4.5 serves only when asked), unless the REACT_VERSION environment
    variable already says; a version to use exactly that; None for Dash's
    default. Set through a private Dash function, with a warning when this
    Dash lacks it.
    locale: per-user translations (sifti.i18n.install_locale).
    themes: per-user themes (sifti.theme.install_theme): each request drawn
    in the theme its user chose (sifti.mantine.ThemeChooser), and Mantine's
    own controls in that theme's light or dark scheme.
    features: the enabled features' names. pages/<feature>/ holds a
    feature's pages, imported only when it's enabled (other folders' files
    are never run); pages directly in pages/ are always on. Features needn't
    be pages: those without a folder are logged at startup. enabled_features()
    tells the app which are on. None (the default, unless settings say
    otherwise): Dash imports the whole pages folder itself.
    resources: what the app built once for its pages and callbacks to share
    (a corpus's manager, service clients, ...: any object, typically a
    dataclass of the app's), kept on the Dash app before its pages are
    imported; app_resources() returns it, and, in API routes, the
    dependency resources_of(); also on the server (server.state).
    callbacks: the app's callback sets (sifti.callbacks.Callbacks), installed
    into this app alone, each callback running with `resources`.
    routers: FastAPI APIRouters with the app's API routes, included in
    `server` just before Dash is mounted (Dash at "/" answers every path
    added after it). Their routes see the app's resources (resources_of)
    and each request's user (user_of, current_user).
    attachment_store: where chat attachments are kept (an AttachmentStore;
    default: a FolderStore in cache_dir/attachments, files expiring a day
    after last use), signed with the secret key. attachment_max_size: the
    largest file accepted, in bytes (default 25 MB), checked on the server.
    user: who uses the app (sifti.users): a resolver (fixed_user,
    header_user, or the app's own), a User (the same one for every
    request), or None for no users. From settings unless given: user_header
    names a trusted proxy's header, else user_name (and user_id) a fixed
    user. logout_url: where UserMenu's Sign out goes (none without it).
    profiles: keep each person's profile (sifti.profile: preferences, the
    theme and language they chose), in profile_store (a ProfileStore), else
    the SQLite file the settings' profile_path names (in data_dir when
    relative), else in memory, with a warning. data_dir: where the app
    keeps its data (relative: from root; default, root itself), from the
    settings unless given. A browser with nobody signed
    in gets a profile of its own unless the settings' session_profiles is
    false. profile_space: where pins and recent work belong (a function of
    the request, such as the app's workspace or corpus, or a name); none
    for one space.
    Other keyword arguments go to dash.Dash. title, assets, pages,
    cache_dir, data_dir, secret_key, and debug come from `settings=` unless
    given.
    """
    dash = require("dash", extra="server")
    dmc = require("dash_mantine_components", extra="server")
    middleware = require("a2wsgi", extra="server")
    title = chosen(title, settings, "title", None)
    if not title:
        raise ValueError("mount_dash needs a title (or settings with one)")
    assets = chosen(assets, settings, "assets", "assets")
    pages = chosen(pages, settings, "pages", "pages")
    cache_dir = chosen(cache_dir, settings, "cache_dir", ".cache")
    secret_key = _secret(chosen(secret_key, settings, "secret_key", None))
    debug = bool(chosen(debug, settings, "debug", False))
    features = chosen(features, settings, "features", None)
    if features is not None:
        features = feature_list(features)
    from . import dash as sifti_dash  # noqa: F401  (serves sifti.css, sifti.js)

    base = Path(root) if root else Path.cwd()
    react = resolve_react_version(
        dmc,
        react_version,
        flows=importlib.util.find_spec("siftflo") is not None,
    )
    if react:
        set_react_version(dash, react)
    assets_dir = find_dir(assets, base)
    if not assets_dir:
        logger.warning("no %s directory found from %s: Dash's default", assets, base)
    pages_dir = find_dir(pages, base) if pages else ""
    if pages and not pages_dir:
        logger.warning("no %s directory found from %s: a single page", pages, base)
    options: dict[str, Any] = {
        "title": title,
        "external_stylesheets": with_mantine_styles(dmc, stylesheets),
        "use_pages": bool(pages_dir),
        "suppress_callback_exceptions": True,  # pages' components come and go
        **dash_options,
    }
    if assets_dir:
        options["assets_folder"] = assets_dir
    if pages_dir:
        # With features, sifti imports the pages (only enabled ones), so Dash
        # gets no folder to import from; without, Dash imports them all.
        options["pages_folder"] = "" if features is not None else pages_dir
    if route.rstrip("/"):
        # Under a path: browsers ask for /app/..., Dash's routes stay at /.
        prefix = route.rstrip("/") + "/"
        options.setdefault("requests_pathname_prefix", prefix)
        options.setdefault("routes_pathname_prefix", "/")
    manager = background_manager(dash, background, cache_dir, base)
    if manager is not None:
        options["background_callback_manager"] = manager
    app = dash.Dash(**options)
    # Plotly's classes loaded now, not by a request thread (sifti.lifecycle).
    load_plotly()
    from .callbacks import install, install_callbacks

    install(app)  # sifti's own callbacks (chat attachments, sheets)
    _set_enabled_features(features)
    # Before the pages are imported, so even a page's import can use them,
    # and before the app's callbacks, which run with them.
    set_app_resources(app, resources, server=server)
    # The app's callback sets, into this app alone (a page imported later
    # adds its callbacks to them, and so to the app).
    install_callbacks(app, *callbacks)
    # The Dash apps on this server, for sifti.check.check_app(server).
    if getattr(server, "state", None) is not None:
        mounted = getattr(server.state, "sifti_dash_apps", None) or []
        server.state.sifti_dash_apps = [*mounted, app]
    if pages_dir and features is not None:
        # After the app exists: pages' register_page calls need it.
        import_pages(pages_dir, features)
    # Everything from this server, nothing from CDNs (air-gapped networks).
    app.css.config.serve_locally = True
    app.scripts.config.serve_locally = True
    key = resolve_secret_key(secret_key)
    app.server.config.update(SECRET_KEY=key)
    _configure_attachments(attachment_store, attachment_max_size, key, cache_dir, base)
    app.server.config.update(JSON_SORT_KEYS=False)
    if debug:
        app.enable_dev_tools(debug=True)
    # In this order: each request's user, then their profile (which needs
    # the user), then their language and theme (which read the profile).
    from .users import (
        configure_users,
        install_route_users,
        install_user,
        resolver_from,
    )

    if user is FROM_SETTINGS:
        resolver = resolver_from(
            user_header=chosen(FROM_SETTINGS, settings, "user_header", None),
            user_name=chosen(FROM_SETTINGS, settings, "user_name", None),
            user_id=chosen(FROM_SETTINGS, settings, "user_id", None),
        )
    else:
        resolver = resolver_from(user=user)
    install_user(app.server, resolver)
    # The API routes' users too: each request's, from the same resolver.
    install_route_users(server, resolver)
    configure_users(logout_url=chosen(logout_url, settings, "logout_url", None))
    if profiles:
        _install_profiles(
            app.server,
            profile_store,
            settings,
            data_path("", settings=settings, root=base, data_dir=data_dir),
            profile_space,
        )
    if locale:
        from .i18n import install_locale

        install_locale(app.server)
    if themes:
        from .theme import install_theme

        install_theme(app.server)
    if layout is None and not pages_dir:
        raise ValueError(
            "mount_dash needs a layout when there are no pages "
            f"(no {pages!r} directory found from {base})",
        )
    app.layout = provided(dmc, layout or (lambda: default_layout(dash, dmc)))
    from .named_colors import add_named_colors

    add_named_colors(app)  # the app's registered colors, as CSS variables
    favicon = Path(assets_dir) / "favicon.ico" if assets_dir else None
    if favicon and favicon.exists():
        add_favicon_route(server, favicon)
    # The app's API routes, then Dash: Starlette matches in order, and Dash
    # at "/" would answer any path added after it.
    for router in routers:
        server.include_router(router)
    server.mount(route.rstrip("/") or "/", middleware.WSGIMiddleware(app.server))
    return app


def data_path(
    name: str | Path = "",
    *,
    settings: Any = None,
    root: str | Path | None = None,
    data_dir: Any = FROM_SETTINGS,
) -> Path:
    """Where the app keeps `name` among its data: as given when absolute (or
    starting with ~), else in data_dir (given, else the settings'), itself
    found from `root` (default, the working directory) when relative; with
    no data_dir, in root. data_path() alone is the folder. Created by
    whoever writes there (the profiles' store makes its own folder)."""
    located = Path(name).expanduser()
    if located.is_absolute():
        return located
    base = Path(root).expanduser() if root else Path.cwd()
    folder = chosen(data_dir, settings, "data_dir", None)
    if folder:
        folder = Path(folder).expanduser()
        base = folder if folder.is_absolute() else base / folder
    return base / located  # pathlib drops a "." (name ""): the folder itself


def _install_profiles(
    server: Any,
    store: Any,
    settings: Any,
    base: Path,
    space: Any = None,
) -> None:
    """Profiles for mount_dash: in `store` if given, else in the SQLite file
    the settings' profile_path names (relative to `base`, the app's data
    folder), else in memory (install_profile warns)."""
    from .profile import (
        SESSION_PROFILE_DAYS,
        SqliteProfileStore,
        install_profile,
    )

    if store is None:
        path = chosen(FROM_SETTINGS, settings, "profile_path", None)
        if path:
            located = Path(path).expanduser()
            store = SqliteProfileStore(
                located if located.is_absolute() else base / located
            )
    install_profile(
        server,
        store=store,
        session_profiles=bool(
            chosen(FROM_SETTINGS, settings, "session_profiles", True)
        ),
        session_profile_days=float(
            chosen(
                FROM_SETTINGS,
                settings,
                "session_profile_days",
                SESSION_PROFILE_DAYS,
            ),
        ),
        space=space,
        pins_without_profile=chosen(
            FROM_SETTINGS,
            settings,
            "pins_without_profile",
            "hide",
        ),
    )


def run(
    app: str,
    *,
    settings: Any = None,
    host: Any = FROM_SETTINGS,
    port: Any = FROM_SETTINGS,
    debug: Any = FROM_SETTINGS,
    log_level: Any = FROM_SETTINGS,
) -> None:
    """Serve `app`, an app factory's import path ("app:create_app"), with
    uvicorn; debug reloads on code changes. host="0.0.0.0" in containers.
    Values come from `settings=` unless given.

    The settings are also written to the environment (export_settings), so
    the factory's own settings see them in uvicorn's new processes (with
    reloading or several workers, the factory is imported afresh there):
    values from a command line would otherwise be lost.
    """
    uvicorn = require("uvicorn", extra="server")
    ensure_fork_safety()
    if settings is not None:
        export_settings(settings)
    reload = bool(chosen(debug, settings, "debug", False))
    if reload:
        # The reloader (this process) starts a process to serve; it reads
        # this, and exits once the reloader is gone (create_server's
        # watch_reloader), rather than keep the port it was handed.
        os.environ[PARENT_VARIABLE] = str(os.getpid())
    else:
        os.environ.pop(PARENT_VARIABLE, None)
    uvicorn.run(
        app,
        host=chosen(host, settings, "host", "localhost"),
        port=int(chosen(port, settings, "port", 8000)),
        log_level=chosen(log_level, settings, "log_level", "info"),
        reload=reload,
        factory=True,
        # Open requests get this long at shutdown (uvicorn waits forever
        # otherwise); create_server's shutdown_grace covers threads after.
        timeout_graceful_shutdown=GRACEFUL_SHUTDOWN,
    )


# ------------------------------------------------------------- settings

_made: dict[str, Any] = {}  # classes needing pydantic, made on first use


def __getattr__(name: str) -> Any:
    """ServerSettings and ErrorDetail, made on first use: they need pydantic
    (sifti[server]), which importing this module doesn't."""
    makers = {"ServerSettings": _make_settings_class, "ErrorDetail": _make_error_detail}
    if name in makers:
        if name not in _made:
            _made[name] = makers[name]()
        return _made[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def error_responses(*statuses: int) -> dict[int, dict[str, Any]]:
    """A route's error responses, for FastAPI's responses= and the API docs:
    each status with its standard description, answering as ErrorDetail.

        @server.get("/claims/{claim_id}", responses=error_responses(404))
        async def get_claim(claim_id: int):
            raise HTTPException(status_code=404, detail=f"no claim {claim_id}")
    """
    from http import HTTPStatus

    model = __getattr__("ErrorDetail")
    return {
        status: {"model": model, "description": HTTPStatus(status).phrase}
        for status in statuses
    }


def _make_error_detail() -> Any:
    pydantic = require("pydantic", extra="server")

    class ErrorDetail(pydantic.BaseModel):
        """An error, as FastAPI answers one (raise HTTPException(status_code,
        detail=...)): {"detail": "no claim 42"}, with a real error status.
        Service clients read the message from it."""

        detail: str = pydantic.Field(
            description="What went wrong, for a person to read.",
            examples=["no claim 42"],
        )

    return ErrorDetail


def _make_settings_class() -> Any:
    import typing

    pydantic = require("pydantic", extra="server")
    settings = require("pydantic_settings", extra="server")

    class ServerSettings(settings.BaseSettings):
        """The server's settings, for an app's own settings to extend.

        Read from the environment (SIFTI_PORT=8050, or the app's own prefix:
        model_config = SettingsConfigDict(env_prefix="myapp_")), then a .env
        file. Command-line arguments only when the app opts in
        (cli_parse_args=True): a library parsing sys.argv would surprise the
        tools that run it with arguments of their own.
        """

        model_config = settings.SettingsConfigDict(
            env_prefix="sifti_",
            env_file=".env",
            extra="ignore",  # a .env shared with other tools
            cli_kebab_case=True,
            cli_implicit_flags=True,
        )

        host: str = pydantic.Field(
            default="localhost",
            description="Where to listen; 0.0.0.0 in containers.",
        )
        port: int = pydantic.Field(default=8000, description="The port to listen on.")
        debug: bool = pydantic.Field(
            default=False,
            description="Dash's dev tools, and reloading on code changes.",
        )
        log_level: str = pydantic.Field(default="info", description="uvicorn's.")
        title: str = pydantic.Field(
            default="Dash app",
            description="The app's title (pages and API docs).",
        )
        secret_key: pydantic.SecretStr | None = pydantic.Field(
            default=None,
            description="Flask's, for anything signed; shown as ********.",
        )
        assets: str = pydantic.Field(default="assets", description="Assets directory.")
        pages: str | None = pydantic.Field(
            default="pages",
            description="Pages directory, or none for a single page.",
        )
        cache_dir: str = pydantic.Field(
            default=".cache",
            description="Background callbacks' diskcache.",
        )
        # NoDecode: the raw text reaches the validator, which takes JSON or
        # comma-separated names (pydantic-settings would insist on JSON).
        version: str | None = pydantic.Field(
            default=None,
            description="The app's version (package_version('myapp')), in /status.",
        )
        features: typing.Annotated[list[str] | None, settings.NoDecode] = (
            pydantic.Field(
                default=None,
                description=(
                    "Enabled features (their pages folders): communities,claim_extract."
                ),
            )
        )

        user_name: str | None = pydantic.Field(
            default=None,
            description="The one user of a single-user app (or of development).",
        )
        user_id: str | None = pydantic.Field(
            default=None,
            description="That user's stable id; default, their name as a slug.",
        )
        user_header: str | None = pydantic.Field(
            default=None,
            description=(
                "The header naming the user (X-Forwarded-User), set by a trusted "
                "proxy: only behind one."
            ),
        )
        logout_url: str | None = pydantic.Field(
            default=None,
            description="Where Sign out goes (a proxy's sign-out address).",
        )
        data_dir: str | None = pydantic.Field(
            default=None,
            description=(
                "Where the app keeps its data (relative: from the app's root); "
                "none: the app's root."
            ),
        )
        profile_path: str | None = pydantic.Field(
            default=None,
            description=(
                "The profiles' SQLite file (preferences, pins, recent work), "
                "in data_dir when relative; none: in memory, lost on restart."
            ),
        )
        session_profiles: bool = pydantic.Field(
            default=True,
            description="A profile for each browser when nobody is signed in.",
        )
        session_profile_days: float = pydantic.Field(
            default=7,
            description="Session profiles idle this long are forgotten.",
        )
        pins_without_profile: str = pydantic.Field(
            default="hide",
            description='Pin controls with no profile to pin to: "hide" or "disable".',
        )

        @pydantic.field_validator("features", mode="before")
        @classmethod
        def _features(cls, value: Any) -> list[str] | None:
            return feature_list(value)

    return ServerSettings


def chosen(given: Any, settings: Any, field: str, default: Any) -> Any:
    """A helper's value: as given explicitly (None included), else the
    settings' field (whatever it holds, None included), else the default."""
    if given is not FROM_SETTINGS:
        return given
    if settings is not None and hasattr(settings, field):
        return getattr(settings, field)
    return default


def _secret(value: Any) -> str | None:
    """A secret's text, whether plain or pydantic's SecretStr."""
    reveal = getattr(value, "get_secret_value", None)
    return reveal() if reveal else value


# -------------------------------------------------------------- versions


def package_version(name: str, default: str | None = None) -> str | None:
    """An installed package's version, from its metadata (which comes from
    its pyproject.toml), or `default` when it isn't installed. For an app's
    settings: version: str | None = package_version("myapp")."""
    from importlib.metadata import PackageNotFoundError
    from importlib.metadata import version as installed_version

    try:
        return installed_version(name)
    except PackageNotFoundError:
        return default


# ------------------------------------------------------------- features

_enabled: frozenset[str] = frozenset()


def enabled_features() -> frozenset[str]:
    """The enabled features: set by create_server from its settings, and by
    mount_dash (from settings, or its features= argument). For navigation,
    gating API routers, or anything else varying by feature."""
    return _enabled


def _set_enabled_features(features: Sequence[str] | None) -> None:
    global _enabled
    _enabled = frozenset(features or ())


# ------------------------------------------------------------ resources

# The Dash app's attribute holding mount_dash's resources: one name, sifti's,
# clear of Dash's own (title, config, layout, server, ...).
RESOURCES_ATTRIBUTE = "sifti_resources"

ResourcesType = TypeVar("ResourcesType")

# Resources given by use_app_resources, innermost last (for tests).
_given_resources: list[Any] = []


@overload
def app_resources(expected_type: type[ResourcesType]) -> ResourcesType: ...


@overload
def app_resources(expected_type: None = None) -> Any: ...


def app_resources(expected_type: type | None = None) -> Any:
    """The app's resources, as mount_dash(resources=...) was given them:
    what it built once (a corpus's manager, service clients, ...) for its
    pages and callbacks to share, in this process.

    With `expected_type` (the app's own class), they're checked to be one
    and typed as one, so editors know their fields: app_resources(MyApp).
    An error, saying why, when there are none (before mount_dash, or none
    given) or they aren't the type expected.

    Which app's: inside a callback from one of the app's callback sets
    (sifti.callbacks.Callbacks), the app that installed it, background
    callbacks included (they get a copy: see sifti.callbacks); in a request,
    the app serving it; otherwise, the last app made. Each server process
    has its own, made by its own app factory. A callback registered with
    dash.callback itself, run in the background, has none: register it with
    the app's set instead, or give it what it needs through the callback.
    """
    from .callbacks import callback_resources

    if _given_resources:
        resources = _given_resources[-1]
    else:
        # The running callback's app (set as it started: a background
        # worker's too), else the app serving the request, else the last made.
        resources = callback_resources.get()
        if resources is None:
            resources = _serving_apps_resources()
        if resources is None:
            resources = getattr(_current_dash_app(), RESOURCES_ATTRIBUTE, None)
    return _checked_resources(resources, expected_type)


def set_app_resources(app: Any, resources: Any, *, server: Any = None) -> Any:
    """Make `resources` the Dash app's (what app_resources() returns in its
    layouts, pages, and callbacks): kept on the app (outside requests), its
    Flask server (its requests), and, given the FastAPI `server`, there (its
    API routes, resources_of). mount_dash(resources=...) does this; an app
    made with dash.Dash directly calls it before installing its callbacks.
    Returns the app."""
    setattr(app, RESOURCES_ATTRIBUTE, resources)
    app.server.extensions[RESOURCES_ATTRIBUTE] = resources
    if getattr(server, "state", None) is not None:
        setattr(server.state, RESOURCES_ATTRIBUTE, resources)
    return app


def _checked_resources(resources: Any, expected_type: type | None) -> Any:
    """Resources found, or an error saying where they come from; checked to
    be `expected_type` when one is given."""
    if resources is None:
        raise LookupError(
            "the app has no resources: mount_dash(resources=...) sets them "
            "(use_app_resources(...) in tests)",
        )
    if expected_type is not None and not isinstance(resources, expected_type):
        raise TypeError(
            f"the app's resources are a {type(resources).__name__}, "
            f"not a {expected_type.__name__}",
        )
    return resources


def _serving_apps_resources() -> Any:
    """In a request to a Dash app (a layout, a callback), that app's
    resources, from its Flask server: right even when a process has made
    several apps (tests do), where dash.get_app() is only the last. None
    outside a request."""
    try:
        import flask
    except ImportError:
        return None
    if not flask.has_app_context():
        return None
    return flask.current_app.extensions.get(RESOURCES_ATTRIBUTE)


@functools.cache
def resources_of(expected_type: type | None = None) -> Callable[..., Any]:
    """A FastAPI dependency giving an API route the app's resources (as
    mount_dash(resources=...) was given them, from the route's own server),
    checked and typed as `expected_type` when given:

        App = Annotated[MyApp, Depends(resources_of(MyApp))]

        @router.get("/claims")
        def claims(app: App): ...

    The same callable for the same type, every time, so a test can replace
    it: server.dependency_overrides[resources_of(MyApp)] = lambda: fake.
    Routes must be the server's own (mount_dash(routers=...), or
    include_router): a sub-application mounted with server.mount() is its
    own request.app, without them."""
    from starlette.requests import Request

    def app_resources_dependency(request: Request) -> Any:
        state = getattr(request.app, "state", None)
        resources = getattr(state, RESOURCES_ATTRIBUTE, None)
        return _checked_resources(resources, expected_type)

    # The class itself, not the string this module's postponed annotations
    # make it: FastAPI resolves strings in this module, where it isn't.
    app_resources_dependency.__annotations__["request"] = Request
    return app_resources_dependency


@contextmanager
def use_app_resources(resources: Any) -> Iterator[Any]:
    """app_resources() returns `resources` inside this block, with or
    without a Dash app: for testing pages and callbacks. Not for serving:
    it's one setting for the whole process, every thread alike."""
    _given_resources.append(resources)
    try:
        yield resources
    finally:
        _given_resources.pop()


def _current_dash_app() -> Any:
    """The Dash app this process made, or None before there is one."""
    try:
        import dash
    except ImportError:
        return None
    try:
        return dash.get_app()
    except Exception:  # Dash's "no app yet" (its class varies by version)
        return None


def feature_list(value: Any) -> list[str] | None:
    """Features as names, from a list, a JSON list ('["a", "b"]'), or
    comma-separated text ("a, b"): how they arrive from settings, the
    environment, or the command line. None stays None (not using features)."""
    import json

    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("["):
            return feature_list(json.loads(text))
        value = [text]
    names: list[str] = []
    for item in value:
        for name in str(item).split(","):
            name = name.strip()
            if name and name not in names:
                names.append(name)
    return names


def import_pages(
    pages_dir: str | Path,
    features: Sequence[str],
) -> tuple[list[str], list[str]]:
    """Import the pages of `pages_dir`: those directly in it, and those in
    the folders of the features named (enabled). Returns the modules
    imported, and the folders skipped (features not enabled). Features
    without a folder are fine (they needn't be pages), and logged.

    Each page is imported under its name relative to pages_dir
    ("communities.overview"), so Dash infers the URL it would have
    (/communities/overview). Pages load straight from their files: no
    sys.path changes, so a page can't shadow another module; a name already
    taken by a loaded module is an error. Files and folders starting with "_"
    or "." are skipped, as Dash skips them.
    """
    root = Path(pages_dir)
    folders = {
        folder.name
        for folder in root.iterdir()
        if folder.is_dir() and not folder.name.startswith(("_", "."))
    }
    # Features needn't be pages (an API route, an option); said once at
    # startup, where a misspelled one would also show.
    without = [name for name in features if name not in folders]
    if without:
        logger.info("features without a pages folder: %s", ", ".join(without))
    imported: list[str] = []
    for path in sorted(root.glob("*.py")):
        if not path.name.startswith(("_", ".")):
            imported.append(_load_page(path, path.stem))
    skipped = []
    for feature in sorted(folders):
        if feature not in features:
            skipped.append(feature)
            continue
        _package(root / feature, feature)
        for path in sorted((root / feature).rglob("*.py")):
            relative = path.relative_to(root)
            if any(part.startswith(("_", ".")) for part in relative.parts):
                continue
            for depth in range(2, len(relative.parts)):  # nested folders
                folder = root.joinpath(*relative.parts[:depth])
                _package(folder, ".".join(relative.parts[:depth]))
            imported.append(_load_page(path, ".".join(relative.with_suffix("").parts)))
    logger.info(
        "pages: %d imported; features skipped: %s",
        len(imported),
        ", ".join(skipped) or "none",
    )
    return imported, skipped


def _package(folder: Path, name: str) -> None:
    """A feature folder as a package, so its pages' relative imports work
    (its __init__.py runs, when it has one)."""
    import importlib.util
    import types

    if name in sys.modules:
        existing = getattr(sys.modules[name], "__path__", None)
        if existing is not None and str(folder) in list(existing):
            return  # already ours
        raise ImportError(f"page folder {folder} clashes with module {name!r}")
    _ensure_unclaimed(name, folder)
    init = folder / "__init__.py"
    if init.exists():
        spec = importlib.util.spec_from_file_location(
            name,
            init,
            submodule_search_locations=[str(folder)],
        )
        package = importlib.util.module_from_spec(spec)
        sys.modules[name] = package
        spec.loader.exec_module(package)
    else:
        package = types.ModuleType(name)
        package.__path__ = [str(folder)]
        sys.modules[name] = package


def _ensure_unclaimed(name: str, source: Path) -> None:
    """A top-level page or feature name mustn't be one Python could import
    otherwise (json, types, an installed package), loaded yet or not: the page
    would take its place for the whole process. (Names inside a feature
    folder are under it, so they can't clash.)"""
    import importlib.util

    if "." in name:
        return
    try:
        found = importlib.util.find_spec(name)
    except (ImportError, ValueError):
        found = None
    if found is not None:
        raise ImportError(
            f"page {source} clashes with module {name!r}: rename the page or "
            "its folder",
        )


def _load_page(path: Path, name: str) -> str:
    """Run a page's file as module `name` (an error if that name is taken)."""
    import importlib.util

    if name in sys.modules:
        raise ImportError(f"page {path} clashes with module {name!r}")
    _ensure_unclaimed(name, path)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        del sys.modules[name]  # a failed page leaves nothing half-loaded
        raise
    _adopt_layout(name, module)
    return name


def _adopt_layout(name: str, module: Any) -> None:
    """What Dash does after importing a page itself: a page registers before
    its file defines `layout` (register_page comes first), so its registry
    entry gets the module's layout now, unless register_page was given one.
    Without it, Dash refuses every request: "No layout in module ..."."""
    registry = getattr(sys.modules.get("dash"), "page_registry", None)
    page = registry.get(name) if registry is not None else None
    if page is None or page.get("supplied_layout") is not None:
        return
    if hasattr(module, "layout"):
        page["layout"] = module.layout


def export_settings(
    settings: Any,
    environ: dict[str, str] | None = None,
) -> dict[str, str]:
    """Write pydantic settings into the environment, under their own prefix
    (MYAPP_PORT=8050, ...), so settings rebuilt in another process (uvicorn's
    reloader and workers import the factory afresh) read the same values.
    Lists and dicts as JSON, booleans as true/false, secrets revealed (they go
    to this program's own processes), None fields left out. Returns what was
    written; objects that aren't pydantic settings write nothing."""
    import json

    config = getattr(settings, "model_config", None)
    fields = getattr(type(settings), "model_fields", None)
    if not isinstance(config, Mapping) or not fields:
        return {}
    prefix = str(config.get("env_prefix") or "")
    target = os.environ if environ is None else environ
    written: dict[str, str] = {}
    for field in fields:
        value = _secret(getattr(settings, field, None))
        if value is None:
            continue
        if isinstance(value, bool):
            text = "true" if value else "false"
        elif isinstance(value, (list, tuple, set, dict)):
            text = json.dumps(sorted(value) if isinstance(value, set) else value)
        else:
            text = str(value)
        written[f"{prefix}{field}".upper()] = text
    target.update(written)
    return written


# --------------------------------------------------------------- errors


def new_error_id() -> str:
    """A short id tying an error's response to its trace in the log."""
    return secrets.token_hex(4)


def error_body(
    error: BaseException,
    *,
    error_id: str,
    show_traceback: bool,
) -> dict[str, Any]:
    """An unexpected error's response: what went wrong and its id, as
    FastAPI's {"detail": ...} (so service clients read the message), and the
    traceback only when asked."""
    import traceback

    body: dict[str, Any] = {
        "detail": f"{type(error).__name__}: {error} (error {error_id})",
        "error_id": error_id,
    }
    if show_traceback:
        body["traceback"] = traceback.format_exception(error)
    return body


# ------------------------------------------------- the decisions, testable


def status_payload(
    title: str,
    started: float,
    extra: Mapping[str, Any] | None,
    *,
    now: float | None = None,
) -> dict[str, Any]:
    """The status route's answer: "ok", the title, start time, uptime, and
    whatever the app chose to add (never its settings by default)."""
    moment = time.time() if now is None else now
    return {
        "status": "ok",
        "title": title,
        "started": datetime.fromtimestamp(started, UTC).isoformat(),
        "uptime_seconds": round(moment - started, 1),
        **dict(extra or {}),
    }


def find_dir(name: str | Path, start: str | Path) -> str:
    """The directory `name`, found in `start` or the nearest parent holding
    it (an absolute path is checked as is); "" when there's none."""
    candidate = Path(name)
    if candidate.is_absolute():
        return str(candidate) if candidate.is_dir() else ""
    for folder in [Path(start).resolve(), *Path(start).resolve().parents]:
        if (folder / candidate).is_dir():
            return str(folder / candidate)
    return ""


def resolve_secret_key(given: str | None) -> str:
    """The secret key given, else SIFTI_SECRET_KEY, else (with a warning) a
    random one: fine while developing, but it changes on every restart and
    differs between workers, breaking anything signed across them."""
    key = given or os.environ.get(SECRET_KEY_VARIABLE)
    if key:
        return key
    logger.warning(
        "no secret key given or in %s: using a random one (changes on restart, "
        "differs between workers)",
        SECRET_KEY_VARIABLE,
    )
    return secrets.token_hex(32)


# React for Mantine Components 3 and later (Dash 4.5 serves it on request);
# 2.x runs on React 18, which Dash serves by default.
MANTINE_3_REACT = "19.2.4"


def resolve_react_version(
    dmc: Any,
    requested: str | None = "auto",
    environ: Mapping[str, str] | None = None,
    *,
    flows: bool = False,
) -> str | None:
    """The React version to ask Dash for: None (Dash's default), the one
    requested, or for "auto", 19.2.4 when Mantine Components 3+ is installed
    and REACT_VERSION isn't already set (Dash reads that variable itself).

    flows: siftflo is installed (sifti.flows), which needs React 19 as
    Mantine Components 3 does. With Mantine Components 2 (React 18), the
    two can't share a page: a warning says to upgrade Mantine Components,
    and React stays 18, so Mantine's controls work and the canvas says what
    it needs."""
    if requested != "auto":
        return requested
    if (os.environ if environ is None else environ).get("REACT_VERSION"):
        return None
    version = str(getattr(dmc, "__version__", "0"))
    try:
        major = int(version.split(".")[0])
    except ValueError:
        return None
    if flows and major < 3:
        logger.warning(
            "siftflo (sifti.flows) needs React 19, which Mantine Components %s "
            "can't run on: upgrade Mantine Components to 3.1 or later "
            "(pip install 'sifti[flows]' does)",
            version,
        )
    return MANTINE_3_REACT if major >= 3 else None


def set_react_version(dash: Any, version: str) -> bool:
    """Dash's renderer on React `version`, through Dash's private function
    when this Dash has it; whether it did."""
    renderer = getattr(dash, "_dash_renderer", None)
    setter = getattr(renderer, "_set_react_version", None)
    if setter is None:
        logger.warning(
            "this Dash can't set React's version (no _set_react_version): "
            "using its own",
        )
        return False
    setter(version)
    return True


def with_mantine_styles(dmc: Any, stylesheets: Sequence[Any]) -> list[Any]:
    """The stylesheets given, then each of Mantine's not already among them."""
    found = list(stylesheets)
    found += [style for style in getattr(dmc.styles, "ALL", []) if style not in found]
    return found


def _configure_attachments(
    store: Any,
    max_size: int | None,
    key: str,
    cache_dir: str | Path,
    base: Path,
) -> None:
    """Chat attachments: the store given, or a folder under cache_dir; records
    signed with the server's key, so they verify in every server process."""
    from .attachments import FolderStore, configure_attachments

    if store is None:
        folder = Path(cache_dir)
        if not folder.is_absolute():
            folder = base / folder
        store = FolderStore(folder / "attachments")
    configure_attachments(store=store, secret_key=key, max_size=max_size)


def background_manager(
    dash: Any,
    background: Any,
    cache_dir: str | Path,
    base: Path,
) -> Any:
    """The background callback manager: diskcache in cache_dir (True), the
    one given, or none (False). sifti's own (True) binds each job to the
    server process that started it, handing it the server's proxies on
    macOS (bound_manager), and starts jobs as SIFTI_JOB_START asks, if set
    (sifti.lifecycle's prepare_job_processes)."""
    if background is False or background is None:
        return None
    if background is not True:
        return background
    from .lifecycle import prepare_job_processes

    prepare_job_processes()
    diskcache = require("diskcache", extra="server")
    folder = Path(cache_dir)
    if not folder.is_absolute():
        folder = base / folder
    return bound_manager(dash.DiskcacheManager)(diskcache.Cache(str(folder)))


def bound_manager(manager_class: type) -> type:
    """A background callback manager class whose jobs exit once the server
    process that started them is gone (sifti.lifecycle.bound_job): Dash
    never ends a job when its server stops, and a forked job holds the
    server's port. On macOS each job also gets the server's proxy settings
    as environment variables (proxy_environment), since a forked job asking
    the system for them crashes."""

    class BoundManager(manager_class):  # type: ignore[misc, valid-type]
        def call_job_fn(self, key: Any, job_fn: Any, *args: Any, **kwargs: Any) -> Any:
            from .lifecycle import proxy_environment

            bound = functools.partial(
                bound_job,
                job_fn,
                os.getpid(),
                environment=proxy_environment(),
            )
            return super().call_job_fn(key, bound, *args, **kwargs)

    BoundManager.__name__ = f"Bound{manager_class.__name__}"
    return BoundManager


def provided(dmc: Any, layout: Any) -> Any:
    """The layout inside Mantine's provider (sifti's components need it),
    unless it's one already; a layout function stays a function. The
    provider's color scheme follows the current theme, light or dark (for a
    layout function, the theme of each page load's user), so Mantine's own
    controls match sifti's."""

    def wrap(content: Any) -> Any:
        if type(content).__name__ == "MantineProvider":
            return content
        return dmc.MantineProvider(content, forceColorScheme=color_scheme())

    if callable(layout) and not hasattr(layout, "to_plotly_json"):
        return lambda: wrap(layout())
    return wrap(layout)


def color_scheme(theme: Any = None) -> str:
    """Mantine's color scheme for a theme (default: the current one): "dark"
    when its page is dark, else "light"."""
    from .named_colors import is_dark
    from .theme import current_theme

    return "dark" if is_dark(current_theme(theme)) else "light"


def default_layout(dash: Any, dmc: Any) -> Any:
    """The pages, in an app shell, with notifications (when this version of
    Mantine Components has a component for them)."""
    children: list[Any] = [dash.dcc.Location(id="url", refresh="callback-nav")]
    notifications = notifications_component(dmc)
    if notifications is not None:
        from .notifications import NOTIFICATIONS

        # The standard id: sifti.notifications.notify finds it, unasked.
        children.append(notifications(id=NOTIFICATIONS, position="bottom-right"))
    children.append(dmc.AppShellMain(dash.page_container))
    return dmc.AppShell(children)


def notifications_component(dmc: Any) -> Any:
    """Mantine Components' notifications area, NotificationContainer (in
    every version sifti supports, 2.8 and later), or None for a stand-in
    without one."""
    return getattr(dmc, "NotificationContainer", None)


def add_favicon_route(server: Any, favicon: Path) -> None:
    """Serve the favicon at /favicon.ico (for the API's pages too)."""
    responses = require("fastapi.responses", extra="server")

    @server.get("/favicon.ico", include_in_schema=False)
    async def get_favicon() -> Any:
        return responses.FileResponse(str(favicon))


FORK_SAFETY = {
    # Objective-C initializers: refuse to run in a forked process otherwise.
    "OBJC_DISABLE_INITIALIZE_FORK_SAFETY": "1",
    # Apple's Accelerate (NumPy's math there) hands work to system thread
    # queues, which crash in a forked process ("crashed on child side of
    # fork", a segmentation fault, no Python error): one thread avoids them.
    "VECLIB_MAXIMUM_THREADS": "1",
}


def ensure_fork_safety(*, restart: bool = True) -> None:
    """On macOS, a forked process (background callbacks and reloading fork)
    can crash unless FORK_SAFETY's variables are set before anything loads;
    any missing are set and the process restarted (restart=False: just
    warn). Values already set are left as they are. Elsewhere (Linux,
    containers), nothing to do."""
    if platform.system() != "Darwin":
        return
    missing = [name for name in FORK_SAFETY if not os.getenv(name)]
    if not missing:
        return
    names = ", ".join(missing)
    if not restart:
        logger.warning("%s not set: forking may crash on macOS", names)
        return
    logger.warning("%s not set: setting and restarting", names)
    for name in missing:
        os.environ[name] = FORK_SAFETY[name]
    os.execv(sys.executable, [sys.executable, *sys.argv])  # noqa: S606
