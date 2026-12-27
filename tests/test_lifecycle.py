"""sifti.lifecycle: processes bound to the one that started them, and
threads that hang at shutdown let go. The watching runs in real child
processes here, as it does under uvicorn and Dash."""

import os
import subprocess
import sys
import textwrap
import threading
import time

import pytest

from sifti import lifecycle

PYTHON = [sys.executable, "-I"]  # isolated: nothing from the working directory


def src_path():
    return os.path.join(os.path.dirname(os.path.dirname(__file__)), "src")


def test_a_process_watching_its_parent_exits_once_the_parent_is_gone(tmp_path):
    """A parent starts a grandchild that watches it, then exits: the
    grandchild, orphaned, exits within the watch's interval."""
    pid_file = tmp_path / "grandchild.pid"
    grandchild = textwrap.dedent(
        f"""
        import os, sys, time
        sys.path.insert(0, {src_path()!r})
        from sifti.lifecycle import exit_with_parent
        assert exit_with_parent(interval=0.05) is not None
        open({str(pid_file)!r}, "w").write(str(os.getpid()))
        time.sleep(30)  # stuck, as a hung server would be
        """,
    )
    parent = textwrap.dedent(
        f"""
        import subprocess, sys, time
        subprocess.Popen({[*PYTHON, "-c", grandchild]!r})
        time.sleep(1.0)  # long enough for the grandchild to start watching
        """,
    )
    subprocess.run([*PYTHON, "-c", parent], check=True, timeout=20)
    pid = int(pid_file.read_text())
    for _ in range(100):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            break  # gone, as it should be
        time.sleep(0.05)
    else:
        os.kill(pid, 9)
        pytest.fail("the orphaned grandchild was still running")


def test_nothing_is_watched_without_a_parent_to_watch(monkeypatch):
    assert lifecycle.exit_with_parent(1) is None  # already orphaned
    assert lifecycle.exit_with_parent(os.getppid() + 1) is None  # not my parent
    monkeypatch.delenv(lifecycle.PARENT_VARIABLE, raising=False)
    assert lifecycle.watch_reloader() is None  # not a reloader's server


def test_a_reloaders_serving_process_watches_the_reloader(monkeypatch):
    exits = []
    monkeypatch.setenv(lifecycle.PARENT_VARIABLE, str(os.getppid()))
    watcher = lifecycle.watch_reloader(interval=0.01, on_exit=lambda: exits.append(1))
    assert watcher is not None and watcher.daemon and watcher.is_alive()
    time.sleep(0.05)
    assert exits == []  # the parent's still here


def test_a_bound_job_runs_with_its_server_watched(monkeypatch):
    watched = []
    monkeypatch.setattr(lifecycle, "exit_with_parent", watched.append)
    assert lifecycle.bound_job(lambda a, b=0: a + b, 4321, 1, b=2) == 3
    assert watched == [4321]


def test_threads_still_running_after_shutdown_are_logged_and_let_go(caplog):
    release = threading.Event()
    stuck = threading.Thread(target=release.wait, name="stuck-request")
    stuck.start()
    exits = []
    try:
        with caplog.at_level("ERROR", logger="sifti.lifecycle"):
            waiter = lifecycle.exit_after_shutdown(
                0.2,
                on_exit=lambda: exits.append(1),
                poll=0.02,
            )
            waiter.join(timeout=5)
        assert exits == [1]
        assert "stuck-request" in caplog.text and "release.wait" not in caplog.text
        assert "in wait" in caplog.text  # its stack, down to where it waits
    finally:
        release.set()
        stuck.join()


def test_threads_finishing_in_time_are_waited_for_quietly(caplog):
    done = threading.Thread(target=time.sleep, args=(0.05,), name="finishing")
    done.start()
    exits = []
    waiter = lifecycle.exit_after_shutdown(2, on_exit=lambda: exits.append(1))
    waiter.join(timeout=5)
    assert exits == [] and "still running" not in caplog.text


def test_daemon_and_main_threads_dont_count_as_lingering():
    daemon = threading.Thread(target=time.sleep, args=(0.3,), daemon=True)
    daemon.start()
    assert daemon not in lifecycle.lingering_threads()
    assert threading.main_thread() not in lifecycle.lingering_threads()


def test_the_wait_is_arranged_after_the_apps_own_shutdown(monkeypatch):
    import asyncio
    from contextlib import asynccontextmanager
    from types import SimpleNamespace

    order = []

    @asynccontextmanager
    async def own(app):
        order.append("started")
        yield {"state": 1}
        order.append("app shut down")

    app = SimpleNamespace(router=SimpleNamespace(lifespan_context=own))
    monkeypatch.setattr(
        lifecycle,
        "exit_after_shutdown",
        lambda grace: order.append(f"waiting {grace}"),
    )
    lifecycle.exit_after_lifespan(app, 3)

    async def serve():
        async with app.router.lifespan_context(app) as state:
            assert state == {"state": 1}
            order.append("serving")

    asyncio.run(serve())
    assert order == ["started", "serving", "app shut down", "waiting 3"]
    untouched = SimpleNamespace(router=SimpleNamespace(lifespan_context=own))
    lifecycle.exit_after_lifespan(untouched, None)
    assert untouched.router.lifespan_context is own


def test_plotlys_classes_load_at_startup():
    pytest.importorskip("plotly")
    assert lifecycle.load_plotly() is True


def test_run_tells_the_reloaders_server_who_its_reloader_is(monkeypatch):
    from types import SimpleNamespace

    from sifti import server

    calls = []
    monkeypatch.setitem(
        sys.modules,
        "uvicorn",
        SimpleNamespace(run=lambda app, **options: calls.append(options)),
    )
    monkeypatch.setattr(server, "ensure_fork_safety", lambda: None)
    monkeypatch.delenv(lifecycle.PARENT_VARIABLE, raising=False)
    server.run("app:create_app", debug=True, port=8123, host="localhost")
    assert os.environ[lifecycle.PARENT_VARIABLE] == str(os.getpid())
    assert calls[-1]["reload"] is True
    assert calls[-1]["timeout_graceful_shutdown"] == lifecycle.GRACEFUL_SHUTDOWN
    server.run("app:create_app", debug=False, port=8123, host="localhost")
    assert lifecycle.PARENT_VARIABLE not in os.environ  # no reloader to watch


def test_loading_plotly_ahead_never_fails_a_start(monkeypatch):
    # A Plotly refusing every figure (say, an older one without a property):
    # the start goes on; refusals are skipped, not raised.
    import types

    refusing = types.SimpleNamespace(
        Figure=lambda part: (_ for _ in ()).throw(ValueError("Invalid property")),
    )
    monkeypatch.setitem(
        sys.modules, "plotly", types.SimpleNamespace(graph_objects=refusing)
    )
    monkeypatch.setitem(sys.modules, "plotly.graph_objects", refusing)
    assert lifecycle.load_plotly() is True


def test_bars_and_histograms_are_given_no_line():
    # Plotly's bar and histogram have no line (only their markers' lines).
    kinds = {trace["type"]: trace for trace in lifecycle._WARM_TRACES}
    assert "line" not in kinds["bar"] and "line" not in kinds["histogram"]
    assert "line" in kinds["scatter"]


class StandInMultiprocess:
    """Records how jobs were told to start (the multiprocess package's
    calls, as Dash's background manager would then use them)."""

    def __init__(self):
        self.method, self.preload = None, None

    def set_start_method(self, method, force=False):
        assert force  # Dash, or an import, may have chosen one already
        self.method = method

    def set_forkserver_preload(self, names):
        self.preload = list(names)


def test_jobs_start_as_the_platform_does_unless_told(monkeypatch):
    """Forking stays the default on macOS too: a forkserver can't pickle
    Dash's job function (a ContextVar in it). SIFTI_JOB_START still picks."""
    monkeypatch.delenv(lifecycle.JOB_START_VARIABLE, raising=False)
    stand_in = StandInMultiprocess()
    for platform in ("darwin", "linux"):
        assert lifecycle.prepare_job_processes(stand_in, platform=platform) is None
    assert stand_in.method is None  # untouched
    monkeypatch.setenv(lifecycle.JOB_START_VARIABLE, "Spawn")
    assert lifecycle.prepare_job_processes(stand_in) == "spawn"
    assert stand_in.method == "spawn" and stand_in.preload is None
    monkeypatch.setenv(lifecycle.JOB_START_VARIABLE, "forkserver")
    lifecycle.prepare_job_processes(stand_in, preload=("numpy", "nope_x"))
    assert stand_in.preload == ["numpy"]  # those installed, never empty


def test_on_macos_a_job_gets_the_servers_proxies_as_its_environment(monkeypatch):
    """A forked job asking macOS for its proxies crashes, so the server
    reads them and the job gets them as variables, always with a no_proxy
    (which keeps urllib reading the environment, not the system)."""
    import urllib.request

    monkeypatch.delenv("no_proxy", raising=False)
    monkeypatch.delenv("NO_PROXY", raising=False)
    assert lifecycle.proxy_environment("linux") == {}
    monkeypatch.setattr(urllib.request, "getproxies", lambda: {})
    monkeypatch.setattr(lifecycle, "system_proxy_exceptions", lambda: [])
    assert lifecycle.proxy_environment("darwin") == {
        "no_proxy": "localhost,127.0.0.1,::1",
    }
    monkeypatch.setattr(
        urllib.request,
        "getproxies",
        lambda: {"https": "http://proxy.example:3128", "no": "ignored"},
    )
    monkeypatch.setattr(lifecycle, "system_proxy_exceptions", lambda: ["*.local"])
    assert lifecycle.proxy_environment("darwin") == {
        "https_proxy": "http://proxy.example:3128",
        "no_proxy": "*.local",
    }
    monkeypatch.setenv("no_proxy", "intranet.example")  # the environment's wins
    assert lifecycle.proxy_environment("darwin")["no_proxy"] == "intranet.example"


def test_a_bound_job_sets_its_environment_before_it_runs(monkeypatch):
    seen = {}
    monkeypatch.setattr(lifecycle, "exit_with_parent", lambda server: None)
    monkeypatch.delenv("no_proxy", raising=False)

    def job(value):
        seen["no_proxy"] = os.environ.get("no_proxy")
        return value

    environment = {"no_proxy": "localhost"}
    assert lifecycle.bound_job(job, 1, 7, environment=environment) == 7
    assert seen == {"no_proxy": "localhost"}
    monkeypatch.delenv("no_proxy", raising=False)  # leave none behind


def test_sifti_s_manager_hands_each_job_the_servers_proxies(monkeypatch):
    import functools

    from sifti import server

    class Manager:
        def call_job_fn(self, key, job_fn, *args, **kwargs):
            return job_fn

    monkeypatch.setattr(
        lifecycle,
        "proxy_environment",
        lambda platform=None: {"no_proxy": "x"},
    )
    bound = server.bound_manager(Manager)().call_job_fn("key", print)
    assert isinstance(bound, functools.partial) and bound.func is lifecycle.bound_job
    assert bound.args == (print, os.getpid())
    assert bound.keywords == {"environment": {"no_proxy": "x"}}
