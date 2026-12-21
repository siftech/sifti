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
CATEGORIES = (
    "Charts",
    "Comparisons",
    "Over time",
    "Maps and spaces",
    "Scores",
    "Content",
    "Chat",
    "App shell",
    "Feedback",
    "Tables",
    "Pins",
)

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
        category="Over time",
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
        slug="scatter-chart",
        name="ScatterChart",
        category="Charts",
        summary=(
            "Points of one measure against another, a series per group, optionally in facets."
        ),
        target="sifti.basic.ScatterChart",
        examples=("scatter_chart_basic",),
        guide="CHARTS.md#scatter-charts",
    ),
    Entry(
        slug="box-chart",
        name="BoxChart",
        category="Charts",
        summary=("Distributions side by side, as box plots, one per category."),
        target="sifti.basic.BoxChart",
        examples=("box_chart_basic",),
        guide="CHARTS.md",
    ),
    Entry(
        slug="polar-chart",
        name="PolarChart",
        category="Charts",
        summary=("Values around a circle: one angle per category, a series per group."),
        target="sifti.polar.PolarChart",
        examples=("polar_chart_basic",),
        guide="CHARTS.md",
    ),
    Entry(
        slug="tally-pie",
        name="TallyPie",
        category="Charts",
        summary=("Counts per category as a donut, from a tally or a column to count."),
        target="sifti.tally.TallyPie",
        examples=("tally_pie_basic",),
        guide="CHARTS.md",
    ),
    Entry(
        slug="tally-bar",
        name="TallyBar",
        category="Charts",
        summary=(
            "Counts per category as one stripe: lengths, easier to compare than angles."
        ),
        target="sifti.tally.TallyBar",
        examples=("tally_bar_basic",),
        guide="CHARTS.md",
    ),
    Entry(
        slug="delta-chart",
        name="DeltaChart",
        category="Comparisons",
        summary=(
            "Change from a baseline, per category: a line from the dot (before) to the arrowhead (now)."
        ),
        target="sifti.delta.DeltaChart",
        examples=("delta_chart_basic",),
        guide="CHARTS.md",
    ),
    Entry(
        slug="diverging-chart",
        name="DivergingChart",
        category="Comparisons",
        summary=(
            "For and against from a middle line, per category, from counts (negative, neutral, positive)."
        ),
        target="sifti.diverging.DivergingChart",
        examples=("diverging_chart_basic", "diverging_survey_chart"),
        guide="CHARTS.md",
    ),
    Entry(
        slug="rank-chart",
        name="RankChart",
        category="Comparisons",
        summary=(
            "Categories ranked by a value, or by its size with its sign as color."
        ),
        target="sifti.rank.RankChart",
        examples=("rank_chart_signed",),
        guide="CHARTS.md",
    ),
    Entry(
        slug="log-odds-chart",
        name="LogOddsChart",
        category="Comparisons",
        summary=(
            "What's over-represented in one corpus against another, with significance marked."
        ),
        target="sifti.rank.LogOddsChart",
        examples=("log_odds_chart_basic",),
        guide="CHARTS.md",
    ),
    Entry(
        slug="effect-plane",
        name="EffectPlane",
        category="Comparisons",
        summary=(
            "Two effects of each item at once, against the rest, as a plane; significant ones outlined."
        ),
        target="sifti.effects.EffectPlane",
        examples=("effect_plane_basic",),
        guide="CHARTS.md#effect-planes",
    ),
    Entry(
        slug="timeline-histogram",
        name="TimelineHistogram",
        category="Over time",
        summary=(
            "Counts per time bin, optionally stacked by category, with a stripe of totals."
        ),
        target="sifti.timeline.TimelineHistogram",
        examples=("timeline_histogram_stacked",),
        guide="CHARTS.md",
    ),
    Entry(
        slug="timeline-density",
        name="TimelineDensity",
        category="Over time",
        summary=(
            "Where a value falls over time, as a density in the theme's sequential scale."
        ),
        target="sifti.timeline.TimelineDensity",
        examples=("timeline_density_basic",),
        guide="CHARTS.md",
    ),
    Entry(
        slug="choropleth-map",
        name="ChoroplethMap",
        category="Maps and spaces",
        summary=(
            "Regions colored by a value, in layers, on sifti's boundaries or your own."
        ),
        target="sifti.geo.ChoroplethMap",
        examples=("choropleth_map_basic",),
        guide="CHARTS.md#maps",
    ),
    Entry(
        slug="point-cloud-chart",
        name="PointCloudChart",
        category="Maps and spaces",
        summary=(
            "Points as a space (z), a terrain (height), or a flat map: projections of embeddings, say."
        ),
        target="sifti.point_cloud.PointCloudChart",
        examples=("point_cloud_terrain",),
        guide="CHARTS.md#point-clouds-and-projections",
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
        examples=(
            "score_ring_basic",
            "confidence_ring_bands",
            "likelihood_ring_terms",
        ),
        guide="COMPONENTS.md#score-rings",
    ),
    Entry(
        slug="panel",
        name="Panel",
        category="Content",
        summary=(
            "A titled container for anything: described, papered, scrolling, or folding away."
        ),
        target="sifti.dash.Panel",
        examples=("panel_collapsible",),
        guide="COMPONENTS.md#layout-and-controls",
    ),
    Entry(
        slug="markdown",
        name="Markdown",
        category="Content",
        summary=(
            "Markdown, with math when asked for, and amounts of money kept as money."
        ),
        target="sifti.dash.Markdown",
        examples=("markdown_math",),
        guide="COMPONENTS.md#markdown-and-math",
    ),
    Entry(
        slug="code-view",
        name="CodeView",
        category="Content",
        summary=(
            "Code with highlighting and a Copy button that copies it exactly as given."
        ),
        target="sifti.dash.CodeView",
        examples=("code_view_json",),
        guide="COMPONENTS.md#layout-and-controls",
    ),
    Entry(
        slug="prop-vals",
        name="PropVals",
        category="Content",
        summary=(
            "Properties and their values, compact: labels over chips, long lists counted."
        ),
        target="sifti.dash.PropVals",
        examples=("prop_vals_inline",),
        guide="COMPONENTS.md#layout-and-controls",
    ),
    Entry(
        slug="empty-state",
        name="EmptyState",
        category="Content",
        summary=(
            "A quiet placeholder for no data, instead of a chart with empty axes."
        ),
        target="sifti.dash.EmptyState",
        examples=("empty_state_basic",),
        guide="COMPONENTS.md#layout-and-controls",
    ),
    Entry(
        slug="alert",
        name="Alert",
        category="Content",
        summary=("An alert, in an accent color for how much it matters."),
        target="sifti.mantine.Alert",
        examples=("alert_kinds",),
        guide="COMPONENTS.md#layout-and-controls",
    ),
    Entry(
        slug="status-list",
        name="StatusList",
        category="Content",
        summary=(
            "Rows each marked passed, failed, or a note, with what failed explained."
        ),
        target="sifti.status.StatusList",
        examples=("status_list_checks",),
        guide="COMPONENTS.md#status-lists",
    ),
    Entry(
        slug="findings-list",
        name="FindingsList",
        category="Content",
        summary=(
            "What the charts' tests found, as sentences, each linking to its chart."
        ),
        target="sifti.dash.FindingsList",
        examples=("findings_list_basic",),
        guide="CHARTS.md",
    ),
    Entry(
        slug="nuggets",
        name="Nuggets",
        category="Content",
        summary=("Small chips, one per item, to check, look into, or remove."),
        target="sifti.mantine.Nuggets",
        examples=("nuggets_topics",),
        guide="COMPONENTS.md#layout-and-controls",
    ),
    Entry(
        slug="chat-entry",
        name="ChatEntry",
        category="Chat",
        summary=(
            "One message: a card with its speaker's avatar and name on a tint of their color."
        ),
        target="sifti.chat.ChatEntry",
        examples=("chat_entries",),
        guide="COMPONENTS.md#chat",
    ),
    Entry(
        slug="chat-history",
        name="ChatHistory",
        category="Chat",
        summary=(
            "A conversation's messages in a column that scrolls and follows new ones."
        ),
        target="sifti.chat.ChatHistory",
        examples=("chat_entries",),
        guide="COMPONENTS.md#chat",
    ),
    Entry(
        slug="chat-input",
        name="ChatInput",
        category="Chat",
        summary=("Where someone writes to an AI agent: a growing box and its actions."),
        target="sifti.chat.ChatInput",
        examples=("chat_input_actions",),
        guide="COMPONENTS.md#chat-input",
    ),
    Entry(
        slug="bar-menu",
        name="BarMenu",
        category="App shell",
        summary=(
            "A named menu on the app's bar (File, View, ...), in the bar's colors."
        ),
        target="sifti.shell.BarMenu",
        examples=("bar_menu_file",),
        guide="COMPONENTS.md#the-bar",
    ),
    Entry(
        slug="side-nav",
        name="SideNav",
        category="App shell",
        summary=(
            "Links down the side of a page, in sections, the page showing marked."
        ),
        target="sifti.shell.SideNav",
        examples=("side_nav_sections",),
        guide="COMPONENTS.md#the-bar",
    ),
    Entry(
        slug="notify",
        name="notify",
        category="Feedback",
        summary=(
            "Notifications from any callback, background ones too, in the page's NotificationCenter."
        ),
        target="sifti.notifications.notify",
        examples=("notifications_kinds",),
        guide="COMPONENTS.md#notifications",
    ),
    Entry(
        slug="progress-panel",
        name="ProgressPanel",
        category="Feedback",
        summary=(
            "A long task's progress from a background callback: a bar, and each step's timing."
        ),
        target="sifti.mantine.ProgressPanel",
        examples=("progress_panel_run",),
        guide="COMPONENTS.md#progress",
    ),
    Entry(
        slug="pin-toggle",
        name="PinToggle",
        category="Pins",
        summary=(
            "A button keeping an item in the person's profile, its title kept with it."
        ),
        target="sifti.pins.PinToggle",
        examples=("pin_toggle_claims",),
        guide="COMPONENTS.md#profiles-and-pins",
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
        guide="COMPONENTS.md#the-bar",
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
        guide="COMPONENTS.md#grids",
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
    callbacks: Any = None  # its own set (sifti.callbacks.Callbacks), if any


def example(name: str) -> Example:
    """The example in examples/<name>.py."""
    module = importlib.import_module(f"sifti.gallery.examples.{name}")
    source = Path(inspect.getfile(module)).read_text(encoding="utf-8")
    return Example(
        name=name,
        caption=" ".join((module.__doc__ or "").split()),
        code=_without_docstring(source),
        draw=module.example,
        callbacks=getattr(module, "callbacks", None),
    )


def example_callbacks() -> list[Any]:
    """Every example's own callback set, loading every example: the gallery
    installs them all as it starts, since the page changes without
    reloading, and a callback must be known before the page is."""
    found = []
    for name in sorted({name for entry in CATALOG for name in entry.examples}):
        sets = example(name).callbacks
        if sets is not None and sets not in found:
            found.append(sets)
    return found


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
                description=(
                    _described(parameter.name, docstring)
                    or SHARED.get(parameter.name, "")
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
