"""Checking that an app is set up for sifti's components: what's missing or
misconfigured, in plain sentences, each with what to do about it.

    from sifti.check import check_app

    for problem in check_app(app):  # a Dash app, or a server mount_dash used
        print(problem)

or, from a shell, on an app's module (an app, a server, or a factory making
one):

    python -m sifti.check app:create_app

An app made by mount_dash passes by construction; this is for an app made
with dash.Dash itself, or one adapted from elsewhere, and for a test that
keeps it so: assert not check_app(app). Each problem is an "error" (some
sifti component won't work) or "advice" (a sifti feature is off, which may
be the app's choice).

It reads the app as it is: its callbacks, its server's hooks, and its
layout, which it builds once (a layout function is called, in a request
made up for the purpose, as a page load would). A pages app's pages aren't
built: check a page's layout by passing it, check_app(app, layout=...).
"""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

ERROR, ADVICE = "error", "advice"


@dataclass(frozen=True)
class AppProblem:
    """One thing wrong with an app, for sifti: how bad (ERROR: a component
    won't work; ADVICE: a feature is off), what it's about, what's wrong,
    and what to do."""

    level: str
    topic: str
    message: str
    fix: str

    def __str__(self) -> str:
        return f"{self.level}: {self.topic}: {self.message} Fix: {self.fix}"


def check_app(app: Any, *, layout: Any = None) -> list[AppProblem]:
    """What `app` (a Dash app, or a FastAPI server mount_dash mounted one or
    more on) lacks for sifti's components: errors first. Empty: all set.
    `layout`: a layout to check instead of the app's own (a page's)."""
    dash_apps = _dash_apps(app)
    if not dash_apps:
        return [
            AppProblem(
                ERROR,
                "app",
                f"{type(app).__name__} isn't a Dash app, or a server with one "
                "mounted by mount_dash.",
                "pass the Dash app (dash.Dash(...)), or the server mount_dash "
                "was given.",
            ),
        ]
    problems = [
        problem for dash_app in dash_apps for problem in _problems(dash_app, layout)
    ]
    return sorted(problems, key=lambda problem: problem.level != ERROR)


def _dash_apps(app: Any) -> list[Any]:
    """The Dash apps to check: `app` itself, or those mount_dash mounted on
    it."""
    if hasattr(app, "server") and hasattr(app, "callback_map"):
        return [app]
    state = getattr(app, "state", None)
    return list(getattr(state, "sifti_dash_apps", None) or [])


def _problems(app: Any, layout: Any) -> Iterator[AppProblem]:
    from .callbacks import SIFTI_CALLBACKS

    if not SIFTI_CALLBACKS.installed_in(app):
        yield AppProblem(
            ERROR,
            "sifti's callbacks",
            "sifti's own callbacks aren't installed, so its components that "
            "act on their own (sheets, pins, chat attachments, the lexicon's "
            "editors) do nothing.",
            "sifti.install(app), once, after making the app.",
        )
    yield from _react_problems()
    yield from _server_problems(app.server)
    built = _built_layout(app, layout)
    if isinstance(built, AppProblem):
        yield built
        return
    yield from _layout_problems(app, built)


# ------------------------------------------------------------------ react


def _react_problems() -> Iterator[AppProblem]:
    """Mantine Components 3 runs only on React 19."""
    try:
        import dash_mantine_components as dmc
    except ImportError:
        return
    major = _major(getattr(dmc, "__version__", ""))
    react = _react_major()
    if major is not None and major >= 3 and react is not None and react < 19:
        yield AppProblem(
            ERROR,
            "React",
            f"Mantine Components {dmc.__version__} needs React 19, and Dash "
            f"is set to serve React {react}: Mantine's components won't draw.",
            "before making the app, sifti.server.set_react_version(dash, "
            "sifti.server.MANTINE_3_REACT) (mount_dash does), or set "
            "REACT_VERSION=19.2.4 in the environment.",
        )


def _major(version: str) -> int | None:
    found = re.match(r"(\d+)", str(version))
    return int(found.group(1)) if found else None


def _react_major() -> int | None:
    """The React major version Dash will serve, if it can be told: the
    environment's REACT_VERSION, else the version in Dash's renderer's
    script addresses. None when it can't."""
    if os.environ.get("REACT_VERSION"):
        return _major(os.environ["REACT_VERSION"])
    try:
        from dash import _dash_renderer
    except ImportError:
        return None
    scripts = repr(getattr(_dash_renderer, "_js_dist_dependencies", ""))
    found = re.search(r"react@(\d+)", scripts)
    return int(found.group(1)) if found else None


# ----------------------------------------------------------------- server


def _hooks(server: Any) -> set[str]:
    """The names of the functions that install each request hook (from
    their qualified names: install_theme.<locals>._set_theme gives
    install_theme)."""
    names = set()
    for registry in ("before_request_funcs", "after_request_funcs"):
        for functions in (getattr(server, registry, None) or {}).values():
            for function in functions:
                qualified = getattr(function, "__qualname__", "")
                names.add(qualified.split(".<locals>")[0])
    return names


def _server_problems(server: Any) -> Iterator[AppProblem]:
    hooks = _hooks(server)
    views = getattr(server, "view_functions", {}) or {}
    from .named_colors import _COLORS

    if _COLORS and "sifti_named_colors" not in views:
        yield AppProblem(
            ERROR,
            "named colors",
            f"the app registers named colors ({', '.join(sorted(_COLORS)[:3])}"
            f"{', ...' if len(_COLORS) > 3 else ''}) but doesn't serve them, so "
            "var(--sifti-color-...) is empty wherever it's used.",
            "sifti.named_colors.add_named_colors(app), once.",
        )
    if "install_theme" not in hooks:
        yield AppProblem(
            ADVICE,
            "themes",
            "each person's theme (chosen with ThemeChooser) isn't applied: "
            "every page is in the app's default.",
            "sifti.theme.install_theme(app.server), and give your "
            "MantineProvider forceColorScheme=sifti.server.color_scheme().",
        )
    if "install_locale" not in hooks:
        yield AppProblem(
            ADVICE,
            "languages",
            "each person's language isn't applied: sifti's text is in the "
            "default language for everyone.",
            "sifti.i18n.install_locale(app.server).",
        )


# ----------------------------------------------------------------- layout


def _built_layout(app: Any, layout: Any) -> Any:
    """The layout to check, built (a function called in a made-up request);
    an AppProblem when there's none or it fails."""
    chosen = layout if layout is not None else getattr(app, "layout", None)
    if chosen is None:
        return AppProblem(
            ERROR,
            "layout",
            "the app has no layout.",
            "app.layout = ... (a component, or a function making one).",
        )
    if callable(chosen) and not hasattr(chosen, "to_plotly_json"):
        try:
            with app.server.test_request_context("/"):
                return chosen()
        except Exception as problem:  # the layout itself is broken: say how
            return AppProblem(
                ERROR,
                "layout",
                f"the layout function failed: {type(problem).__name__}: " f"{problem}",
                "fix the layout; a page load fails the same way.",
            )
    return chosen


def _components(component: Any) -> Iterator[Any]:
    """`component` and every component within it."""
    if isinstance(component, (list, tuple)):
        for each in component:
            yield from _components(each)
        return
    if not hasattr(component, "to_plotly_json"):
        return
    yield component
    # Every prop, as Dash sends them (children, and any other prop holding
    # components: a shell's sheets, a panel's actions, ...).
    props = component.to_plotly_json().get("props", {})
    for value in props.values():
        if isinstance(value, (list, tuple)) or hasattr(value, "to_plotly_json"):
            yield from _components(value)


def _layout_problems(app: Any, layout: Any) -> Iterator[AppProblem]:
    from .notifications import NOTIFICATIONS
    from .pins import PIN_CLASS

    if type(layout).__name__ != "MantineProvider":
        yield AppProblem(
            ERROR,
            "Mantine's provider",
            "the layout isn't inside Mantine's provider, which sifti's "
            "components (and Mantine's) need to draw.",
            "wrap it: dmc.MantineProvider(layout, forceColorScheme="
            "sifti.server.color_scheme()), or sifti.server.provided(dmc, "
            "layout), which keeps a layout function a function.",
        )
    components = list(_components(layout))
    ids = {str(getattr(component, "id", "")) for component in components}
    if NOTIFICATIONS not in ids:
        yield AppProblem(
            ADVICE,
            "notifications",
            "the layout has no NotificationCenter, so notify()'s messages "
            "never appear.",
            "add sifti.notifications.NotificationCenter() to the layout.",
        )
    pinned = any(
        PIN_CLASS in str(getattr(component, "className", "") or "")
        for component in components
    )
    if pinned and "sifti_pins" not in (app.server.view_functions or {}):
        yield AppProblem(
            ERROR,
            "pins",
            "the layout has pins, but the app keeps no profiles, so a click "
            "saves nothing.",
            "sifti.profile.install_profile(app.server, store=...), after "
            "install_user (mount_dash does both).",
        )


# -------------------------------------------------------------- the shell


def _load(target: str) -> Any:
    """`module:attribute` from the current folder: an app, a server, or a
    factory making one (called with nothing)."""
    module_name, _, attribute = target.partition(":")
    import importlib

    sys.path.insert(0, os.getcwd())
    module = importlib.import_module(module_name)
    found = getattr(module, attribute or "app")
    is_factory = callable(found) and not hasattr(found, "callback_map")
    return found() if is_factory and not hasattr(found, "state") else found


def main(arguments: list[str] | None = None) -> int:
    """python -m sifti.check module:attribute: the problems, one per line;
    exit status 1 when any is an error."""
    given = sys.argv[1:] if arguments is None else arguments
    if len(given) != 1:
        print("usage: python -m sifti.check module:app_or_factory")
        return 2
    problems = check_app(_load(given[0]))
    for problem in problems:
        print(problem)
    if not problems:
        print("sifti: all set.")
    return 1 if any(problem.level == ERROR for problem in problems) else 0


if __name__ == "__main__":
    sys.exit(main())
