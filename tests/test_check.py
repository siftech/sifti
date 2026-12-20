"""check_app: what an app lacks for sifti's components, said plainly."""

import types

import pytest

pytest.importorskip("flask")
pytest.importorskip("dash_mantine_components")

import dash_mantine_components as dmc  # noqa: E402
import flask  # noqa: E402
from dash import html  # noqa: E402

from sifti import check, named_colors  # noqa: E402
from sifti.check import ADVICE, ERROR, check_app  # noqa: E402


class FakeDash:
    """As much of a Dash app as check_app and sifti.install read."""

    def __init__(self, layout=None):
        self.server = flask.Flask(f"app{id(self)}")
        self.callback_map = {}
        self.layout = layout

    def callback(self, *arguments, **options):
        return lambda function: function

    def clientside_callback(self, *arguments, **options):
        return None


def topics(problems, level=None):
    return [problem.topic for problem in problems if level in (None, problem.level)]


def set_up(app):
    """What mount_dash would have done for an app it made."""
    import sifti
    from sifti.i18n import install_locale
    from sifti.theme import install_theme

    sifti.install(app)
    install_theme(app.server)
    install_locale(app.server)
    return app


def complete_layout(*children):
    from sifti.notifications import NotificationCenter

    return dmc.MantineProvider([NotificationCenter(), *children])


@pytest.fixture(autouse=True)
def no_named_colors_and_react_19(monkeypatch):
    """No named colors, and React 19, as mount_dash would choose for
    Mantine 3: a stand-in app chooses none, and Dash's own choice is
    whatever an earlier test in the process left (React 18 if none). The
    React test sets its own."""
    monkeypatch.setattr(named_colors, "_COLORS", {})
    monkeypatch.setenv("REACT_VERSION", "19.2.4")


def test_a_bare_dash_app_hears_what_it_lacks_errors_first():
    problems = check_app(FakeDash(html.Div("hello")))
    assert topics(problems, ERROR) == ["sifti's callbacks", "Mantine's provider"]
    assert set(topics(problems, ADVICE)) == {"themes", "languages", "notifications"}
    assert problems[0].level == ERROR and problems[-1].level == ADVICE
    # Each says what to do, in a line one can act on.
    assert "sifti.install(app)" in str(problems[0])


def test_an_app_set_up_as_mount_dash_would_is_all_set():
    assert check_app(set_up(FakeDash(complete_layout(html.Div("hello"))))) == []


def test_a_layout_function_is_built_as_a_page_load_would():
    built = []

    def layout():
        built.append(flask.has_request_context())
        return complete_layout()

    assert check_app(set_up(FakeDash(layout))) == []
    assert built == [True]  # in a request, made up for it

    def broken():
        raise KeyError("corpus")

    (problem,) = check_app(set_up(FakeDash(broken)))
    assert problem.topic == "layout" and "KeyError" in problem.message


def test_pins_without_profiles_save_nothing():
    from sifti.pins import PIN_CLASS

    # A pin as PinToggle draws one (its own drawing depends on profiles).
    pin = html.Button(className=PIN_CLASS)
    app = set_up(FakeDash(complete_layout(html.Div(pin))))
    assert topics(check_app(app)) == ["pins"]
    from sifti.profile import MemoryProfileStore, install_profile

    install_profile(app.server, store=MemoryProfileStore())
    assert check_app(app) == []


def test_named_colors_registered_but_not_served():
    from sifti.named_colors import add_named_colors, register_colors

    register_colors({"running": ("#1c7ed6", "#74c0fc")})
    app = set_up(FakeDash(complete_layout()))
    app.config = types.SimpleNamespace(
        get=lambda key, default=None: default,
        external_stylesheets=[],
    )
    (problem,) = check_app(app)
    assert problem.topic == "named colors" and "running" in problem.message
    add_named_colors(app)
    assert check_app(app) == []


def test_mantine_3_on_react_18_is_an_error(monkeypatch):
    monkeypatch.setattr(dmc, "__version__", "3.1.0", raising=False)
    monkeypatch.setenv("REACT_VERSION", "18.3.1")
    app = set_up(FakeDash(complete_layout()))
    assert topics(check_app(app)) == ["React"]
    monkeypatch.setenv("REACT_VERSION", "19.2.4")
    assert check_app(app) == []


def test_a_server_is_checked_through_the_apps_mount_dash_put_on_it():
    server = types.SimpleNamespace(state=types.SimpleNamespace())
    (problem,) = check_app(server)
    assert problem.topic == "app"  # nothing mounted: said so
    server.state.sifti_dash_apps = [set_up(FakeDash(complete_layout()))]
    assert check_app(server) == []
    # A page's layout instead of the app's.
    assert topics(check_app(server, layout=html.Div("a page"))) == [
        "Mantine's provider",
        "notifications",
    ]


def test_the_command_says_all_set_or_fails_on_errors(tmp_path, monkeypatch):
    (tmp_path / "good_app_c.py").write_text(
        "import dash_mantine_components as dmc\n"
        "from sifti.notifications import NotificationCenter\n"
        "from test_check import FakeDash, set_up\n"
        "def create_app():\n"
        "    return set_up(FakeDash(dmc.MantineProvider([NotificationCenter()])))\n"
        "bare = FakeDash(None)\n",
    )
    import os

    monkeypatch.setattr(os, "getcwd", lambda: str(tmp_path))  # where it looks
    printed = []
    monkeypatch.setattr("builtins.print", lambda *line: printed.append(line[0]))
    assert check.main(["good_app_c:create_app"]) == 0  # a factory, called
    assert printed.pop() == "sifti: all set."
    assert check.main(["good_app_c:bare"]) == 1
    assert any(str(line).startswith("error: layout") for line in printed)
    assert check.main([]) == 2
