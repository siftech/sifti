"""Callback sets: sifti's own, registered once and installed into every app;
an app's own, installed into that app alone, running with its resources."""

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
    monkeypatch.setattr(callbacks, "SIFTI_CALLBACKS", callbacks.Callbacks("sifti"))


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


# ---------------------------------------------------------- an app's own


class Shared:
    """An app's resources, as an app would define them."""

    def __init__(self, name):
        self.name = name


class Unpicklable:
    """Resources holding what no pickler copies (a generator: neither
    pickle nor dill, which Dash's manager uses and which copies locks)."""

    def __init__(self):
        self.client = types_namespace(session="fine", stream=(n for n in range(3)))


def types_namespace(**values):
    import types

    return types.SimpleNamespace(**values)


def test_an_apps_set_reaches_only_the_apps_that_install_it():
    app_callbacks = callbacks.Callbacks("notes")

    @app_callbacks.callback("output", "input")
    def add(value):
        return value

    mine, other = RecordingApp(), RecordingApp()
    callbacks.install_callbacks(mine, app_callbacks, resources=None)
    assert len(mine.server_callbacks) == 1 and other.server_callbacks == []
    assert app_callbacks.installed_in(mine) and not app_callbacks.installed_in(other)
    assert add(2) == 2  # unchanged, for tests


def test_each_app_s_callbacks_run_with_that_app_s_resources():
    from sifti.server import app_resources

    app_callbacks = callbacks.Callbacks("notes")

    @app_callbacks.callback("output", "input")
    def whose(value):
        return app_resources(Shared).name

    first, second = RecordingApp(), RecordingApp()
    app_callbacks.install(first, resources=Shared("first"))
    app_callbacks.install(second, resources=Shared("second"))
    ((_, _, run_first),) = first.server_callbacks
    ((_, _, run_second),) = second.server_callbacks
    assert (run_first(1), run_second(1)) == ("first", "second")
    assert callbacks.callback_resources.get() is None  # cleared after each
    assert run_first.__wrapped__ is whose  # Dash sees the function's signature


def test_a_late_callback_runs_with_the_resources_its_app_installed_with():
    from sifti.server import app_resources

    app_callbacks = callbacks.Callbacks("notes")
    app = RecordingApp()
    app_callbacks.install(app, resources=Shared("installed"))

    @app_callbacks.callback("output", "input")  # a page imported later
    def late(value):
        return app_resources(Shared).name

    ((_, _, run),) = app.server_callbacks
    assert run(1) == "installed"


def test_resources_default_to_the_apps_own():
    from sifti.server import RESOURCES_ATTRIBUTE, app_resources

    app_callbacks = callbacks.Callbacks("notes")
    app_callbacks.callback("output", "input")(lambda value: app_resources().name)
    app = RecordingApp()
    setattr(app, RESOURCES_ATTRIBUTE, Shared("the app's"))
    app_callbacks.install(app)
    ((_, _, run),) = app.server_callbacks
    assert run(1) == "the app's"


def test_background_callbacks_refuse_resources_that_cannot_be_copied():
    app_callbacks = callbacks.Callbacks("notes")
    app_callbacks.callback("output", "input", background=True)(lambda value: value)
    with pytest.raises(ValueError, match=r"Unpicklable\.client\.stream: .*generator"):
        app_callbacks.install(RecordingApp(), resources=Unpicklable())
    # Without background callbacks, nothing is copied: nothing to refuse.
    foreground = callbacks.Callbacks("plain")
    foreground.callback("output", "input")(lambda value: value)
    foreground.install(RecordingApp(), resources=Unpicklable())


def test_a_background_callback_registered_late_is_checked_too():
    app_callbacks = callbacks.Callbacks("notes")
    app = RecordingApp()  # held: a set forgets apps that are gone
    app_callbacks.install(app, resources=Unpicklable())
    with pytest.raises(ValueError, match=r"client\.stream"):
        app_callbacks.callback("output", "input", background=True)(
            lambda value: value,
        )


def test_large_resources_are_warned_of_naming_their_largest_part(monkeypatch):
    import logging

    monkeypatch.setattr(callbacks, "LARGE_RESOURCES", 1_000)
    resources = Shared("big")
    resources.corpus = bytes(50_000)
    warnings = []
    handler = logging.Handler()
    handler.emit = lambda record: warnings.append(record.getMessage())
    logging.getLogger("sifti").addHandler(handler)
    try:
        size = callbacks.check_copyable(resources, "notes")
    finally:
        logging.getLogger("sifti").removeHandler(handler)
    assert size > 50_000
    (warning,) = warnings
    assert "notes's resources pickle to" in warning and "Shared.corpus" in warning
