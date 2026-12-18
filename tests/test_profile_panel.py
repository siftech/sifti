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
