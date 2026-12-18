"""The profile panel (sifti.profile_panel): a person's saved preferences,
to forget one by one or reset; drawn again when the theme or language goes
back to its default."""

import json

import pytest

pytest.importorskip("dash_mantine_components")
pytest.importorskip("dash_ag_grid")

from sifti import profile as profiles  # noqa: E402
from sifti.profile import (  # noqa: E402
    THEME_PREFERENCE,
    MemoryProfileStore,
    Owner,
    Preference,
    install_profile,
    register_preferences,
    saved_preferences,
    set_preference,
    use_owner,
)
from sifti.profile_panel import (  # noqa: E402
    PROFILE_FORGET,
    PROFILE_GRID,
    PROFILE_RESET,
    ProfilePanel,
    forget_or_reset,
    preference_rows,
)

ROSA = Owner("user", "rosa-siftie")


@pytest.fixture(autouse=True)
def installed():
    registered = dict(profiles._registered)
    profiles._reset()
    install_profile(
        _StandInServer(), store=MemoryProfileStore(), session_profiles=False
    )
    register_preferences(
        {
            "flows.edge_labels": Preference(
                "hover",
                choices=("always", "hover", "off"),
                label="Edge labels",
                group="Display",
            ),
            "flows.zoom": Preference(1.0, label="Zoom", group="Display"),
        },
    )
    yield
    profiles._reset()
    profiles._registered.clear()
    profiles._registered.update(registered)


def test_the_rows_are_the_saved_preferences_with_their_defaults():
    with use_owner(ROSA):
        assert preference_rows() == []
        set_preference("flows.zoom", 1.5)
        set_preference(THEME_PREFERENCE, "dark")
        rows = preference_rows()
    assert [row["key"] for row in rows] == [THEME_PREFERENCE, "flows.zoom"]
    theme_row, zoom_row = rows
    assert theme_row["setting"] == "Theme" and theme_row["value"] == "Dark"
    assert theme_row["default"] == "the app's default"  # its default is None
    assert zoom_row == {
        "key": "flows.zoom",
        "group": "Display",
        "setting": "Zoom",
        "value": "1.5",
        "default": "1.0",
    }


def test_forgetting_selected_rows_and_resetting():
    with use_owner(ROSA):
        set_preference("flows.zoom", 1.5)
        set_preference("flows.edge_labels", "off")
        rows, redraw = forget_or_reset(1, None, [{"key": "flows.zoom"}], PROFILE_FORGET)
        assert [row["key"] for row in rows] == ["flows.edge_labels"]
        assert redraw == []  # nothing that changes how the page is drawn
        set_preference(THEME_PREFERENCE, "dark")
        rows, redraw = forget_or_reset(1, 1, None, PROFILE_RESET)
        assert rows == [] and saved_preferences() == {}
        assert redraw == [THEME_PREFERENCE]  # the theme went back: drawn again


def test_forgetting_the_theme_draws_the_page_again():
    with use_owner(ROSA):
        set_preference(THEME_PREFERENCE, "dark")
        _rows, redraw = forget_or_reset(
            1,
            None,
            [{"key": THEME_PREFERENCE}],
            PROFILE_FORGET,
        )
    assert redraw == [THEME_PREFERENCE]


def test_the_panel_lists_them_in_a_selectable_grid():
    with use_owner(ROSA):
        set_preference("flows.zoom", 1.5)
        panel = ProfilePanel(name="mine")
    text = json.dumps(panel.to_plotly_json(), default=str)
    assert PROFILE_GRID in text and "mine" in text
    assert "Forget selected" in text and "Reset to defaults" in text
    assert "until you close" not in text  # a user's profile, not a session's


def test_a_session_profile_s_panel_says_how_long_it_lasts():
    with use_owner(Owner("session", "0" * 64)):
        text = json.dumps(ProfilePanel().to_plotly_json(), default=str)
    assert "until you close the browser" in text


def test_without_a_profile_the_panel_says_so():
    with use_owner(None):
        text = json.dumps(ProfilePanel().to_plotly_json(), default=str)
    assert "sign in to keep your preferences" in text
    assert PROFILE_GRID not in text


class _StandInServer:
    def before_request(self, function):
        return function

    def after_request(self, function):
        return function


def test_the_pins_tab_lists_pins_to_unpin():
    from sifti.profile_panel import pin_rows, unpin_selected

    with use_owner(ROSA):
        profiles.pin("statement", "s-1", "The rebate pays")
        profiles.pin("tool", "search")
        rows = pin_rows()
        assert [(row["kind"], row["title"]) for row in rows] == [
            ("tool", "search"),  # no title kept: its id
            ("statement", "The rebate pays"),
        ]
        assert rows[0]["pinned"].endswith("UTC")
        left = unpin_selected([{"key": rows[0]["key"]}])
    assert [row["item"] for row in left] == ["s-1"]


def test_the_recent_tab_lists_links_to_remove_or_clear():
    from sifti.profile_panel import PROFILE_CLEAR, recent_rows, remove_or_clear

    with use_owner(ROSA):
        profiles.note_recent("session", "a1", title="Payback [draft]", href="/s/a1")
        profiles.note_recent("context", "c9", title="Ports")
        rows = recent_rows()
        assert [row["title"] for row in rows] == [
            "Ports",  # no link: its words alone
            "[Payback \\[draft\\]](</s/a1>)",
        ]
        left = remove_or_clear([{"key": rows[0]["key"]}], None)
        assert [row["kind"] for row in left] == ["session"]
        assert remove_or_clear(None, PROFILE_CLEAR) == []


def test_forgotten_choices_cookies_are_expired_with_set_cookie():
    # A callback's response in Dash 4 sets cookies, and has no
    # delete_cookie: expired with set_cookie, empty and at once.
    from sifti.profile_panel import _clear_cookies

    class Response:
        def __init__(self):
            self.cookies = []

        def set_cookie(self, name, value, **options):
            self.cookies.append((name, value, options["max_age"]))

    response = Response()
    _clear_cookies(
        [THEME_PREFERENCE, profiles.LANGUAGE_PREFERENCE],
        response,
    )
    assert response.cookies == [("sifti_theme", "", 0), ("sifti_locale", "", 0)]


def test_importing_the_panel_needs_no_ag_grid():
    # An app's pages (and its tests) import the panel's module early; Dash
    # AG Grid is needed only once a panel is built. Checked in a fresh
    # process, with dash_ag_grid made unimportable.
    import os
    import subprocess
    import sys
    from pathlib import Path

    source = Path(__file__).resolve().parents[1] / "src"
    script = (
        "import sys; sys.modules['dash_ag_grid'] = None\n"
        "import sifti.profile_panel as panel\n"
        "assert 'dash_ag_grid' not in [n for n, m in sys.modules.items() if m]\n"
        "print(panel.ProfilePanel.__name__)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        env={
            **os.environ,
            # This checkout's sifti first, then wherever Dash is found now.
            "PYTHONPATH": os.pathsep.join(
                [str(source), *filter(None, [os.environ.get("PYTHONPATH")])],
            ),
        },
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "ProfilePanel"
