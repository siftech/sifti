"""sifti's own gallery: each component's entry (its name, where it's from,
what it's for, its examples), in categories, the side navigation's
sections. Adding a component is an entry here and an example file or two in
examples/; its page, link, search entry, props table, and pictures follow.

The gallery itself (Gallery, Entry, how examples and props are read) is
sifti.gallery.core, for any library's gallery; this is sifti's.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sifti.gallery.core import (  # noqa: F401  (sifti's gallery's names, as before)
    SHARED,
    Entry,
    Example,
    Gallery,
    Prop,
    _described,
    _without_docstring,
)
from sifti.gallery.core import props as _props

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
        examples=("timeline_density_basic", "timeline_density_strips"),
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


# The repository's logos, for the static site: there in a checkout of the
# repository, where the site is built (not in an installed sifti).
_ASSETS = Path(__file__).resolve().parents[3] / "docs" / "assets"

SIFTI = Gallery(
    ref="sifti.gallery.catalog:SIFTI",
    name="sifti",
    title="sifti gallery",
    entries=CATALOG,
    categories=CATEGORIES,
    examples="sifti.gallery.examples",
    intro=(
        "SIFT's interface kit for Dash: components, charts, themes, and a "
        "server. Each page here shows a component working, the code that drew "
        "it, and what it takes."
    ),
    links=(
        ("Getting started", f"{DOCS}GETTING-STARTED.md"),
        ("Guides", DOCS.replace("/blob/", "/tree/")),
        ("GitHub", "https://github.com/siftech/sifti"),
        ("PyPI", "https://pypi.org/project/sifti/"),
    ),
    docs=DOCS,
    logos={
        "light": _ASSETS / "sifti-logo-light.svg",
        "dark": _ASSETS / "sifti-logo-dark.svg",
        "mark": _ASSETS / "sifti-mark.svg",
    },
    site_url="https://siftech.github.io/sifti/",
    showcase="effect-plane",
    run='pip install "sifti[gallery]", then python -m sifti.gallery',
    license="Apache-2.0, Smart Information Flow Technologies, LLC.",
)


# sifti's gallery's own, by the names it had before galleries were general.


def entry_at(path: str) -> Entry | None:
    """The entry whose page is at `path` (/components/<slug>), else None."""
    return SIFTI.entry_at(path)


def sections() -> list[tuple[str, list[dict[str, str]]]]:
    """The side navigation's sections: each category's entries, by name."""
    return SIFTI.sections()


def example(name: str) -> Example:
    """The example in examples/<name>.py."""
    return SIFTI.example(name)


def example_callbacks() -> list[Any]:
    """Every example's own callback set (see Gallery.example_callbacks)."""
    return SIFTI.example_callbacks()


def props(entry: Entry) -> list[Prop]:
    """The component's arguments, described (see sifti.gallery.core.props)."""
    return _props(entry, SHARED)
