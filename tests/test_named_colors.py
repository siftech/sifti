"""Named colors: registered once, with light and dark values, and given to
CSS (as variables), components (as var()), and Python (as values)."""

import types

import pytest

from sifti import named_colors
from sifti.named_colors import (
    NamedColor,
    add_named_colors,
    color_named,
    color_variable,
    is_dark,
    named_colors_css,
    register_colors,
)
from sifti.theme import DARK, LIGHT, Theme, use_theme


@pytest.fixture(autouse=True)
def no_colors(monkeypatch):
    """Each test starts with none registered, and leaves none behind: the
    registry is the whole process's, as an app's would be."""
    monkeypatch.setattr(named_colors, "_COLORS", {})


def test_a_color_has_a_value_for_light_pages_and_one_for_dark():
    register_colors({"running": ("#1c7ed6", "#74c0fc"), "done": "#2f9e44"})
    assert named_colors.named_colors() == {
        "running": NamedColor("#1c7ed6", "#74c0fc"),
        "done": NamedColor("#2f9e44", "#2f9e44"),  # one value: both
    }
    assert color_named("running", Theme(app=LIGHT)) == "#1c7ed6"
    assert color_named("running", Theme(app=DARK)) == "#74c0fc"
    with use_theme(Theme(app=DARK)):
        assert color_named("running") == "#74c0fc"  # the current theme's


def test_names_are_kept_as_css_can_hold_them():
    register_colors({"Needs review": "orange", "on_hold": "gray"})
    assert set(named_colors.named_colors()) == {"needs-review", "on-hold"}
    assert color_variable("needs_review") == "var(--sifti-color-needs-review)"
    with pytest.raises(ValueError, match="letters, digits, and hyphens"):
        register_colors({"2nd": "red"})


def test_a_value_that_could_break_the_stylesheet_is_refused():
    register_colors({"kept": "teal"})
    with pytest.raises(ValueError, match="bad: a color is a CSS color"):
        register_colors({"fine": "blue", "bad": "red; } body { display: none"})
    assert set(named_colors.named_colors()) == {"kept"}  # all or nothing
    with pytest.raises(ValueError, match="a pair is"):
        register_colors({"odd": ("a", "b", "c")})


def test_an_unknown_name_says_which_are_registered():
    register_colors({"done": "green"})
    with pytest.raises(KeyError, match="registered: done"):
        color_variable("failed")
    with pytest.raises(KeyError, match="no color named 'failed'"):
        color_named("failed")


def test_registering_again_replaces():
    register_colors({"done": "green"})
    register_colors({"done": ("#2f9e44", "#8ce99a")})
    assert color_named("done", Theme(app=DARK)) == "#8ce99a"


def test_the_stylesheet_switches_with_mantines_color_scheme():
    register_colors({"running": ("#1c7ed6", "#74c0fc")})
    css = named_colors_css()
    light, dark = css.split(":root[data-mantine-color-scheme=")
    assert "--sifti-color-running: #1c7ed6;" in light
    assert '"dark"]' in dark and "--sifti-color-running: #74c0fc;" in dark


def test_with_nothing_registered_the_stylesheet_is_only_a_comment():
    assert named_colors_css().startswith("/*") and "{" not in named_colors_css()


def test_light_and_dark_themes_are_told_apart():
    assert not is_dark(Theme(app=LIGHT))
    assert is_dark(Theme(app=DARK))


class FakeFlask:
    """The parts of Flask add_named_colors uses: routes and responses."""

    def __init__(self):
        self.view_functions = {}

    def add_url_rule(self, rule, endpoint, view):
        self.rule = rule
        self.view_functions[endpoint] = view

    def response_class(self, body, mimetype):
        return types.SimpleNamespace(body=body, mimetype=mimetype, headers={})


def fake_dash(prefix="/"):
    config = {"requests_pathname_prefix": prefix, "external_stylesheets": ["m.css"]}
    config = types.SimpleNamespace(get=config.get, **config)
    return types.SimpleNamespace(server=FakeFlask(), config=config)


def test_a_dash_app_serves_the_stylesheet_and_links_it():
    app = fake_dash()
    assert add_named_colors(app) == "/_sifti/colors.css"
    assert app.server.rule == "/_sifti/colors.css"
    assert app.config.external_stylesheets == ["m.css", "/_sifti/colors.css"]
    # Made when asked for: colors registered after setup are served too.
    register_colors({"done": "green"})
    response = app.server.view_functions["sifti_named_colors"]()
    assert response.mimetype == "text/css" and "--sifti-color-done" in response.body
    assert response.headers["Cache-Control"] == "no-cache"
    add_named_colors(app)  # twice: still one route and one link
    assert app.config.external_stylesheets.count("/_sifti/colors.css") == 1


def test_an_app_under_a_path_links_the_stylesheet_there():
    app = fake_dash(prefix="/tools/")
    assert add_named_colors(app) == "/tools/_sifti/colors.css"
    assert app.server.rule == "/_sifti/colors.css"  # Dash's routes stay at /
