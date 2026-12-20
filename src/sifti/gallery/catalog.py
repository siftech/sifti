"""What the gallery shows: each component's entry (its name, where it's
from, what it's for, its examples), in categories, the side navigation's
sections. Adding a component is an entry here and an example file or two in
examples/; its page, link, search entry, and props table follow.
"""

from __future__ import annotations

import ast
import importlib
import inspect
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# The side navigation's sections, in order.
CATEGORIES = ("Charts", "Scores", "App shell", "Tables")

DOCS = "https://github.com/siftech/sifti/blob/main/docs/"  # the guides


@dataclass(frozen=True)
class Entry:
    """One component's page: slug (its address, /components/<slug>), name
    (as imported), category (one of CATEGORIES), summary (a sentence),
    target ("module.Name": what's imported, and whose signature the props
    table reads), examples (files in examples/, in order), and guide (a
    page of docs/, with any #section)."""

    slug: str
    name: str
    category: str
    summary: str
    target: str
    examples: tuple[str, ...]
    guide: str | None = None

    @property
    def href(self) -> str:
        return f"/components/{self.slug}"

    @property
    def module(self) -> str:
        return self.target.rpartition(".")[0]

    def component(self) -> Callable[..., Any]:
        """What the entry documents, imported."""
        module, _, name = self.target.rpartition(".")
        return getattr(importlib.import_module(module), name)


CATALOG = (
    Entry(
        slug="drift-chart",
        name="DriftChart",
        category="Charts",
        summary=(
            "How claims (or any ribbons) drift between two poles over time: "
            "where each is heard, and how much."
        ),
        target="sifti.drift.DriftChart",
        examples=("drift_chart_basic",),
        guide="CHARTS.md#drift-charts",
    ),
    Entry(
        slug="bar-chart",
        name="BarChart",
        category="Charts",
        summary="Bars, grouped or stacked, upright or sideways, in the theme's colors.",
        target="sifti.basic.BarChart",
        examples=("bar_chart_grouped", "bar_chart_horizontal"),
        guide="CHARTS.md",
    ),
    Entry(
        slug="score-ring",
        name="ScoreRing",
        category="Scores",
        summary=(
            "A score as a ring, filled to match, with the number (or a word) "
            "in the middle. ConfidenceRing and LikelihoodRing name the band."
        ),
        target="sifti.rings.ScoreRing",
        examples=("score_ring_basic", "confidence_ring_bands"),
        guide="COMPONENTS.md",
    ),
    Entry(
        slug="app-bar",
        name="AppBar",
        category="App shell",
        summary=(
            "The bar across an app's top: its name, links to its pages, and "
            "the buttons for its sheets (drawers, modals, docks)."
        ),
        target="sifti.shell.AppBar",
        examples=("app_bar_with_sheets",),
        guide="COMPONENTS.md",
    ),
    Entry(
        slug="grid",
        name="Grid",
        category="Tables",
        summary=(
            "A table people can sort, search, filter, and pick rows from "
            "(Dash AG Grid), in the theme's colors."
        ),
        target="sifti.grid.Grid",
        examples=("grid_basic", "grid_search_selection"),
        guide="COMPONENTS.md",
    ),
)


def entry_at(path: str) -> Entry | None:
    """The entry whose page is at `path` (/components/<slug>), else None."""
    return next((entry for entry in CATALOG if entry.href == path.rstrip("/")), None)


def sections() -> list[tuple[str, list[dict[str, str]]]]:
    """The side navigation's sections: each category's entries, by name."""
    return [
        (
            category,
            [
                {"label": entry.name, "href": entry.href}
                for entry in sorted(CATALOG, key=lambda entry: entry.name)
                if entry.category == category
            ],
        )
        for category in CATEGORIES
    ]


# ---------------------------------------------------------------- examples


@dataclass(frozen=True)
class Example:
    """An example file: its caption (its docstring), its code (the file
    without the docstring), and what it draws (example())."""

    name: str
    caption: str
    code: str
    draw: Callable[[], Any]


def example(name: str) -> Example:
    """The example in examples/<name>.py."""
    module = importlib.import_module(f"sifti.gallery.examples.{name}")
    source = Path(inspect.getfile(module)).read_text(encoding="utf-8")
    return Example(
        name=name,
        caption=" ".join((module.__doc__ or "").split()),
        code=_without_docstring(source),
        draw=module.example,
    )


def _without_docstring(source: str) -> str:
    """A module's source without its docstring (shown as the caption), and
    the blank lines after it."""
    body = ast.parse(source).body
    first = body[0] if body else None
    if (
        isinstance(first, ast.Expr)
        and isinstance(first.value, ast.Constant)
        and isinstance(first.value.value, str)
    ):
        lines = source.splitlines()[first.end_lineno :]
        return "\n".join(lines).strip("\n") + "\n"
    return source


# ------------------------------------------------------------------- props


@dataclass(frozen=True)
class Prop:
    """One of a component's arguments, for its props table."""

    name: str
    annotation: str
    default: str
    description: str


def props(entry: Entry) -> list[Prop]:
    """The component's arguments, from its signature, each with what its
    docstring says of it (sifti's docstrings say "name: what it is", or
    "name, other: what they are"; "" when it says nothing)."""
    component = entry.component()
    docstring = " ".join((inspect.getdoc(component) or "").split())
    found = []
    for parameter in inspect.signature(component).parameters.values():
        name = parameter.name
        if parameter.kind is parameter.VAR_KEYWORD:
            name = f"**{name}"
        elif parameter.kind is parameter.VAR_POSITIONAL:
            name = f"*{name}"
        annotation = parameter.annotation
        found.append(
            Prop(
                name=name,
                annotation=(
                    ""
                    if annotation is parameter.empty
                    else (
                        annotation
                        if isinstance(annotation, str)
                        else inspect.formatannotation(annotation)
                    )
                ),
                default=(
                    "required"
                    if parameter.default is parameter.empty
                    and parameter.kind
                    in (parameter.POSITIONAL_OR_KEYWORD, parameter.KEYWORD_ONLY)
                    else (
                        ""
                        if parameter.default is parameter.empty
                        else repr(parameter.default)
                    )
                ),
                description=_described(parameter.name, docstring),
            ),
        )
    return found


def _described(name: str, docstring: str) -> str:
    """What `docstring` says of the argument `name`, in either of the ways
    sifti's docstrings say it: "name: what it is" (or "name, other: what
    they are"), up to its semicolon or the end of its sentence; or "`name`,
    what it is", up to the clause's end."""
    names = rf"(?:\w+, )*{re.escape(name)}(?:, \w+)*"
    found = re.search(rf"(?:^|[.;:(] |\b){names}: (.+?)(?:;|\. |\.$|$)", docstring)
    if found is None:
        found = re.search(
            rf"`{re.escape(name)}`, (.+?)(?:;|\)| \(|, |\. |\.$|$)",
            docstring,
        )
    return found.group(1).strip() if found else ""
