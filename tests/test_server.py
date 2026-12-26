"""sifti.server: its decisions directly, and a whole server where FastAPI,
a2wsgi, and real Dash are installed."""

import dataclasses
import logging
import sys
import types

import pytest

from sifti import server


def test_status_says_ok_and_only_what_the_app_adds():
    payload = server.status_payload(
        "Example App",
        started=1_000_000.0,
        extra={"version": "1.4.0"},
        now=1_000_090.5,
    )
    assert payload == {
        "status": "ok",
        "title": "Example App",
        "started": "1970-01-12T13:46:40+00:00",
        "uptime_seconds": 90.5,
        "version": "1.4.0",
    }


def test_directories_are_found_from_the_app_upward(tmp_path):
    (tmp_path / "assets").mkdir()
    nested = tmp_path / "pages" / "deep"
    nested.mkdir(parents=True)
    assert server.find_dir("assets", nested) == str(tmp_path / "assets")
    assert server.find_dir(tmp_path / "assets", "/") == str(tmp_path / "assets")
    assert server.find_dir("nowhere", nested) == ""


def test_secret_keys_come_from_settings_or_the_environment(caplog):
    import os

    assert server.resolve_secret_key("given") == "given"
    os.environ[server.SECRET_KEY_VARIABLE] = "from-env"
    try:
        assert server.resolve_secret_key(None) == "from-env"
    finally:
        del os.environ[server.SECRET_KEY_VARIABLE]
    with caplog.at_level(logging.WARNING, logger="sifti"):
        first = server.resolve_secret_key(None)
        second = server.resolve_secret_key(None)
    assert first != second and len(first) == 64  # random, and warned about
    assert "random" in caplog.text


def test_react_versions_are_set_only_where_dash_can(caplog):
    received = []
    able = types.SimpleNamespace(
        _dash_renderer=types.SimpleNamespace(_set_react_version=received.append),
    )
    assert server.set_react_version(able, "18.2.0") and received == ["18.2.0"]
    unable = types.SimpleNamespace(_dash_renderer=types.SimpleNamespace())
    with caplog.at_level(logging.WARNING, logger="sifti"):
        assert not server.set_react_version(unable, "18.2.0")
    assert "can't set React" in caplog.text


def test_mantine_styles_are_always_added_once():
    styles = types.SimpleNamespace(ALL=["dates.css", "charts.css"])
    dmc = types.SimpleNamespace(styles=styles)
    assert server.with_mantine_styles(dmc, ["mine.css", "dates.css"]) == [
        "mine.css",
        "dates.css",
        "charts.css",
    ]


class DiskcacheManager:
    """Dash's, as far as sifti uses it: made with a cache, starting jobs."""

    def __init__(self, cache):
        self.cache = cache
        self.started = []

    def call_job_fn(self, key, job_fn, args, context):
        self.started.append((key, job_fn, args, context))
        return 1234


def test_background_managers_by_choice(tmp_path):
    import functools
    import os

    from sifti.lifecycle import bound_job

    made = []
    dash = types.SimpleNamespace(DiskcacheManager=DiskcacheManager)
    sys.modules["diskcache"] = types.SimpleNamespace(
        Cache=lambda path: made.append(path) or path,
    )
    try:
        manager = server.background_manager(dash, True, ".cache", tmp_path)
    finally:
        del sys.modules["diskcache"]
    assert manager.cache == str(tmp_path / ".cache")  # under the app
    # Each job bound to this (the server's) process: gone when it is.
    job = object()
    assert manager.call_job_fn("key", job, ("args",), {}) == 1234
    ((key, started, args, _),) = manager.started
    assert isinstance(started, functools.partial) and started.func is bound_job
    assert started.args == (job, os.getpid()) and (key, args) == ("key", ("args",))
    assert server.background_manager(dash, False, ".cache", tmp_path) is None
    own = object()
    assert server.background_manager(dash, own, ".cache", tmp_path) is own


def test_layouts_are_wrapped_in_mantines_provider_once():
    class MantineProvider:
        def __init__(self, children, forceColorScheme=None):  # noqa: N803
            self.children = children
            self.forceColorScheme = forceColorScheme  # noqa: N815

    dmc = types.SimpleNamespace(MantineProvider=MantineProvider)
    content = object()
    wrapped = server.provided(dmc, content)
    assert isinstance(wrapped, MantineProvider) and wrapped.children is content
    already = MantineProvider(content)
    assert server.provided(dmc, already) is already  # not wrapped twice
    function = server.provided(dmc, lambda: content)
    assert callable(function) and function().children is content  # still lazy


def test_mantines_scheme_follows_each_page_loads_theme():
    from sifti.theme import DARK, LIGHT, Theme, use_theme

    class MantineProvider:
        def __init__(self, children, forceColorScheme=None):  # noqa: N803
            self.children = children
            self.scheme = forceColorScheme

    dmc = types.SimpleNamespace(MantineProvider=MantineProvider)
    page = server.provided(dmc, lambda: "the page")
    with use_theme(Theme(app=DARK)):  # as install_theme would, for a request
        assert page().scheme == "dark"
    with use_theme(Theme(app=LIGHT)):
        assert page().scheme == "light"
    assert server.color_scheme(Theme(app=DARK)) == "dark"


def test_fork_safety_on_macos_only(caplog):
    import os
    import platform

    names = list(server.FORK_SAFETY)
    saved = {name: os.environ.pop(name, None) for name in names}
    original_system, original_execv = platform.system, os.execv
    restarted = []
    try:
        os.execv = lambda program, arguments: restarted.append(arguments)
        platform.system = lambda: "Linux"
        server.ensure_fork_safety()  # elsewhere (containers too): nothing to do
        assert not restarted and not any(os.getenv(name) for name in names)
        platform.system = lambda: "Darwin"
        with caplog.at_level(logging.WARNING, logger="sifti"):
            server.ensure_fork_safety(restart=False)
        assert "forking may crash" in caplog.text
        assert "VECLIB_MAXIMUM_THREADS" in caplog.text
        assert not restarted
        os.environ["VECLIB_MAXIMUM_THREADS"] = "4"  # the app's own choice
        server.ensure_fork_safety()
        assert len(restarted) == 1
        assert os.environ["OBJC_DISABLE_INITIALIZE_FORK_SAFETY"] == "1"
        assert os.environ["VECLIB_MAXIMUM_THREADS"] == "4"  # left as set
        server.ensure_fork_safety()  # everything set now: no second restart
        assert len(restarted) == 1
    finally:
        platform.system, os.execv = original_system, original_execv
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


# ------------------------------------- a whole server, where it can run


def test_a_whole_server_answers_status_favicon_and_pages(tmp_path):
    pytest.importorskip("fastapi")
    pytest.importorskip("a2wsgi")
    pytest.importorskip("httpx")  # FastAPI's test client
    pytest.importorskip("dash.development.base_component")  # a real Dash
    from dash import html
    from fastapi.testclient import TestClient

    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "favicon.ico").write_bytes(b"icon")
    settings = types.SimpleNamespace(title="Example App", debug=False)
    app_server = server.create_server(settings=settings, status={"version": "1.4.0"})
    server.mount_dash(
        app_server,
        settings=settings,  # the title from here; the rest given explicitly
        root=tmp_path,
        pages=None,
        layout=html.Div("hello"),
        background=False,
        secret_key="test",
    )
    # An app mount_dash made has everything sifti's components need (its
    # layout, a bare Div, has no NotificationCenter: advice, not an error).
    from sifti.check import check_app

    found = [(problem.level, problem.topic) for problem in check_app(app_server)]
    assert found == [("advice", "notifications")]
    client = TestClient(app_server)
    status = client.get("/status").json()
    assert status["status"] == "ok" and status["version"] == "1.4.0"
    assert client.get("/favicon.ico").content == b"icon"
    page = client.get("/")
    assert page.status_code == 200 and "<title>Example App</title>" in page.text
    # The named colors' stylesheet: linked on the page, and served.
    assert "/_sifti/colors.css" in page.text
    colors = client.get("/_sifti/colors.css")
    assert colors.status_code == 200
    assert colors.headers["content-type"].startswith("text/css")


def test_a_whole_server_gives_each_request_the_user_its_proxy_names(tmp_path):
    pytest.importorskip("fastapi")
    pytest.importorskip("a2wsgi")
    pytest.importorskip("httpx")
    pytest.importorskip("dash.development.base_component")
    from dash import html
    from fastapi.testclient import TestClient

    from sifti import users

    settings = types.SimpleNamespace(
        title="Example App",
        debug=False,
        user_name="Rosa Siftie",  # a development user, left in a shared .env
        user_header="X-Forwarded-User",  # behind the proxy: the header wins
        logout_url="/oauth2/sign_out",
    )
    app_server = server.create_server(settings=settings)
    app = server.mount_dash(
        app_server,
        settings=settings,
        root=tmp_path,
        pages=None,
        layout=html.Div("hello"),
        background=False,
        secret_key="test",
    )

    @app.server.route("/whoami")
    def whoami():
        user = users.current_user()
        return user.id if user else "nobody"

    try:
        client = TestClient(app_server)
        answer = client.get("/whoami", headers={"X-Forwarded-User": "u-1842"})
        assert answer.text == "u-1842"
        assert client.get("/whoami").text == "nobody"  # no header: nobody
        assert users.logout_url() == "/oauth2/sign_out"
    finally:
        users._reset()


def test_a_fixed_user_from_settings_is_every_requests_and_the_processs(tmp_path):
    pytest.importorskip("fastapi")
    pytest.importorskip("a2wsgi")
    pytest.importorskip("httpx")
    pytest.importorskip("dash.development.base_component")
    from dash import html
    from fastapi.testclient import TestClient

    from sifti import users

    settings = types.SimpleNamespace(title="Example App", user_name="José Núñez")
    app_server = server.create_server(settings=settings)
    app = server.mount_dash(
        app_server,
        settings=settings,
        root=tmp_path,
        pages=None,
        layout=html.Div("hello"),
        background=False,
        secret_key="test",
    )

    @app.server.route("/whoami")
    def whoami():
        return users.current_user().id

    try:
        assert TestClient(app_server).get("/whoami").text == "josé-núñez"
        assert users.current_user().name == "José Núñez"  # outside requests too
    finally:
        users._reset()


def test_without_pages_a_layout_is_needed(tmp_path):
    pytest.importorskip("fastapi")
    pytest.importorskip("a2wsgi")
    pytest.importorskip("dash.development.base_component")
    app_server = server.create_server("Example App")
    with pytest.raises(ValueError, match="needs a layout"):
        server.mount_dash(
            app_server,
            title="Example App",
            root=tmp_path,
            background=False,
        )


# ------------------------------------------------------------- settings


def test_explicit_values_win_then_settings_then_defaults():
    settings = types.SimpleNamespace(port=8050, pages=None)
    chosen, marker = server.chosen, server.FROM_SETTINGS
    assert chosen(9000, settings, "port", 8000) == 9000  # explicit wins
    assert chosen(marker, settings, "port", 8000) == 8050  # then settings
    assert chosen(marker, settings, "host", "localhost") == "localhost"  # default
    assert chosen(marker, None, "port", 8000) == 8000  # no settings at all
    # None is a value, not an absence: a single page, asked for either way.
    assert chosen(None, types.SimpleNamespace(pages="pages"), "pages", "x") is None
    assert chosen(marker, settings, "pages", "pages") is None


def test_secrets_are_read_plain_or_wrapped():
    wrapped = types.SimpleNamespace(get_secret_value=lambda: "hidden")
    assert server._secret(wrapped) == "hidden"
    assert server._secret("plain") == "plain" and server._secret(None) is None


def test_server_settings_need_pydantic_and_say_so():
    import importlib

    try:
        importlib.import_module("pydantic_settings")
    except ImportError:
        with pytest.raises(ImportError, match="server"):
            server.ServerSettings  # noqa: B018  (made on first use)
    else:
        assert server.ServerSettings.__name__ == "ServerSettings"


def test_server_settings_read_the_environment_and_hide_the_key():
    pytest.importorskip("pydantic_settings")
    import os

    from pydantic_settings import SettingsConfigDict

    os.environ.update(
        SIFTI_PORT="8050",
        MYAPP_PORT="9100",
        MYAPP_SECRET_KEY="s3cret",
        MYAPP_FEATURES="communities,claim_extract",
    )
    try:
        assert server.ServerSettings().port == 8050  # sifti's own prefix

        class Settings(server.ServerSettings):
            model_config = SettingsConfigDict(env_prefix="myapp_")
            service_url: str = "http://localhost:9000"

        settings = Settings()
    finally:
        names = ("SIFTI_PORT", "MYAPP_PORT", "MYAPP_SECRET_KEY", "MYAPP_FEATURES")
        for name in names:
            del os.environ[name]
    assert settings.port == 9100 and settings.host == "localhost"  # inherited
    assert settings.service_url == "http://localhost:9000"  # the app's own
    assert "s3cret" not in repr(settings)  # masked wherever it's shown
    assert server._secret(settings.secret_key) == "s3cret"
    assert settings.features == ["communities", "claim_extract"]  # plain text
    assert server.ServerSettings().features is None  # unset: no feature folders


# -------------------------------------------------------------- errors


def test_error_responses_document_fastapis_own_error_shape():
    import importlib

    try:
        importlib.import_module("pydantic")
    except ImportError:
        with pytest.raises(ImportError, match="server"):
            server.error_responses(404)
        return
    responses = server.error_responses(404, 422)
    assert responses[404]["description"] == "Not Found"
    assert responses[422]["description"] == "Unprocessable Content" or (
        responses[422]["description"] == "Unprocessable Entity"  # older Pythons
    )
    model = responses[404]["model"]
    assert model is server.ErrorDetail  # made once, then the same class
    assert model(detail="no claim 42").model_dump() == {"detail": "no claim 42"}


def test_a_route_raising_http_errors_answers_with_detail_and_documents_it():
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi import HTTPException
    from fastapi.testclient import TestClient

    app_server = server.create_server("Example App")

    @app_server.get("/claims/{claim_id}", responses=server.error_responses(404))
    async def get_claim(claim_id: int):
        raise HTTPException(status_code=404, detail=f"no claim {claim_id}")

    client = TestClient(app_server)
    answer = client.get("/claims/42")
    assert answer.status_code == 404  # a real error status, not 200
    assert answer.json() == {"detail": "no claim 42"}
    documented = client.get("/openapi.json").json()
    assert "ErrorDetail" in documented["components"]["schemas"]


# ------------------------------------------------------------- features


def pages_tree(root, unique):
    """A pages folder: two always-on pages, an enabled feature with a helper
    and a nested folder, and a disabled feature whose files mustn't run.
    Each page records that it ran; `unique` keeps names apart between tests."""
    ran = root / "ran.txt"
    pages = root / "pages"

    def page(relative, extra=""):
        path = pages / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            f"{extra}\nwith open({str(ran)!r}, 'a') as log:\n"
            f"    log.write(__name__ + '\\n')\n",
        )

    page(f"home_{unique}.py")
    page(f"about_{unique}.py")
    page(f"ok_{unique}/_shared.py")  # a helper: not a page itself
    page(f"ok_{unique}/overview.py", extra="from ._shared import __name__ as helper")
    page(f"ok_{unique}/deeper/detail.py")
    page(f"off_{unique}/secret.py", extra="raise RuntimeError('a disabled page ran')")
    return pages, ran


def forget(prefixes):
    for name in [name for name in sys.modules if name.startswith(prefixes)]:
        del sys.modules[name]


def test_only_enabled_features_pages_are_imported(tmp_path):
    pages, ran = pages_tree(tmp_path, "a")
    try:
        imported, skipped = server.import_pages(pages, ["ok_a"])
        assert imported == [
            "about_a",
            "home_a",
            "ok_a.deeper.detail",
            "ok_a.overview",
        ]  # relative names: Dash infers /ok-a/overview, as it would itself
        assert skipped == ["off_a"]
        lines = ran.read_text().split()
        assert "ok_a._shared" in lines  # imported by its page, relatively
        assert not any(line.startswith("off_a") for line in lines)  # never ran
    finally:
        forget(("home_a", "about_a", "ok_a", "off_a"))


def test_features_without_folders_are_fine_and_logged(tmp_path, caplog):
    pages, ran = pages_tree(tmp_path, "b")
    try:
        with caplog.at_level(logging.INFO, logger="sifti"):
            imported, skipped = server.import_pages(pages, ["ok_b", "bulk_export"])
        assert "ok_b.overview" in imported and skipped == ["off_b"]
        # Said once at startup, where a misspelled feature would show too.
        assert "features without a pages folder: bulk_export" in caplog.text
    finally:
        forget(("home_b", "about_b", "ok_b", "off_b"))


def test_each_page_imported_gets_its_layout_as_dashs_own_import_gives_it(tmp_path):
    dash = pytest.importorskip("dash")
    import importlib.util

    if importlib.util.find_spec("dash.dash"):  # a real Dash: pages need an app
        dash.Dash(__name__, use_pages=True, pages_folder="")
    pages = tmp_path / "pages"
    pages.mkdir()
    # register_page comes first, before the file defines its layout (Dash
    # refuses every request with a page registered without one).
    (pages / "laid_out_g.py").write_text(
        "import dash\n"
        "dash.register_page(__name__, path='/laid-out')\n"
        "def layout(**query):\n"
        "    return 'drawn'\n",
    )
    (pages / "given_g.py").write_text(
        "import dash\n"
        "dash.register_page(__name__, path='/given', layout='given')\n"
        "layout = 'the file\\'s, not used'\n",
    )
    try:
        server.import_pages(pages, [])
        registry = dash.page_registry
        assert registry["laid_out_g"]["layout"] is sys.modules["laid_out_g"].layout
        if "supplied_layout" in registry["given_g"]:  # a real Dash says so
            assert registry["given_g"]["layout"] == "given"  # register_page's
    finally:
        forget(("laid_out_g", "given_g"))
        for name in ("laid_out_g", "given_g"):
            dash.page_registry.pop(name, None)


def test_pages_cannot_shadow_loaded_modules(tmp_path):
    pages = tmp_path / "pages"
    pages.mkdir()
    (pages / "json.py").write_text("raise RuntimeError('must not run')")
    with pytest.raises(ImportError, match="clashes with module 'json'"):
        server.import_pages(pages, [])
    import json  # noqa: F401  (still the standard library's)

    assert hasattr(sys.modules["json"], "dumps")


def test_a_failing_page_leaves_nothing_half_loaded(tmp_path):
    pages = tmp_path / "pages"
    pages.mkdir()
    (pages / "broken_c.py").write_text("raise ValueError('a bug in the page')")
    with pytest.raises(ValueError, match="a bug in the page"):
        server.import_pages(pages, [])
    assert "broken_c" not in sys.modules


def test_enabled_features_are_the_ones_listed():
    server._set_enabled_features(["communities"])
    assert "communities" in server.enabled_features()
    assert "claim_extract" not in server.enabled_features()
    server._set_enabled_features(None)
    assert server.enabled_features() == frozenset()


def test_features_arrive_as_lists_json_or_comma_separated_text():
    as_list = server.feature_list
    assert as_list("communities, claim_extract") == ["communities", "claim_extract"]
    both = ["communities", "claim_extract"]
    assert as_list('["communities", "claim_extract"]') == both
    assert as_list(["communities,claim_extract", "communities"]) == [
        "communities",
        "claim_extract",
    ]  # repeated command-line flags, possibly comma-joined; no duplicates
    assert as_list("") == [] and as_list([]) == []  # using features: none on
    assert as_list(None) is None  # not using features at all


# ------------------------------------------------------- unexpected errors


def test_error_bodies_say_what_and_which_but_trace_only_when_asked():
    try:
        raise ValueError("bad claim id")
    except ValueError as caught:
        error = caught
    quiet = server.error_body(error, error_id="3f9a2c1b", show_traceback=False)
    assert quiet == {
        "detail": "ValueError: bad claim id (error 3f9a2c1b)",
        "error_id": "3f9a2c1b",
    }
    loud = server.error_body(error, error_id="3f9a2c1b", show_traceback=True)
    assert "raise ValueError" in "".join(loud["traceback"])
    assert len(server.new_error_id()) == 8
    assert server.new_error_id() != server.new_error_id()


def test_routes_unexpected_errors_are_answered_and_logged(caplog):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi import HTTPException
    from fastapi.testclient import TestClient

    def app_with(debug):
        app_server = server.create_server(
            settings=types.SimpleNamespace(title="Example App", debug=debug),
        )

        @app_server.get("/broken")
        async def broken():
            raise RuntimeError("the database is down")

        @app_server.get("/missing")
        async def missing():
            raise HTTPException(status_code=404, detail="no such claim")

        # The server still re-raises after answering; a client sees the answer.
        return TestClient(app_server, raise_server_exceptions=False)

    with caplog.at_level(logging.ERROR, logger="sifti"):
        answer = app_with(debug=False).get("/broken")
    body = answer.json()
    assert answer.status_code == 500 and "traceback" not in body
    assert body["detail"].startswith("RuntimeError: the database is down (error ")
    assert body["error_id"] in caplog.text  # the log has it, with the trace
    assert "traceback" in app_with(debug=True).get("/broken").json()
    deliberate = app_with(debug=False).get("/missing")
    assert deliberate.status_code == 404  # HTTPExceptions: untouched
    assert deliberate.json() == {"detail": "no such claim"}


# ------------------------------------------------------------------ React


def test_react_19_is_chosen_for_mantine_3_unless_said_otherwise():
    choose = server.resolve_react_version
    mantine_3 = types.SimpleNamespace(__version__="3.0.0")
    mantine_2 = types.SimpleNamespace(__version__="2.8.1")
    quiet = {}
    assert choose(mantine_3, "auto", quiet) == "19.2.4"  # DMC 3 needs React 19
    assert choose(mantine_2, "auto", quiet) is None  # Dash's default suits it
    # Already set in the environment: Dash reads it itself.
    assert choose(mantine_3, "auto", {"REACT_VERSION": "19.2.4"}) is None
    assert choose(mantine_3, "18.3.1", quiet) == "18.3.1"  # asked for: used as is
    assert choose(mantine_3, None, quiet) is None  # None: Dash's own default
    assert choose(types.SimpleNamespace(), "auto", quiet) is None  # no version known


def test_siftflo_with_mantine_2_says_to_upgrade(caplog):
    """siftflo (sifti.flows) needs React 19; Mantine Components 2 needs 18."""
    choose = server.resolve_react_version
    mantine_3 = types.SimpleNamespace(__version__="3.1.0")
    mantine_2 = types.SimpleNamespace(__version__="2.8.1")
    with caplog.at_level("WARNING"):
        assert choose(mantine_3, "auto", {}, flows=True) == "19.2.4"
        assert not caplog.records
        assert choose(mantine_2, "auto", {}, flows=True) is None  # Mantine's 18
    assert "upgrade Mantine Components" in caplog.text


def test_create_server_sets_features_before_dash_is_mounted():
    pytest.importorskip("fastapi")
    server._set_enabled_features(None)
    settings = types.SimpleNamespace(title="Example App", features="bulk_export")
    server.create_server(settings=settings)
    # Known before mount_dash, so routers can be gated in the natural order.
    assert "bulk_export" in server.enabled_features()
    server._set_enabled_features(None)


# ------------------------------------------------------------ resources


@dataclasses.dataclass
class Shared:
    """An app's resources, as an app would define them."""

    manager: str = "a corpus manager"
    chat: str = "an LLM client"


def test_resources_given_are_returned_typed_and_nested():
    with server.use_app_resources(Shared()) as given:
        assert server.app_resources() is given
        assert server.app_resources(Shared).chat == "an LLM client"
        with server.use_app_resources(Shared(chat="another")):
            assert server.app_resources(Shared).chat == "another"  # innermost
        assert server.app_resources(Shared) is given  # the outer one again
        with pytest.raises(TypeError, match="are a dict, not a Shared"):
            with server.use_app_resources({"manager": "x"}):
                server.app_resources(Shared)


def test_no_resources_is_an_error_that_says_where_they_come_from():
    with pytest.raises(LookupError, match=r"mount_dash\(resources=...\)"):
        server.app_resources()


def test_mount_dash_keeps_resources_before_pages_are_imported(tmp_path):
    pytest.importorskip("fastapi")
    pytest.importorskip("a2wsgi")
    pytest.importorskip("dash.development.base_component")  # a real Dash
    pages = tmp_path / "pages"
    pages.mkdir()
    # A page that uses them as it's imported: they're there already.
    (pages / "uses_resources_d.py").write_text(
        "import dash\n"
        "from sifti.server import app_resources\n"
        "dash.register_page(__name__, path='/')\n"
        "CHAT = app_resources().chat\n"
        "layout = dash.html.Div(CHAT)\n",
    )
    settings = types.SimpleNamespace(title="Example App", debug=False)
    resources = Shared(chat="a page's LLM client")
    try:
        app = server.mount_dash(
            server.create_server(settings=settings),
            settings=settings,
            root=tmp_path,
            features=[],  # sifti imports the pages, after the resources
            resources=resources,
            background=False,
            secret_key="test",
        )
        assert getattr(app, server.RESOURCES_ATTRIBUTE) is resources
        assert server.app_resources(Shared) is resources
        assert sys.modules["uses_resources_d"].CHAT == "a page's LLM client"
    finally:
        forget(("uses_resources_d",))
        server._set_enabled_features(None)


def test_routes_get_their_own_servers_resources():
    pytest.importorskip("starlette")
    from starlette.applications import Starlette
    from starlette.requests import Request

    def request_to(app):
        return Request({"type": "http", "headers": [], "app": app})

    first, second = Starlette(), Starlette()
    first.state.sifti_resources = Shared(chat="the first's")
    second.state.sifti_resources = Shared(chat="the second's")
    resources = server.resources_of(Shared)
    assert resources is server.resources_of(Shared)  # one, for overrides
    assert resources.__annotations__["request"] is Request
    assert resources(request_to(first)).chat == "the first's"
    assert resources(request_to(second)).chat == "the second's"
    with pytest.raises(LookupError, match="mount_dash"):
        resources(request_to(Starlette()))
    second.state.sifti_resources = {"chat": "not a Shared"}
    with pytest.raises(TypeError, match="not a Shared"):
        resources(request_to(second))


def test_a_dash_request_gets_its_own_apps_resources():
    pytest.importorskip("flask")
    import flask

    first, second = flask.Flask("first"), flask.Flask("second")
    first.extensions[server.RESOURCES_ATTRIBUTE] = Shared(chat="the first's")
    second.extensions[server.RESOURCES_ATTRIBUTE] = Shared(chat="the second's")
    # The serving app's, though the second was made last (dash.get_app()'s).
    with first.test_request_context("/"):
        assert server.app_resources(Shared).chat == "the first's"
    with second.test_request_context("/"):
        assert server.app_resources(Shared).chat == "the second's"
        with server.use_app_resources(Shared(chat="a test's")):
            assert server.app_resources(Shared).chat == "a test's"  # tests win


def test_mount_dash_includes_routers_reached_before_dash_with_resources_and_user(
    tmp_path,
):
    pytest.importorskip("fastapi")
    pytest.importorskip("a2wsgi")
    pytest.importorskip("httpx")
    pytest.importorskip("dash.development.base_component")  # a real Dash
    from typing import Annotated

    from dash import html
    from fastapi import APIRouter, Depends
    from fastapi.testclient import TestClient

    from sifti.users import User, current_user, user_of

    App = Annotated[Shared, Depends(server.resources_of(Shared))]
    CurrentUser = Annotated[User | None, Depends(user_of())]
    router = APIRouter()

    @router.get("/api/mine")
    def mine(app: App, user: CurrentUser):
        deeper = current_user()  # what code under the route reads
        return {
            "chat": app.chat,
            "user": user.id if user else None,
            "deeper": deeper.id if deeper else None,
        }

    settings = types.SimpleNamespace(
        title="Example App",
        debug=False,
        user_header="X-Forwarded-User",
    )
    app_server = server.create_server(settings=settings)
    server.mount_dash(
        app_server,
        settings=settings,
        root=tmp_path,
        pages=None,
        layout=html.Div("hello"),
        background=False,
        secret_key="test",
        resources=Shared(chat="a route's LLM client"),
        routers=[router],  # included before Dash takes "/"
    )
    client = TestClient(app_server)
    answer = client.get("/api/mine", headers={"X-Forwarded-User": "rosa"}).json()
    assert answer == {"chat": "a route's LLM client", "user": "rosa", "deeper": "rosa"}
    assert client.get("/api/mine").json()["user"] is None  # nobody
    # A test can replace either dependency.
    app_server.dependency_overrides[user_of()] = lambda: User(id="sam", name="Sam")
    app_server.dependency_overrides[server.resources_of(Shared)] = lambda: Shared(
        chat="a fake",
    )
    replaced = client.get("/api/mine").json()
    assert (replaced["chat"], replaced["user"]) == ("a fake", "sam")
    assert client.get("/").status_code == 200  # and Dash still has the rest


def test_mount_dash_installs_an_apps_callbacks_into_it_alone(tmp_path):
    pytest.importorskip("fastapi")
    pytest.importorskip("a2wsgi")
    pytest.importorskip("dash.dash")  # a real Dash
    from dash import Input, Output, html

    from sifti.callbacks import Callbacks

    app_callbacks = Callbacks("notes")

    @app_callbacks.callback(Output("note-out", "children"), Input("note-in", "value"))
    def echo(value):
        return server.app_resources(Shared).chat

    settings = types.SimpleNamespace(title="Example App", debug=False)

    def made(callbacks, chat):
        return server.mount_dash(
            server.create_server(settings=settings),
            settings=settings,
            root=tmp_path,
            pages=None,
            layout=html.Div([html.Div(id="note-in"), html.Div(id="note-out")]),
            background=False,
            secret_key="test",
            resources=Shared(chat=chat),
            callbacks=callbacks,
        )

    mine = made([app_callbacks], "mine")
    other = made([], "other")
    assert "note-out.children" in mine.callback_map
    assert "note-out.children" not in other.callback_map  # not Dash's global list
    assert app_callbacks.installed_in(mine) and not app_callbacks.installed_in(other)
    # The function itself is unchanged, for tests: with resources given.
    with server.use_app_resources(Shared(chat="a test's")):
        assert echo("x") == "a test's"


# ------------------------------------------------------- settings handoff


def test_settings_are_handed_to_new_processes_through_the_environment():
    class Settings:  # shaped like pydantic settings: config, fields, values
        model_config = {"env_prefix": "myapp_"}
        model_fields = dict.fromkeys(
            ["port", "debug", "features", "secret_key", "pages"],
        )

        port = 8050
        debug = True
        features = ["communities", "claim_viz"]
        secret_key = types.SimpleNamespace(get_secret_value=lambda: "s3cret")
        pages = None  # unset: left out, so the default applies there too

    environ = {}
    written = server.export_settings(Settings(), environ)
    assert (
        environ
        == written
        == {
            "MYAPP_PORT": "8050",
            "MYAPP_DEBUG": "true",
            "MYAPP_FEATURES": '["communities", "claim_viz"]',  # read back as a list
            "MYAPP_SECRET_KEY": "s3cret",
        }
    )
    as_list = server.feature_list(environ["MYAPP_FEATURES"])
    assert as_list == ["communities", "claim_viz"]
    # Not pydantic settings: nothing to export, nothing written.
    assert server.export_settings(types.SimpleNamespace(port=1), environ) == {}


def test_exported_settings_read_back_in_a_fresh_settings_object():
    pytest.importorskip("pydantic_settings")
    from pydantic_settings import SettingsConfigDict

    class Settings(server.ServerSettings):
        model_config = SettingsConfigDict(env_prefix="handoff_")

    environ = {}
    given = Settings(
        port=8050,
        debug=True,
        features=["communities"],
        secret_key="k",
    )
    import os

    exported = server.export_settings(given, environ)
    os.environ.update(exported)
    try:
        rebuilt = Settings()  # as the factory would, in uvicorn's new process
    finally:
        for name in exported:
            del os.environ[name]
    rebuilt_values = (rebuilt.port, rebuilt.debug, rebuilt.features)
    assert rebuilt_values == (8050, True, ["communities"])
    assert server._secret(rebuilt.secret_key) == "k"


# ------------------------------------------- Mantine Components 2.x and 3.x


def test_notifications_come_from_the_notification_container():
    class Container:
        pass

    current = types.SimpleNamespace(NotificationContainer=Container)
    assert server.notifications_component(current) is Container
    assert server.notifications_component(types.SimpleNamespace()) is None


def test_the_default_layout_works_without_a_notifications_component():
    made = []

    def component(name):
        return lambda *children, **props: made.append(name) or (name, children)

    dmc = types.SimpleNamespace(
        AppShell=component("AppShell"),
        AppShellMain=component("AppShellMain"),
    )
    dash = types.SimpleNamespace(
        dcc=types.SimpleNamespace(Location=component("Location")),
        page_container="pages",
    )
    server.default_layout(dash, dmc)
    assert made == ["Location", "AppShellMain", "AppShell"]  # no notifications area


def real_mantine():
    """The installed Mantine Components, if it's the real one (its compiled
    imports module), not the sandbox's stand-in."""
    pytest.importorskip("dash.development.base_component")
    pytest.importorskip("dash_mantine_components._imports_")
    import dash_mantine_components

    return dash_mantine_components


def test_the_default_layout_builds_with_the_installed_mantine():
    dmc = real_mantine()
    import dash

    dash.Dash(__name__, use_pages=True, pages_folder="")  # page_container needs pages
    layout = server.default_layout(dash, dmc)
    kinds = [type(child).__name__ for child in layout.children]
    assert kinds[0] == "Location" and kinds[-1] == "AppShellMain"
    assert any(kind.startswith("Notification") for kind in kinds), dmc.__version__


def test_react_is_chosen_for_the_installed_mantine():
    dmc = real_mantine()
    major = int(dmc.__version__.split(".")[0])
    expected = "19.2.4" if major >= 3 else None  # 2.x: Dash's React 18
    assert server.resolve_react_version(dmc, "auto", {}) == expected, dmc.__version__


# ------------------------------------------------------------------ versions


def test_versions_come_from_installed_packages():
    from importlib.metadata import version

    # pandas: installed wherever sifti is (its base dependency).
    assert server.package_version("pandas") == version("pandas")
    assert server.package_version("no-such-package-anywhere") is None
    assert server.package_version("no-such-package-anywhere", "dev") == "dev"


def test_the_apps_version_appears_in_status_and_the_api_docs():
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    settings = types.SimpleNamespace(title="Example App", version="1.4.0")
    client = TestClient(server.create_server(settings=settings))
    assert client.get("/status").json()["version"] == "1.4.0"
    assert client.get("/openapi.json").json()["info"]["version"] == "1.4.0"
