"""Keeping a server's processes from outliving it.

A Dash app under uvicorn can leave a process behind, still holding the
server's port, so the next start fails with "Address already in use":

- With reloading (`debug`), uvicorn's reloader opens the port and passes it
  to a process it starts to do the serving. Stopping the reloader (Ctrl-C)
  doesn't always end that process: if it hangs on its way out, it stays,
  orphaned, port and all. One was found a day later, a single request
  thread blocked on a lock forever, which kept Python from exiting.
- Background callbacks run in processes forked from the serving one; each
  inherits its copy of the port, and Dash never ends them when the server
  stops.

So sifti binds each to the life of the process that started it:

- `exit_with_parent()`: a daemon thread checks every second that the
  process's parent is still the one it started with, and exits the process
  (at once, `os._exit`) when it isn't. The reloader's serving process does
  so (`run` records the reloader's process id for it, `watch_reloader`
  reads it), and so does each background job (`bound_job`, from sifti's
  background manager).
- `exit_after_shutdown()`: once a server has shut down, threads still
  running after a grace period (5 seconds) are logged, each with its
  Python stack, so whatever hung can be found and fixed, and the process
  exits without them. `create_server` arranges it after the app's
  shutdown.

Exiting at once skips Python's cleanup (atexit handlers, flushing files
other than logs), which is the point: whatever would have been cleaned up
is what's stuck. Logs are flushed first.

**Jobs and the system's proxies (macOS).** A forked copy of a running
server may not use Apple's system frameworks the server already started: a
job's first HTTP request looks up the system's proxies (urllib's
`_scproxy`, which requests uses too) and crashes the job ("Python quit
unexpectedly") once the server has made a request of its own. So each job
gets the server's proxy settings as environment variables
(`proxy_environment()`, read in the server, set by `bound_job` before the
job runs): urllib then reads the environment and never asks the system,
and the job's requests go through the same proxies the server's would. A
`no_proxy` value is always among them (the system's exceptions, or
localhost), since it's what keeps urllib on the environment when no proxy
is set. Starting jobs from a clean helper (a forkserver) was tried in
0.55.0 and doesn't work: Dash's job function carries a ContextVar, which
can't be pickled. SIFTI_JOB_START (fork, spawn, or forkserver) still picks
how jobs start, for experiments.
"""

from __future__ import annotations

import logging
import os
import sys
import threading
import time
import traceback
from collections.abc import Callable, Mapping, Sequence
from typing import Any

logger = logging.getLogger(__name__)

# The environment variable naming the reloader's process id, for the
# serving process it starts (set by run when reloading).
PARENT_VARIABLE = "SIFTI_SERVER_PARENT"
WATCH_INTERVAL = 1.0  # seconds between checks that the parent is there
SHUTDOWN_GRACE = 5.0  # seconds after shutdown before stuck threads are let go
GRACEFUL_SHUTDOWN = 5  # seconds uvicorn waits for open requests at shutdown


def hard_exit(code: int = 0) -> None:
    """Exit now: logs flushed, nothing else waited for."""
    logging.shutdown()
    os._exit(code)


def exit_with_parent(
    parent: int | None = None,
    *,
    interval: float = WATCH_INTERVAL,
    on_exit: Callable[[], Any] | None = None,
) -> threading.Thread | None:
    """Exit this process once its parent is gone: a daemon thread checks
    every `interval` seconds that the parent is still `parent` (default: the
    parent now), and calls `on_exit` (default: hard_exit) when it isn't.
    None, and nothing watched, when there's no parent to watch (already
    orphaned) or the parent given isn't this process's."""
    current = os.getppid()
    parent = current if parent is None else parent
    if parent <= 1 or current != parent:
        return None

    def watch() -> None:
        while True:
            time.sleep(interval)
            if os.getppid() != parent:
                logger.warning(
                    "Process %d: its parent (%d) is gone; exiting",
                    os.getpid(),
                    parent,
                )
                (on_exit or hard_exit)()
                return

    thread = threading.Thread(target=watch, name="sifti-parent-watch", daemon=True)
    thread.start()
    return thread


def watch_reloader(**options: Any) -> threading.Thread | None:
    """In a reloader's serving process (PARENT_VARIABLE naming its parent),
    exit once the reloader is gone; elsewhere, nothing."""
    named = os.environ.get(PARENT_VARIABLE, "")
    if not named.isdigit():
        return None
    return exit_with_parent(int(named), **options)


def bound_job(
    job: Callable[..., Any],
    server: int,
    *args: Any,
    environment: Mapping[str, str] | None = None,
    **kwargs: Any,
) -> Any:
    """Run a background job bound to the server process that started it
    (`server`, its process id): it exits once the server is gone.
    environment: variables set before the job runs (the server's proxies,
    on macOS: proxy_environment)."""
    if environment:
        os.environ.update(environment)
    exit_with_parent(server)
    return job(*args, **kwargs)


def proxy_environment(platform: str | None = None) -> dict[str, str]:
    """On macOS, this process's proxy settings (the system's, or the
    environment's) as environment variables, for a job forked from it to
    use instead of asking the system (see the module's notes): each
    scheme's `<scheme>_proxy`, and always a `no_proxy` (the environment's,
    else the system's exceptions, else localhost). Elsewhere, nothing."""
    if (platform or sys.platform) != "darwin":
        return {}
    import urllib.request

    try:
        proxies = urllib.request.getproxies()  # safe here: not a forked copy
    except Exception:  # a system without proxy settings to read
        proxies = {}
    found = {
        f"{scheme}_proxy": str(url)
        for scheme, url in proxies.items()
        if scheme != "no" and url
    }
    bypass = (
        os.environ.get("no_proxy")
        or os.environ.get("NO_PROXY")
        or ",".join(system_proxy_exceptions())
    )
    # Never empty: urllib reads the environment, not the system, only when
    # some *_proxy variable has a value.
    found["no_proxy"] = bypass or "localhost,127.0.0.1,::1"
    return found


def system_proxy_exceptions() -> list[str]:
    """The hosts macOS's proxy settings bypass (none elsewhere, or where
    they can't be read)."""
    try:
        from _scproxy import _get_proxy_settings  # macOS only
    except ImportError:
        return []
    try:
        return [str(host) for host in _get_proxy_settings().get("exceptions") or ()]
    except Exception:
        return []


# ------------------------------------------------------------ job processes

JOB_START_VARIABLE = "SIFTI_JOB_START"  # fork, spawn, or forkserver: overrides
# Imported once by the forkserver helper, so each job needn't: heavy, and
# safe to import anywhere (no app code, which may need a running app).
JOB_PRELOAD = ("numpy", "pandas", "dash", "plotly")


def job_start_method(platform: str | None = None) -> str | None:
    """How background jobs' processes start: SIFTI_JOB_START if set, else
    None (the platform's own default: fork on macOS, where a forkserver
    can't pickle Dash's jobs; see the module's notes). platform: unused,
    kept for callers of 0.55.0."""
    chosen = os.environ.get(JOB_START_VARIABLE, "").strip().lower()
    return chosen or None


def prepare_job_processes(
    multiprocess: Any = None,
    *,
    platform: str | None = None,
    preload: Sequence[str] = JOB_PRELOAD,
) -> str | None:
    """Make background jobs (Dash's, which start through the multiprocess
    package) start as job_start_method() says, before any job runs; the
    method set, or None (the platform's default, untouched). With a
    forkserver, its helper preloads `preload` (those installed), and gets
    this process's import path with them, so jobs import the app as it
    does."""
    method = job_start_method(platform)
    if method is None:
        return None
    if multiprocess is None:
        try:
            import multiprocess  # Dash's background jobs start with it
        except ImportError:
            return None
    multiprocess.set_start_method(method, force=True)
    if method == "forkserver":
        import importlib.util

        installed = [name for name in preload if importlib.util.find_spec(name)]
        # Never empty: a preload list is what hands the helper sys.path.
        multiprocess.set_forkserver_preload(installed or ["os"])
    logger.info("background jobs start by %s", method)
    return method


# ------------------------------------------------------------ shutdown


def lingering_threads() -> list[threading.Thread]:
    """Threads that keep Python from exiting: alive, not daemons, and
    neither the main thread nor this one."""
    here = threading.current_thread()
    main = threading.main_thread()
    return [
        thread
        for thread in threading.enumerate()
        if thread.is_alive()
        and not thread.daemon
        and thread is not here
        and thread is not main
    ]


def thread_stacks(threads: list[threading.Thread]) -> str:
    """Each thread's name and where it is (its Python stack), for a log."""
    frames = sys._current_frames()
    parts = []
    for thread in threads:
        frame = frames.get(thread.ident) if thread.ident is not None else None
        stack = "".join(traceback.format_stack(frame)) if frame else "  (no frame)\n"
        parts.append(f"Thread {thread.name!r}:\n{stack}")
    return "\n".join(parts)


def exit_after_shutdown(
    grace: float = SHUTDOWN_GRACE,
    *,
    on_exit: Callable[[], Any] | None = None,
    poll: float = 0.1,
) -> threading.Thread:
    """After a server's shutdown: wait up to `grace` seconds for its threads
    to finish; any still running are logged with their stacks, and
    `on_exit` (default: hard_exit) called. A daemon thread does the
    waiting, so a clean exit doesn't wait for it."""

    def wait() -> None:
        deadline = time.monotonic() + grace
        while time.monotonic() < deadline:
            if not lingering_threads():
                return
            time.sleep(poll)
        stuck = lingering_threads()
        if not stuck:
            return
        logger.error(
            "%d thread(s) still running %.0f s after shutdown; exiting without "
            "them, so the port is freed. Where each is stuck:\n%s",
            len(stuck),
            grace,
            thread_stacks(stuck),
        )
        (on_exit or hard_exit)()

    thread = threading.Thread(target=wait, name="sifti-shutdown-watch", daemon=True)
    thread.start()
    return thread


def exit_after_lifespan(server: Any, grace: float | None = SHUTDOWN_GRACE) -> None:
    """Arrange exit_after_shutdown for after `server`'s (a FastAPI or
    Starlette app's) shutdown, around whatever lifespan it already has.
    grace=None: nothing arranged."""
    if grace is None:
        return
    from contextlib import asynccontextmanager

    inner = server.router.lifespan_context

    @asynccontextmanager
    async def lifespan(app: Any) -> Any:
        async with inner(app) as state:
            yield state
        exit_after_shutdown(grace)

    server.router.lifespan_context = lifespan


# -------------------------------------------------------------- loading

# Traces and a layout touching what sifti's charts draw, and their nested
# parts. Plotly loads each of these classes the first time it's used
# (through modules' __getattr__), which takes Python's import lock; done
# here, at startup, a request thread never has to. Each trace takes only
# properties its type has (a bar has no line), and each is made on its own,
# so one Plotly doesn't know only skips itself.
_MARKED = {
    "marker": {"line": {"width": 1}, "colorbar": {"title": {"text": "x"}}},
    "textfont": {"size": 10},
    "hoverlabel": {"font": {"size": 10}},
}
_WARM_TRACES = [
    {"type": "scatter", **_MARKED, "line": {"width": 1}},
    {"type": "scattergl", **_MARKED, "line": {"width": 1}},
    {"type": "bar", **_MARKED},
    {"type": "histogram", **_MARKED},
    {"type": "scatter3d", "marker": {"line": {"width": 1}}, "line": {"width": 1}},
    {"type": "heatmap", "colorbar": {"title": {"text": "x"}}},
    {"type": "choropleth", "colorbar": {"title": {"text": "x"}}},
    {"type": "barpolar", "marker": {"line": {"width": 1}}},
]
_WARM_FIGURE = {
    "layout": {
        "title": {"text": "x", "font": {"size": 12}},
        "font": {"size": 12},
        "margin": {"l": 0},
        "legend": {"font": {"size": 10}, "title": {"text": "x"}},
        "hoverlabel": {"font": {"size": 10}},
        "xaxis": {
            "title": {"text": "x", "font": {"size": 10}},
            "tickfont": {"size": 9},
        },
        "yaxis": {
            "title": {"text": "x", "font": {"size": 10}},
            "tickfont": {"size": 9},
        },
        "xaxis2": {"title": {"text": "x"}},
        "yaxis2": {"title": {"text": "x"}},
        "scene": {
            "xaxis": {"title": {"text": "x"}},
            "yaxis": {"title": {"text": "x"}},
            "zaxis": {"title": {"text": "x"}},
            "camera": {"eye": {"x": 1, "y": 1, "z": 1}},
        },
        "polar": {"radialaxis": {"visible": True}, "angularaxis": {"visible": True}},
        "geo": {"showframe": False},
        "coloraxis": {"colorbar": {"title": {"text": "x"}}},
        "annotations": [{"text": "x", "font": {"size": 10}}],
        "shapes": [{"type": "line", "line": {"width": 1}}],
    },
}


def load_plotly() -> bool:
    """Load, at startup, the Plotly classes sifti's charts use (see
    _WARM_TRACES, _WARM_FIGURE), so request threads find them loaded. False
    without Plotly. Never fails a start: whatever Plotly refuses is logged
    (at debug) and skipped, since loading ahead is only a precaution."""
    try:
        import plotly.graph_objects as go
    except ImportError:
        return False
    for part in [*({"data": [trace]} for trace in _WARM_TRACES), _WARM_FIGURE]:
        try:
            go.Figure(part)
        except Exception as problem:  # noqa: BLE001  a precaution, never a failure
            logger.debug("Plotly refused a figure loaded ahead: %s", problem)
    return True
