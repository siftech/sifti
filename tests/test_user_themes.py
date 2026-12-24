"""Each user's theme: chosen in the page, kept in a cookie, drawn in every
request (and background callback) of theirs."""

import types

import pytest

from sifti import theme as themes
from sifti.theme import (
    DARK,
    LIGHT,
    THEME_COOKIE,
    Theme,
    current_theme,
    default_theme_name,
    install_theme,
    set_user_theme,
    theme_from_request,
    use_theme,
    user_theme_name,
)


@pytest.fixture
def offering_choices(monkeypatch):
    """An app where users choose themes (install_theme ran), undone after."""
    monkeypatch.setattr(themes, "_theme_cookie", THEME_COOKIE)


def test_a_cookie_names_a_registered_theme_or_nothing():
    assert theme_from_request("dark").app == DARK
    assert theme_from_request(None) is None
    assert theme_from_request("") is None
    assert theme_from_request("retired") is None  # the app's default applies


def test_the_default_is_known_by_its_registered_name():
    assert default_theme_name() == "light"


def test_each_request_is_drawn_in_its_users_theme_and_nothing_leaks(monkeypatch):
    flask = pytest.importorskip("flask")
    monkeypatch.setattr(themes, "_theme_cookie", None)  # put back after
    server = flask.Flask("theme-test")
    install_theme(server)

    @server.route("/")
    def page():
        return f"{current_theme().app.name}/{user_theme_name()}"

    client = server.test_client()
    assert client.get("/").get_data(as_text=True) == "light/None"  # no choice
    client.set_cookie(THEME_COOKIE, "dark")
    assert client.get("/").get_data(as_text=True) == "dark/dark"
    client.set_cookie(THEME_COOKIE, "retired")  # no longer registered
    assert client.get("/").get_data(as_text=True) == "light/None"
    assert current_theme().app == LIGHT  # nothing leaked out of the requests
    assert user_theme_name() is None


def test_a_choice_made_in_a_callback_is_kept_and_used_at_once(monkeypatch):
    dash = pytest.importorskip("dash")
    cookies = {}
    response = types.SimpleNamespace(
        set_cookie=lambda name, value, **options: cookies.update({name: value}),
    )
    monkeypatch.setattr(
        dash, "callback_context", types.SimpleNamespace(response=response)
    )
    token = themes._chosen_name.set(None)  # as install_theme would, per request
    try:
        with use_theme(Theme(app=LIGHT)):
            assert set_user_theme("dark").app == DARK
            assert current_theme().app == DARK  # this request, already
            assert user_theme_name() == "dark"
    finally:
        themes._chosen_name.reset(token)
    assert cookies == {THEME_COOKIE: "dark"}  # later requests
    with pytest.raises(KeyError, match="registered: light, dark"):
        set_user_theme("dusk")


def test_a_background_callback_draws_in_its_starters_theme(
    offering_choices, monkeypatch
):
    from sifti import users

    # In another process, with no request: the headers Dash copied over.
    copied = {"Cookie": "session=abc; sifti_theme=dark"}
    monkeypatch.setattr(users, "_callback_headers", lambda: copied)
    assert current_theme().app == DARK
    assert user_theme_name() == "dark"
    copied["Cookie"] = "session=abc"  # no choice made
    assert current_theme().app == LIGHT and user_theme_name() is None
    with use_theme(Theme(app=LIGHT)):  # what a callback sets still wins
        copied["Cookie"] = "sifti_theme=dark"
        assert current_theme().app == LIGHT


def test_apps_offering_no_choice_never_look_for_one(monkeypatch):
    from sifti import users

    monkeypatch.setattr(themes, "_theme_cookie", None)

    def looked() -> None:
        raise AssertionError("looked for a cookie in an app offering no choice")

    monkeypatch.setattr(users, "_callback_headers", looked)
    assert current_theme().app == LIGHT


# --------------------------------------------------------------- the chooser


def chooser_pieces(component, kind):
    found = [component] if type(component).__name__ == kind else []
    children = getattr(component, "children", None)
    if children is None or isinstance(children, str):
        return found
    if not isinstance(children, (list, tuple)):
        children = [children]
    return found + [
        piece for child in children for piece in chooser_pieces(child, kind)
    ]


def test_the_chooser_offers_each_theme_with_its_colors_and_the_users_choice(
    offering_choices,
    monkeypatch,
):
    pytest.importorskip("dash")
    pytest.importorskip("dash_mantine_components")
    from sifti import users
    from sifti.mantine import ThemeChooser

    monkeypatch.setattr(
        users, "_callback_headers", lambda: {"cookie": "sifti_theme=dark"}
    )
    chooser = ThemeChooser(["light", "dark"], name="page")
    (group,) = chooser_pieces(chooser, "RadioGroup")
    assert group.id == {"type": "sifti-theme-chooser", "name": "page"}
    assert group.value == "dark"  # the user's choice
    light, dark = chooser_pieces(chooser, "Radio")
    assert (light.value, dark.value) == ("light", "dark")
    # Each option's label (a property, not a child): its name, its colors.
    assert chooser_pieces(light.label, "Text")[0].children == "Light"
    swatches = [
        swatch.style["background"]
        for swatch in chooser_pieces(dark.label, "Span")
        if swatch.className == "sifti-theme-swatch"
    ]
    assert swatches == [DARK.background, DARK.surface, DARK.heading, DARK.text]
    with pytest.raises(KeyError, match="no theme named 'dusk'"):
        ThemeChooser(["dusk"])


def test_without_a_choice_the_chooser_shows_the_default():
    pytest.importorskip("dash_mantine_components")
    from sifti.mantine import ThemeChooser

    (group,) = chooser_pieces(ThemeChooser(), "RadioGroup")
    assert group.value == "light"
    radios = chooser_pieces(ThemeChooser(), "Radio")
    assert [radio.value for radio in radios][:2] == ["light", "dark"]


def test_choosing_keeps_the_choice_then_reloads_the_page(monkeypatch):
    dash = pytest.importorskip("dash")
    pytest.importorskip("dash_mantine_components")
    import sifti.mantine  # noqa: F401  (registers the chooser's callbacks)
    from sifti.callbacks import registered_callbacks

    entries = [
        entry
        for entry in registered_callbacks()
        if entry.first_output.component_id.get("type")
        in ("sifti-theme-chosen", "sifti-theme-reload")
    ]
    chosen, reload = entries
    assert not chosen.clientside and reload.clientside
    assert "window.location.reload()" in reload.arguments[0]
    kept = []
    monkeypatch.setattr(themes, "set_user_theme", lambda name: kept.append(name))
    token = themes._chosen_name.set("light")
    try:
        assert chosen.function("dark") == "dark" and kept == ["dark"]
        # The same theme again, or nothing: no cookie, and no reload.
        assert chosen.function("light") is dash.no_update
        assert chosen.function(None) is dash.no_update
    finally:
        themes._chosen_name.reset(token)


def test_the_toggle_offers_the_other_of_two_themes(offering_choices, monkeypatch):
    """A moon (to go dark) unless the user's theme is the dark one, then a
    sun (to go light); the theme it would switch to is kept beside it."""
    pytest.importorskip("dash")
    pytest.importorskip("dash_mantine_components")
    from sifti import users
    from sifti.mantine import ThemeToggle

    def toggle_for(cookie):
        monkeypatch.setattr(users, "_callback_headers", lambda: cookie)
        toggle = ThemeToggle()
        (button,) = chooser_pieces(toggle, "ActionIcon")
        (icon,) = chooser_pieces(button, "DashIconify")
        (tooltip,) = chooser_pieces(toggle, "Tooltip")
        (target,) = [
            store
            for store in chooser_pieces(toggle, "Store")
            if store.id["type"] == "sifti-theme-toggle-target"
        ]
        return button, icon.icon, tooltip.label, target.data

    button, icon, hint, target = toggle_for({"cookie": "sifti_theme=dark"})
    assert button.id == {"type": "sifti-theme-toggle", "name": "toggle"}
    assert (icon, hint, target) == (
        "tabler:sun",
        "Switch to the light theme",
        "light",
    )
    _, icon, hint, target = toggle_for({})  # no choice: the default, light
    assert (icon, hint, target) == ("tabler:moon", "Switch to the dark theme", "dark")
    # Any other theme counts as "not dark": the toggle offers the dark one.
    _, icon, _, target = toggle_for({"cookie": "sifti_theme=amber on black"})
    assert (icon, target) == ("tabler:moon", "dark")
    with pytest.raises(KeyError, match="no theme named 'dusk'"):
        ThemeToggle(dark="dusk")


def test_toggling_keeps_the_other_theme_then_reloads_the_page(monkeypatch):
    dash = pytest.importorskip("dash")
    pytest.importorskip("dash_mantine_components")
    import sifti.mantine  # noqa: F401  (registers the toggle's callbacks)
    from sifti.callbacks import registered_callbacks

    entries = [
        entry
        for entry in registered_callbacks()
        if entry.first_output.component_id.get("type")
        in ("sifti-theme-toggled", "sifti-theme-toggle-reload")
    ]
    toggled, reload = entries
    assert not toggled.clientside and reload.clientside
    assert "window.location.reload()" in reload.arguments[0]
    kept = []
    monkeypatch.setattr(themes, "set_user_theme", lambda name: kept.append(name))
    assert toggled.function(1, "dark") == "dark" and kept == ["dark"]
    assert toggled.function(0, "dark") is dash.no_update  # drawn, not clicked
    assert toggled.function(1, None) is dash.no_update
