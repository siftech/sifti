"""sifti.notifications: kinds, builders, updates, and sending from callbacks."""

import pytest

from sifti import notifications
from sifti.notifications import (
    NOTIFICATIONS,
    NotificationCenter,
    clear_notifications,
    error,
    hide_notifications,
    info,
    notification,
    notify,
    progress,
    register_kind,
    success,
    update,
    warning,
)


def recorder():
    sent = []
    return sent, lambda target, props: sent.append((target, props))


def test_kinds_set_color_icon_and_timing():
    shown = success("Saved.")
    assert shown["action"] == "show" and shown["message"] == "Saved."
    assert (shown["color"], shown["autoClose"]) == ("green", 3000)
    assert shown["loading"] is False
    assert shown["icon"].icon == "tabler:circle-check-filled"  # a DashIconify
    assert "title" not in shown  # only when given
    assert error("Lost.")["autoClose"] is False  # errors stay until closed
    assert (info("x")["color"], warning("x")["color"]) == ("blue", "orange")
    assert success("a")["id"] != success("a")["id"]  # each its own, unless given


def test_options_given_win_over_the_kind():
    shown = notification(
        "Done.",
        "success",
        title="Export",
        id="export",
        color="teal",
        icon=False,
        auto_close=10_000,
        position="top-center",
        withCloseButton=False,
    )
    assert shown["id"] == "export" and shown["title"] == "Export"
    assert (shown["color"], shown["autoClose"]) == ("teal", 10_000)
    assert "icon" not in shown  # icon=False: none
    assert shown["position"] == "top-center" and shown["withCloseButton"] is False
    with pytest.raises(ValueError, match="no kind of notification 'loud'"):
        notification("x", "loud")


def test_progress_turns_into_its_outcome():
    started = progress("Exporting...", id="export")
    assert started["loading"] is True and started["autoClose"] is False
    assert "icon" not in started  # the spinner takes its place
    finished = update("export", "Exported.", kind="success")
    assert finished["action"] == "update" and finished["id"] == "export"
    assert (finished["color"], finished["loading"]) == ("green", False)
    assert finished["autoClose"] == 3000
    reworded = update("export", "Still exporting...", auto_close=False)
    assert reworded == {
        "id": "export",
        "message": "Still exporting...",
        "autoClose": False,
        "action": "update",
    }  # only what's given changes
    with pytest.raises(TypeError):
        progress("No id")  # an id is needed, to update it later


def test_notify_sends_to_the_center_from_any_callback():
    sent, setter = recorder()
    notify(success("Saved."), "Plain text.", set_props=setter)
    ((target, props),) = sent
    assert target == NOTIFICATIONS
    first, second = props["sendNotifications"]
    assert first["color"] == "green" and second["color"] == "blue"  # text: info
    notify(set_props=setter)  # nothing to send: nothing sent
    notify(info("x"), container="other-center", set_props=setter)
    assert len(sent) == 2 and sent[-1][0] == "other-center"


def test_notifications_can_be_hidden_and_cleared():
    sent, setter = recorder()
    hide_notifications("export", "upload", set_props=setter)
    clear_notifications(set_props=setter)
    clear_notifications(queued_only=True, set_props=setter)
    hide_notifications(set_props=setter)  # no ids: nothing
    assert [props for _, props in sent] == [
        {"hideNotifications": ["export", "upload"]},
        {"clean": True},
        {"cleanQueue": True},
    ]


def test_kinds_can_be_changed_or_added_for_the_whole_app():
    saved = notifications.kinds()
    try:
        register_kind("success", auto_close=2000, icon="tabler:check")
        shown = success("Saved.")
        assert shown["autoClose"] == 2000 and shown["icon"].icon == "tabler:check"
        assert shown["color"] == "green"  # unchanged where not given
        register_kind("audit", color="grape", icon=False)
        audited = notification("Logged.", "audit")
        assert audited["color"] == "grape" and "icon" not in audited
        with pytest.raises(ValueError, match="needs a color"):
            register_kind("vague")
    finally:
        notifications._KINDS.clear()
        notifications._KINDS.update(saved)


def test_the_center_takes_its_place_in_the_layout():
    center = NotificationCenter(position="top-right", limit=3, zIndex=500)
    assert (center.id, center.position, center.limit) == (NOTIFICATIONS, "top-right", 3)
    assert center.zIndex == 500


def test_the_real_container_has_every_property_sifti_uses():
    pytest.importorskip("dash_mantine_components._imports_")  # the real one
    import inspect

    import dash_mantine_components as dmc

    # Dash makes one constructor parameter per property: no instance needed.
    names = set(inspect.signature(dmc.NotificationContainer.__init__).parameters)
    used = {"sendNotifications", "hideNotifications", "clean", "cleanQueue"}
    assert used | {"position", "limit"} <= names, sorted(used - names)


def test_importing_notifications_serves_their_icons_code():
    """Dash sends a component library's code to the browser only if it was
    imported before the page was served; a notification's icon, made in a
    callback, needs Dash Iconify's. So importing sifti.notifications alone,
    in a fresh Python, must register it."""
    import subprocess
    import sys

    base = pytest.importorskip("dash.development.base_component")
    registry = getattr(getattr(base, "ComponentRegistry", None), "registry", None)
    if registry is None:
        pytest.skip("this Dash keeps no component registry")
    probe = (
        "import sifti.notifications\n"
        "from dash.development.base_component import ComponentRegistry\n"
        "assert 'dash_iconify' in ComponentRegistry.registry, "
        "sorted(ComponentRegistry.registry)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", probe],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr[-1500:]
