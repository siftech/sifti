"""Every Mantine component sifti uses takes every property sifti passes it.

sifti supports Mantine Components 2.x and 3.x, whose components differ in
places; a property one version lacks is silently ignored or rejected only
when that code runs. This reads sifti's own source for every dmc.X(...)
call and the keywords it passes, and checks them against the installed
components' constructors (Dash makes one parameter per property), so a
mismatch fails here, for whichever version is installed."""

import ast
import inspect
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[1] / "src" / "sifti"


def mantine_calls() -> dict[str, dict[str, list[str]]]:
    """Each Mantine component sifti calls: the keywords it passes, and
    where (file and line), from the source."""
    calls: dict[str, dict[str, list[str]]] = {}
    for path in sorted(SOURCE.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text())):
            if not isinstance(node, ast.Call):
                continue
            target = node.func
            if not (
                isinstance(target, ast.Attribute)
                and isinstance(target.value, ast.Name)
                and target.value.id == "dmc"
                and target.attr[:1].isupper()
            ):
                continue
            used = calls.setdefault(target.attr, {})
            for keyword in node.keywords:
                if keyword.arg is not None:  # not **props, whose names vary
                    place = f"{path.name}:{node.lineno}"
                    used.setdefault(keyword.arg, []).append(place)
    return calls


# Components sifti uses only where the installed Mantine Components has them,
# checking first: windows (sifti.shell.windows_available, 3.1 and later) and
# submenus (sifti.shell.menu_group falls back to a labeled group). Missing,
# they're skipped; present, their properties are checked like the rest.
FEATURE_DETECTED = {
    "FloatingWindow",
    "FloatingWindowResizeHandle",
    "SubMenu",
    "SubMenuDropdown",
    "SubMenuItem",
    "SubMenuTarget",
}


def test_the_scan_finds_sifti_s_mantine_components():
    calls = mantine_calls()
    assert {"RingProgress", "Text", "NotificationContainer"} <= set(calls)
    assert "rootColor" in calls["RingProgress"]


def test_every_property_sifti_passes_exists_in_the_installed_mantine():
    pytest.importorskip("dash_mantine_components._imports_")  # the real one
    import dash_mantine_components as dmc

    problems = []
    for component, keywords in sorted(mantine_calls().items()):
        made = getattr(dmc, component, None)
        if made is None and component in FEATURE_DETECTED:
            continue  # sifti checks for it before using it
        if made is None:
            problems.append(f"dmc.{component} doesn't exist (used at {keywords})")
            continue
        # Dash makes one constructor parameter per property.
        properties = set(inspect.signature(made.__init__).parameters)
        for keyword, places in sorted(keywords.items()):
            if keyword not in properties:
                problems.append(f"dmc.{component} has no {keyword!r} ({places[0]})")
    version = getattr(dmc, "__version__", "?")
    assert not problems, f"Mantine Components {version}:\n" + "\n".join(problems)


def test_the_shell_checks_for_what_it_may_not_find():
    # Each feature-detected component is one sifti checks for: a mistake in
    # FEATURE_DETECTED would hide a real gap.
    source = (SOURCE / "shell.py").read_text()
    assert 'hasattr(dmc, "FloatingWindow")' in source
    assert 'hasattr(dmc, "SubMenu")' in source
    assert FEATURE_DETECTED <= set(mantine_calls())
