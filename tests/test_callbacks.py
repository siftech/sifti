"""sifti's own callbacks: registered once, installed into every app."""

import pytest

from sifti import callbacks
from sifti.callbacks import (
    install,
    registered_callbacks,
    rising_click,
    sifti_callback,
    sifti_clientside_callback,
)


class RecordingApp:
    """Stands in for a Dash app: records what's added to it."""

    def __init__(self):
        self.server_callbacks = []
        self.clientside = []

    def callback(self, *arguments, **options):
        def add(function):
            self.server_callbacks.append((arguments, options, function))
            return function

        return add

    def clientside_callback(self, *arguments, **options):
        self.clientside.append((arguments, options))


@pytest.fixture
def fresh_list(monkeypatch):
    """An empty list of sifti's callbacks, and no apps installed, for this
    test only: the real list (chat's, sheets') comes back after."""
    import weakref

    monkeypatch.setattr(callbacks, "_registered", [])
    monkeypatch.setattr(callbacks, "_installed", weakref.WeakKeyDictionary())


def test_every_app_gets_every_callback_not_just_the_first(fresh_list):
    @sifti_callback("output", "input", prevent_initial_call=True)
    def changed(value):
        return value

    first, second = RecordingApp(), RecordingApp()
    install(first)
    install(second)
    for app in (first, second):
        assert app.server_callbacks == [
            (("output", "input"), {"prevent_initial_call": True}, changed),
        ]
    assert changed(3) == 3  # the decorator returns the function itself


def test_installing_twice_adds_nothing_twice(fresh_list):
    sifti_callback("output", "input")(lambda value: value)
    app = RecordingApp()
    assert install(app) is app
    install(app)
    assert len(app.server_callbacks) == 1


def test_a_callback_registered_late_reaches_apps_already_installed(fresh_list):
    app = RecordingApp()
    install(app)
    sifti_callback("output", "input")(lambda value: value)  # a module imported late
    assert len(app.server_callbacks) == 1


def test_clientside_callbacks_go_to_the_apps_clientside_list(fresh_list):
    sifti_clientside_callback("function (x) { return x; }", "output", "input")
    app = RecordingApp()
    install(app)
    assert app.server_callbacks == []
    assert app.clientside == [(("function (x) { return x; }", "output", "input"), {})]
    (entry,) = registered_callbacks()
    assert entry.clientside


def test_chats_attachments_and_the_sheets_are_on_siftis_list():
    pytest.importorskip("dash")
    pytest.importorskip("dash_mantine_components")
    import sifti.mantine  # noqa: F401  (registers chat's)
    import sifti.shell  # noqa: F401  (registers the sheets')

    output_types = {
        entry.first_output.component_id["type"] for entry in registered_callbacks()
    }
    assert {"sifti-chat-files", "sifti-sheets"} <= output_types


def test_the_package_offers_install():
    import sifti

    assert sifti.install is install


def test_only_a_rising_count_is_a_click():
    first = {"type": "button", "name": "a"}
    second = {"type": "button", "name": "b"}
    clicked, seen = rising_click(
        [{"id": first, "value": 1}, {"id": second, "value": 0}],
        None,
    )
    assert clicked == first
    # Re-rendered still showing 1: no click.
    clicked, seen = rising_click([{"id": first, "value": 1}], seen)
    assert clicked is None
    # Re-mounted at 0, then clicked once: a click.
    _, seen = rising_click([{"id": first, "value": 0}], seen)
    clicked, _ = rising_click([{"id": first, "value": 1}], seen)
    assert clicked == first


def test_two_real_dash_apps_both_get_siftis_callbacks():
    dash = pytest.importorskip("dash")
    pytest.importorskip("dash_mantine_components")
    import sifti.mantine  # noqa: F401
    import sifti.shell  # noqa: F401

    apps = [dash.Dash(__name__), dash.Dash(__name__)]  # skips on a stand-in
    for app in apps:
        app.layout = dash.html.Div()
        install(app)
    for app in apps:
        held = " ".join(app.callback_map)
        assert "sifti-chat-files" in held
        assert "sifti-sheets" in held


def test_a_callbacks_first_output_skips_clientside_code(fresh_list):
    sifti_callback("output", "input")(lambda value: value)
    sifti_clientside_callback("function (x) { return x; }", "shown", "input")
    assert [entry.first_output for entry in registered_callbacks()] == [
        "output",
        "shown",
    ]
