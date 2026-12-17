"""Each extra works with only what installing it brings: a fresh Python,
with every other extra's package blocked (unless the extra's own packages
depend on it), imports what the extra provides and builds something with
it. So a module reaching for another extra's package fails here, whatever is
installed."""

import re
import subprocess
import sys
import textwrap
import tomllib
from pathlib import Path

import pytest

# Packages whose import name isn't their distribution's name.
IMPORT_NAMES = {
    "pillow": "PIL",
    "scikit-learn": "sklearn",
    "umap-learn": "umap",
}


def _import_name(requirement: str) -> str:
    distribution = re.split(r"[<>=!~\[;\s]", requirement, maxsplit=1)[0].lower()
    return IMPORT_NAMES.get(distribution, distribution.replace("-", "_"))


# Each extra's packages, by import name, read from pyproject.toml, so this
# test follows the extras as they change.
_PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"
_EXTRAS = tomllib.loads(_PYPROJECT.read_text())["project"]["optional-dependencies"]
PACKAGES = {
    extra: {_import_name(requirement) for requirement in requirements}
    for extra, requirements in _EXTRAS.items()
    if extra != "all"
}
EVERY = set().union(*PACKAGES.values())


def brought_by(extra: str) -> set[str]:
    """The import names installing `extra` brings: its packages, and
    everything they depend on, read from the installed packages' metadata
    (Dash depends on Plotly, so the mantine extra brings Plotly too)."""
    from importlib import metadata

    distributions_of = metadata.packages_distributions()  # import name -> dists
    imports_of: dict[str, set[str]] = {}
    for name, distributions in distributions_of.items():
        for distribution in distributions:
            key = distribution.lower().replace("_", "-")
            imports_of.setdefault(key, set()).add(name)
    wanted = [
        distribution
        for import_name in PACKAGES.get(extra, set())
        for distribution in distributions_of.get(import_name, [])
    ]
    seen: set[str] = set()
    while wanted:
        distribution = wanted.pop().lower().replace("_", "-")
        if distribution in seen:
            continue
        seen.add(distribution)
        try:
            requirements = metadata.requires(distribution) or []
        except metadata.PackageNotFoundError:
            continue
        for requirement in requirements:
            if "extra ==" in requirement:
                continue  # only for that package's own extras
            wanted.append(re.split(r"[<>=!~\[;\s(]", requirement, maxsplit=1)[0])
    brought = set(PACKAGES.get(extra, set()))
    for distribution in seen:
        brought |= imports_of.get(distribution, set())
    return brought


# What each extra promises: code run with only its packages (and the base).
PROMISES = {
    "base": """
        from sifti.i18n import tr
        from sifti.theme import CONFIDENCE_SCALE, color_at

        color_at(0.5, CONFIDENCE_SCALE), tr("Copy")
    """,
    "dash": """
        from sifti.status import StatusItem, StatusList, register_status

        register_status("warning", mark="!", color="orange")
        StatusList([StatusItem("`x` checked", "passed")], empty="None.")
    """,
    "flows": """
        from sifti.flows import Flow, ProvenanceGraph, confidence_color

        graph = ProvenanceGraph()
        graph.add_glyph("rate", kind="value", color=confidence_color(0.7))
        Flow(graph, id="flow")
    """,
    "grid": """
        from sifti.grid import Grid, number_column, text_column

        Grid([{"a": "x", "n": 1}], [text_column("a"), number_column("n")], search=True)
    """,
    "mantine": """
        from sifti.dash import CodeView, Markdown, Panel, PropVals
        from sifti.mantine import ChatEntry, ChatInput, ConfidenceRing
        from sifti.notifications import NotificationCenter, success
        from sifti.shell import AppBar, AppPage, BarMenu, Sheet, Sheets

        ChatEntry("Hello, $x$.", math=True, thinking="Hmm.")
        ConfidenceRing(0.7), Panel("x"), PropVals({"a": 1}), CodeView("x = 1")
        Markdown("$5"), NotificationCenter(), success("Saved.")
        sheets = Sheets([Sheet("lexicon", "Lexicon", "x")])
        AppPage(AppBar("app", [BarMenu("File", [])], [sheets.buttons()]), sheets.around())
    """,
}


def run_with_only(extra: str, code: str) -> subprocess.CompletedProcess:
    """Run code in a fresh Python where packages outside `extra` can't be
    imported (as if not installed)."""
    blocked = sorted(EVERY - brought_by(extra))
    program = (
        textwrap.dedent(
            f"""
        import importlib.abc
        import sys

        BLOCKED = {blocked!r}

        class Blocker(importlib.abc.MetaPathFinder):
            def find_spec(self, name, path=None, target=None):
                if name.split(".")[0] in BLOCKED:
                    raise ModuleNotFoundError(f"No module named {{name!r}}", name=name)
                return None

        sys.meta_path.insert(0, Blocker())
        """,
        )
        + textwrap.dedent(code)
    )
    return subprocess.run(
        [sys.executable, "-c", program],
        capture_output=True,
        text=True,
        timeout=120,
    )


@pytest.mark.parametrize("extra", sorted(PROMISES))
def test_each_extra_works_with_only_its_own_packages(extra):
    allowed = PACKAGES.get(extra, set())
    missing = [
        name
        for name in sorted(allowed)
        if subprocess.run(
            [sys.executable, "-c", f"import {name}"],
            capture_output=True,
        ).returncode
    ]
    if missing:
        pytest.skip(f"{extra}'s packages aren't all installed: {missing}")
    result = run_with_only(extra, PROMISES[extra])
    assert result.returncode == 0, result.stderr[-2000:]


def test_charts_say_what_to_install_when_plotly_is_missing():
    if "plotly" in brought_by("mantine"):
        pytest.skip("Dash depends on Plotly, so the mantine extra brings it")
    result = run_with_only(
        "mantine",
        """
        from sifti.dash import WebGraph

        try:
            WebGraph({"data": []})
        except ImportError as problem:
            assert "sifti[charts]" in str(problem), problem
        else:
            raise AssertionError("WebGraph drew without plotly")
        """,
    )
    if "aren't all installed" in result.stderr:
        pytest.skip("the mantine extra isn't installed")
    assert result.returncode == 0, result.stderr[-2000:]
