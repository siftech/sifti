"""Remembered docks (Sheets(remember=True)): which docks a person left open,
and how wide, kept in their profile and drawn that way next time, never
changing the group itself (shared by every request)."""

import pytest

pytest.importorskip("dash")
pytest.importorskip("dash_mantine_components")
pytest.importorskip("dash_iconify")

from sifti import profile as profiles  # noqa: E402
from sifti.profile import (  # noqa: E402
    MemoryProfileStore,
    Owner,
    install_profile,
    preference,
    set_preference,
    use_owner,
)
from sifti.shell import (  # noqa: E402
    Sheet,
    Sheets,
    dock_widths_key,
    docks_to_remember,
    open_docks_key,
    remembered_state,
    save_remembered_docks,
    toggled_state,
)

ROSA = Owner("user", "rosa-siftie")
PAT = Owner("user", "pat")


def sheets(**options):
    return Sheets(
        [
            Sheet("chat", "Chat", "chat view", kind="dock", side="left"),
            Sheet("tools", "Tools", "tools view", kind="dock", side="left"),
            Sheet("inspect", "Inspect", "inspector", kind="dock", side="right"),
            Sheet("theme", "Theme", "theme chooser", kind="modal"),
        ],
        group="workbench",
        opened=["chat"],
        left_width=600,
        right_width=480,
        **options,
    )


@pytest.fixture(autouse=True)
def installed():
    registered = dict(profiles._registered)
    profiles._reset()
    install_profile(
        _StandInServer(), store=MemoryProfileStore(), session_profiles=False
    )
    yield
    profiles._reset()
    profiles._registered.clear()
    profiles._registered.update(registered)


def drawn(group):
    store, _request, left, _main, right, *_floating = group.around("view").children
    return store.data, left, right


def test_a_group_remembers_only_when_asked():
    plain = sheets()
    assert "remember" not in plain.state
    assert open_docks_key("workbench") not in profiles.registered_preferences()
    remembering = sheets(remember=True)
    assert remembering.state["remember"] == "workbench"
    registered = profiles.registered_preferences()
    assert registered[open_docks_key("workbench")].label == "Open docks"
    assert registered[dock_widths_key("workbench")].browser is True
    assert not registered[open_docks_key("workbench")].browser


def test_each_person_sees_the_docks_they_left_open_and_how_wide():
    group = sheets(remember=True)
    with use_owner(ROSA):
        set_preference(
            open_docks_key("workbench"), {"left": "tools", "right": "inspect"}
        )
        set_preference(dock_widths_key("workbench"), {"left": 720})
        state, left, right = drawn(group)
        assert state["docks"] == {"left": "tools", "right": "inspect"}
        assert [pane.hidden for pane in left.children] == [True, False]
        assert left.hidden is False and right.hidden is False
        assert left.style == {"width": 720} and right.style == {"width": 480}
        assert left.to_plotly_json()["props"]["data-sifti-widths"] == (
            "sifti.sheets.workbench.widths"
        )
        buttons = {
            button.id["sheet"]: button.variant
            for button in group.buttons(["chat", "tools"], look="page").children
        }
        assert buttons == {"chat": "default", "tools": "filled"}  # tools is open
    with use_owner(PAT):  # another person: the group's own choice
        state, left, right = drawn(group)
        assert state["docks"] == {"left": "chat", "right": None}
        assert left.style == {"width": 600}
    assert group.state["docks"] == {"left": "chat", "right": None}  # unchanged


def test_a_closed_dock_is_remembered_and_unknown_names_are_passed_over():
    state = sheets().state
    assert remembered_state(state, {"left": None})["docks"]["left"] is None
    kept = remembered_state(state, {"left": "retired", "right": "chat", "top": "x"})
    assert kept["docks"] == {"left": "chat", "right": None}  # chat docks left


def test_opening_and_closing_docks_is_saved_for_a_remembering_group():
    group = sheets(remember=True)
    before = group.state
    after = toggled_state(before, "tools")
    assert docks_to_remember(before, after) == {"left": "tools", "right": None}
    assert docks_to_remember(before, toggled_state(before, "theme")) is None
    assert (
        docks_to_remember(sheets().state, toggled_state(sheets().state, "tools"))
        is None
    )
    with use_owner(ROSA):
        assert save_remembered_docks(before, after) is True
        assert preference(open_docks_key("workbench")) == {
            "left": "tools",
            "right": None,
        }
    with use_owner(None):
        assert save_remembered_docks(before, after) is False


def test_the_page_saves_widths_through_the_preference_route():
    flask = pytest.importorskip("flask")
    from sifti.users import header_user, install_user

    server = flask.Flask("docks-test")
    install_user(server, header_user())
    install_profile(server, store=MemoryProfileStore())
    sheets(remember=True)
    client = server.test_client()
    headers = {"X-Forwarded-User": "u-1842", profiles.PREFERENCE_HEADER: "1"}
    key = dock_widths_key("workbench")
    answer = client.post(
        profiles.PREFERENCE_ROUTE,
        json={"key": key, "value": {"left": 640, "right": 480}},
        headers=headers,
    )
    assert answer.status_code == 200
    with use_owner(Owner("user", "u-1842")):
        assert preference(key) == {"left": 640, "right": 480}
    # Only preferences the page may save, with allowed values, and the header.
    for body in (
        {"key": open_docks_key("workbench"), "value": {"left": "tools"}},
        {"key": key, "value": {"left": 20}},
        {"key": key, "value": {"middle": 500}},
        {"key": "sifti.theme", "value": "dark"},
    ):
        assert (
            client.post(
                profiles.PREFERENCE_ROUTE, json=body, headers=headers
            ).status_code
            == 400
        )
    without = {"X-Forwarded-User": "u-1842"}
    assert (
        client.post(
            profiles.PREFERENCE_ROUTE,
            json={"key": key, "value": {"left": 500}},
            headers=without,
        ).status_code
        == 400
    )


class _StandInServer:
    def before_request(self, function):
        return function

    def after_request(self, function):
        return function
