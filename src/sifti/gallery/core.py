"""A gallery of components, for any library of Dash components: what it
shows (a Gallery: its entries, in categories, each with example files), and
what it reads from the code (each example's caption and code, each
component's props from its signature and docstring). sifti's own gallery is
one (sifti.gallery.catalog.SIFTI); a library built on sifti makes its own
and gets the same app, pages, and static site:

    GALLERY = Gallery(
        ref="mylib.gallery:GALLERY",          # where this object lives
        name="mylib",
        title="mylib gallery",
        entries=(Entry("widget", "Widget", "Widgets", "What it's for.",
                       "mylib.widgets.Widget", ("widget_basic",)),),
        categories=("Widgets",),
        examples="mylib.gallery.examples",    # a package: one file per example
    )

    python -m sifti.gallery --gallery mylib.gallery:GALLERY
    python -m sifti.gallery.site all --gallery mylib.gallery:GALLERY

Each example file is a module with a docstring (its caption), a function
example() returning what to show, and, if it needs any, its own callback
set (`callbacks`, a sifti.callbacks.Callbacks).
"""

from __future__ import annotations

import ast
import importlib
import inspect
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Entry:
    """One component's page: slug (its address, /components/<slug>), name
    (as imported), category (one of the gallery's categories), summary (a
    sentence), target ("module.Name": what's imported, and whose signature
    the props table reads), examples (files in the gallery's examples
    package, in order), and guide (a page of the gallery's docs, with any
    #section)."""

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


@dataclass(frozen=True)
class Example:
    """An example file: its caption (its docstring), its code (the file
    without the docstring), and what it draws (example())."""

    name: str
    caption: str
    code: str
    draw: Callable[[], Any]
    callbacks: Any = None  # its own set (sifti.callbacks.Callbacks), if any


@dataclass(frozen=True)
class Prop:
    """One of a component's arguments, for its props table."""

    name: str
    annotation: str
    default: str
    description: str


@dataclass(frozen=True)
class Gallery:
    """A library's gallery: everything about it that isn't sifti's own.

    ref: where this object lives, as "module:NAME" (the app and the site
    tool load it from there, in processes of their own); name: the
    library's name, the bar's wordmark; title: the page's title; entries
    and categories (the side navigation's sections, in order); examples:
    the package holding the example files; intro: a sentence or two for
    the home page; links: (label, address) pairs for the home page and the
    site's bar (a guide, the repository); docs: where entries' guides are
    (an address their `guide` follows); shared: what arguments the
    components share mean, for those a component's docstring doesn't
    describe (sifti's charts' by default); logos: the site's logo files,
    {"light": path, "dark": path, "mark": path}, for a dark and a light
    page and the tab's icon; site_url: where the static site is published
    (for a README's links to its pictures); showcase: the entry whose whole
    page the site also pictures (for a README); run: how a reader starts
    the gallery, said on the site; license: the site's footer line.
    """

    ref: str
    name: str
    title: str
    entries: tuple[Entry, ...]
    categories: tuple[str, ...]
    examples: str
    intro: str = ""
    links: tuple[tuple[str, str], ...] = ()
    docs: str | None = None
    shared: Mapping[str, str] = field(default_factory=lambda: SHARED)
    logos: Mapping[str, Path] | None = None
    site_url: str | None = None
    showcase: str | None = None
    run: str = ""
    license: str = ""

    def entry_at(self, path: str) -> Entry | None:
        """The entry whose page is at `path` (/components/<slug>), else None."""
        return next(
            (entry for entry in self.entries if entry.href == path.rstrip("/")),
            None,
        )

    def sections(self) -> list[tuple[str, list[dict[str, str]]]]:
        """The side navigation's sections: each category's entries, by name."""
        return [
            (
                category,
                [
                    {"label": entry.name, "href": entry.href}
                    for entry in sorted(self.entries, key=lambda entry: entry.name)
                    if entry.category == category
                ],
            )
            for category in self.categories
        ]

    def example(self, name: str) -> Example:
        """The example in the examples package's <name>.py."""
        module = importlib.import_module(f"{self.examples}.{name}")
        source = Path(inspect.getfile(module)).read_text(encoding="utf-8")
        return Example(
            name=name,
            caption=" ".join((module.__doc__ or "").split()),
            code=_without_docstring(source),
            draw=module.example,
            callbacks=getattr(module, "callbacks", None),
        )

    def example_callbacks(self) -> list[Any]:
        """Every example's own callback set, loading every example: the
        gallery installs them all as it starts, since the page changes
        without reloading, and a callback must be known before the page is."""
        found = []
        for name in sorted({name for entry in self.entries for name in entry.examples}):
            sets = self.example(name).callbacks
            if sets is not None and sets not in found:
                found.append(sets)
        return found

    def props(self, entry: Entry) -> list[Prop]:
        """The entry's component's arguments, each with what its docstring
        says of it (or, failing that, `shared`'s description)."""
        return props(entry, self.shared)

    def undescribed(self) -> list[str]:
        """Every argument of every entry's component that nothing describes,
        as "Component.argument": for a library's test that its props tables
        are complete (assert gallery.undescribed() == [])."""
        return [
            f"{entry.name}.{prop.name}"
            for entry in self.entries
            for prop in self.props(entry)
            if not prop.description
        ]


def load_gallery(ref: str) -> Gallery:
    """The gallery at `ref`, "module:NAME"."""
    module, _, name = ref.partition(":")
    if not module or not name:
        raise ValueError(f'a gallery is named "module:NAME", not {ref!r}')
    gallery = getattr(importlib.import_module(module), name)
    if not isinstance(gallery, Gallery):
        raise TypeError(f"{ref} is a {type(gallery).__name__}, not a Gallery")
    return gallery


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


def props(entry: Entry, shared: Mapping[str, str] | None = None) -> list[Prop]:
    """The component's arguments, from its signature, each with what its
    docstring says of it (sifti's docstrings say "name: what it is", or
    "name, other: what they are"), else what `shared` says of arguments by
    that name (sifti's charts' SHARED by default), else ""."""
    shared = SHARED if shared is None else shared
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
                description=(
                    _described(parameter.name, docstring)
                    or shared.get(parameter.name, "")
                ),
            ),
        )
    return found


# What arguments sifti's charts share mean, for those a component's own
# docstring doesn't describe (its own description always comes first). From
# the chart contract (docs/CHARTS.md) and sifti.style.
SHARED = {
    "data": "the rows to draw (a DataFrame)",
    "x": "the column along the x axis",
    "y": "the column along the y axis",
    "color": "the column whose values make the series, one color each",
    "colors": (
        "the series' or categories' colors, by name (concept colors, say); "
        "by default, the theme's"
    ),
    "x_title": "the x axis's title (hidden unless given)",
    "y_title": "the y axis's title (hidden unless given)",
    "legend_title": "the legend's title (none unless given)",
    "size_title": "the title of the size's legend",
    "color_title": "the title of the color scale",
    "height_title": "the title of the height's scale",
    "show_legend": "whether the legend shows",
    "max_label_chars": (
        "shortens the drawn category labels to this many characters; hover "
        "and click data keep the full names"
    ),
    "bold_labels": "the category labels in bold",
    "label_size": "the labels' font size, in pixels",
    "labels": "labels to show instead of the category names, by category",
    "plotly_options": "passed straight to Plotly, for anything not covered here",
    "top": "only this many categories, the largest (the rest folded together)",
    "percent": "values shown as percentages",
    "value_range": "the value axis's range, (low, high); by default, fitted",
    "pole_labels": "names for the value scale's two ends (negative, positive)",
    "significance": (
        '"zero", "rest", or "baseline" (with baseline=): the test marking a '
        "category as significantly different; or the caller's own p-values. "
        "None: no test"
    ),
    "baseline": 'the category significance="baseline" compares against',
    "test": "the statistical test significance= runs",
    "stars_by": (
        '"q" (corrected for testing many categories) or "p": which sets the '
        "significance glyph's dots"
    ),
    "significance_display": (
        '"plot" (glyphs beside the bars) or "labels" (in the category labels)'
    ),
    "show_direction": "significance glyphs point up or down with the effect",
    "show_untested": (
        "a muted placeholder for categories not tested, never a blank that "
        "reads as not significant"
    ),
    "marks": "marks drawn on categories (significance glyphs, or your own)",
    "findings": "Findings to record (for a FindingsList), from the tests",
    "interactive": "whether the chart takes hover and clicks, or is a picture",
    "click_payload": (
        "the app's own data per category, handed back with a click "
        "(click_payload(click_data))"
    ),
    "side_payload": "the app's own data per side, handed back with a click",
    "sign_payloads": "the app's own data per sign, handed back with a click",
    "side_colors": "the two sides' colors (negative, positive)",
    "side_labels": "the two sides' names (negative, positive)",
    "base_height": "the chart's height before its rows, in pixels",
    "row_height": "each row's height, in pixels",
    "bar_height": "each bar's height, in pixels",
    "height_per_bar": "each bar's share of the height, in pixels",
    "time": "the column of timestamps",
    "time_range": "the dates shown, (start, end); by default, the data's",
    "show_dates": "the date axis's labels",
    "select_time": "a drag selects a time range, for a callback",
    "select_direction": "which way a drag selects",
    "note_undated": "a note counting the rows without a date",
    "inner_title": "a title inside the plot's top corner",
    "inner_title_color": "the inner title's color",
    "theme": "the theme to draw in (default: the page's current one)",
    "id": "the component's id",
    "className": "more CSS classes",
    "h": 'the height (pixels, or CSS: "50vh")',
    "w": 'the width (pixels, or CSS: "100%")',
    "bg": "the background color",
    "display": "CSS display",
    "hidden": "hidden, but kept in the layout (for callbacks to show)",
    **{
        name: f'Mantine\'s {kind}{side}: a size ("xs" to "xl") or pixels'
        for prefix, kind in (("m", "margin"), ("p", "padding"))
        for name, side in (
            (prefix, ""),
            (f"{prefix}x", ", left and right"),
            (f"{prefix}y", ", top and bottom"),
            (f"{prefix}t", ", top"),
            (f"{prefix}b", ", bottom"),
            (f"{prefix}l", ", left"),
            (f"{prefix}r", ", right"),
            (f"{prefix}s", ", at the start (left, in left-to-right text)"),
            (f"{prefix}e", ", at the end (right, in left-to-right text)"),
        )
    },
    "options": "more keyword arguments, passed on to what draws it",
    "props": "more props, for the underlying Dash component",
    "panel_options": "the Panel's (title, description, h, papered, ...)",
    "style": (
        "sifti's style options: h, w (the size), c (a color, or colors by "
        "name), title, theme, margin, graph (a WebGraph's options), opacity"
    ),
}


# Where an argument's description can start: the docstring's start, after a
# sentence or clause ("Arguments: x: ...; y: ...", even one closing a
# parenthesis), a bullet ("* x: ..."), or an opening parenthesis.
_STARTS = r"(?:^|[.;:] |\.\) |\* |\()"
# How one description names several arguments: "x, y:", "x / y:", "x and y:".
_JOINED = r"(?:, | / | and )"


def _described(name: str, docstring: str) -> str:
    """What `docstring` says of the argument `name`, in the ways sifti's
    docstrings say it: "name: what it is" (or "name, other: what they
    are"), up to its semicolon or the end of its sentence; "`name`, what it
    is", up to the clause's end; or "`name` is what it is".

    Each counts only where a description can start (_STARTS). Elsewhere the
    same shape is prose about something else: "Click data: [x, color]"
    describes a click, not `data`; "{name: ...}" sketches a mapping;
    "sifti.theme:" names a module; "with `data`, the column ..." describes
    another argument."""
    names = rf"(?:\w+{_JOINED})*{re.escape(name)}(?:{_JOINED}\w+)*"
    found = re.search(rf"{_STARTS}(?:{names}): (.+?)(?:;|\. |\.$|$)", docstring)
    if found is None:
        found = re.search(
            # Also after "then" or "and", listing ("then `left`, the app's
            # pieces; then `right`, ..."), never after "with" or "at".
            rf"(?:{_STARTS}|then |and )`{re.escape(name)}`, "
            rf"(.+?)(?:;|\)| \(|, |\. |\.$|$)",
            docstring,
        )
    if found is None:  # "`name` is what it is."
        found = re.search(
            rf"{_STARTS}`{re.escape(name)}` (?:is|are) (.+?)(?:;|\. |\.$|$)",
            docstring,
        )
    return found.group(1).strip() if found else ""
