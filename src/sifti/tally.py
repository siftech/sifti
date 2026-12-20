"""Tallies: how a count splits across categories, as a donut or a stripe.

TallyPie draws a small donut; TallyBar draws a single 100%-stacked stripe, which
is easier to compare by eye (lengths rather than angles) and lines up with a
timeline's width. TimelineHistogram(stripe=True) puts the same stripe under its
own plot, built from the same pieces here.

The largest categories get their own concept colors; the rest, and any slice
below a minimum share, fold into one "Others (n)" slice. Categories given
explicit colors through `c` (for example polarity colors for agree / neutral /
disagree) are never folded.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Unpack

import pandas as pd
import plotly.graph_objects as go

from .colors import ConceptColors, assign_concept_colors, current_concept_colors
from .i18n import tr
from .style import (
    StyleKwargs,
    apply_style,
    set_interactive,
    with_automatic_margin,
)
from .theme import Theme, current_theme

# --------------------------------------------------------------- data helpers


def tally_counts(
    tally: Mapping[str, float] | pd.Series | None = None,
    data: pd.DataFrame | None = None,
    value: str | None = None,
) -> pd.Series:
    """Counts per category, largest first (ties in first-seen order).

    Pass a ready tally (a mapping or Series of counts), or `data` plus the
    `value` column to count.
    """
    if tally is None:
        if data is None or value is None:
            raise ValueError("pass a tally, or data and the value column to count")
        counts = data[value].astype(str).value_counts(sort=False)
    else:
        counts = pd.Series(tally, dtype=float)
        counts.index = counts.index.astype(str)
    return counts.sort_values(ascending=False, kind="stable")


def tally_slices(
    counts: pd.Series,
    *,
    top: int,
    min_share: float = 0.0,
    explicit: Mapping[str, str] | None = None,
    colors: ConceptColors | None = None,
    theme: Theme | None = None,
) -> pd.DataFrame:
    """The slices to draw: name, count, color, largest first, "Others" last.

    * Up to `top` categories without explicit colors keep their own slice and
      concept color, if their share of the total is at least `min_share`.
    * Categories in `explicit` always keep their slice, in their given color.
    * Everything else folds into "Others (n)". A single leftover category keeps
      its own name rather than becoming "Others (1)".
    """
    active = current_theme(theme)
    explicit = dict(explicit or {})
    total = float(counts.sum()) or 1.0
    candidates = [
        name
        for name in counts.index
        if name not in explicit and counts[name] / total >= min_share
    ][:top]
    concept_colors = current_concept_colors(colors) or assign_concept_colors(
        candidates,
        theme=active,
    )
    kept = [name for name in counts.index if name in explicit or name in candidates]
    leftover = [name for name in counts.index if name not in kept]
    if len(leftover) == 1:
        kept.append(leftover[0])  # drawn in the "others" gray, under its own name
        leftover = []

    rows = [
        {
            "name": name,
            "count": counts[name],
            "color": explicit.get(name)
            or (
                concept_colors.color_of(name)
                if name in candidates
                else active.data.others
            ),
        }
        for name in kept
    ]
    if leftover:
        rows.append(
            {
                "name": tr("Others ({count})", count=len(leftover)),
                "count": float(counts[leftover].sum()),
                "color": active.data.others,
            },
        )
    return pd.DataFrame(rows, columns=["name", "count", "color"])


# ---------------------------------------------------------------- the stripe


def stripe_segments(slices: pd.DataFrame) -> pd.DataFrame:
    """Each slice's span along a 0..1 stripe: slices plus share, x0, x1, middle."""
    total = float(slices["count"].sum()) or 1.0
    shares = slices["count"].astype(float) / total
    ends = shares.cumsum()
    return slices.assign(
        share=shares.to_numpy(),
        x0=(ends - shares).to_numpy(),
        x1=ends.to_numpy(),
        middle=(ends - shares / 2).to_numpy(),
    )


def stripe_label(
    name: str,
    share: float,
    *,
    min_label_share: float = 0.05,
    min_name_share: float = 0.15,
) -> str:
    """What fits on a segment: name and percent, just the percent, or nothing."""
    percent = f"{share:.0%}"
    if share >= min_name_share:
        return f"{name} {percent}"
    if share >= min_label_share:
        return percent
    return ""


# Rounding at the stripe's two outer ends, matching the rank chart's bars.
STRIPE_CORNER_RADIUS = 4
# Shared by every stripe segment, so a figure in barmode="group" never moves
# them sideways (bars in one offset group share a position).
_STRIPE_OFFSET_GROUP = "tally-stripe"


# How far the two halves of a lone segment overlap (as a share of the
# stripe), so anti-aliasing can't leave a faint seam where they meet.
HALF_OVERLAP = 0.002


def stripe_bar_spans(segments: pd.DataFrame) -> list[dict[str, Any]]:
    """How to draw each segment as a horizontal bar: base, signed length,
    whether its far end is rounded, and whether it gets a separating border.

    Plotly rounds the end of a bar farthest from its base. The last segment
    runs rightward from its left edge, so its right end (the stripe's right
    end) is rounded. The first runs *leftward* from its right edge, so its
    left end is. A single segment is split at its middle into two halves
    running outward, so both ends round; the halves overlap slightly and
    have no border between them, so they read as one bar. Middle segments
    stay square.
    """
    spans: list[dict[str, Any]] = []
    last = len(segments) - 1
    for position, segment in enumerate(segments.itertuples(index=False)):
        if last == 0:  # one segment: two halves running outward from the middle
            # Each half starts a sliver past the middle, so they overlap.
            pieces = [
                (
                    segment.middle + HALF_OVERLAP,
                    segment.x0 - segment.middle - HALF_OVERLAP,
                    True,
                ),
                (
                    segment.middle - HALF_OVERLAP,
                    segment.x1 - segment.middle + HALF_OVERLAP,
                    True,
                ),
            ]
        elif position == 0:  # leftward from its right edge: rounds the left end
            pieces = [(segment.x1, segment.x0 - segment.x1, True)]
        else:  # rightward from its left edge: rounds the right end if last
            pieces = [(segment.x0, segment.x1 - segment.x0, position == last)]
        spans.extend(
            dict(
                segment=position,
                base=base,
                length=length,
                rounded=rounded,
                # Borders separate *different* segments; between two halves
                # of one, a border would split it visibly in two.
                bordered=last > 0,
            )
            for base, length, rounded in pieces
        )
    return spans


def add_tally_stripe(
    figure: go.Figure,
    slices: pd.DataFrame,
    *,
    theme: Theme,
    label_size: int = 11,
    min_label_share: float = 0.05,
    min_name_share: float = 0.15,
    corner_radius: int = STRIPE_CORNER_RADIUS,
    unit: str | None = None,
    row: int | None = None,
    col: int | None = None,
) -> None:
    """Draw slices as one 100%-stacked stripe on the given (or only) subplot.

    unit names what's counted in hover, once ("nato: 1,234 occurrences
    (40.0%)"), where the counts aren't the obvious rows or documents.

    Segments are bars with explicit starting positions (`base`), which plotly
    never stacks, sharing one offset group, which "group" mode never shifts;
    so a timeline's barmode can't rearrange them. The stripe's two outer ends
    are rounded (see stripe_bar_spans). Each segment has hover; labels show
    what fits (see stripe_label), colored for contrast.
    """
    segments = stripe_segments(slices)
    placement = {} if row is None else {"row": row, "col": col or 1}
    for span in stripe_bar_spans(segments):
        segment = segments.iloc[span["segment"]]
        figure.add_trace(
            go.Bar(
                x=[span["length"]],
                base=[span["base"]],
                y=[0.5],
                width=[1.0],  # the stripe row's full height (its y runs 0..1)
                orientation="h",
                offsetgroup=_STRIPE_OFFSET_GROUP,
                marker={
                    "color": segment["color"],
                    "cornerradius": corner_radius if span["rounded"] else 0,
                    # A hairline in the page color separates adjacent segments.
                    "line": {
                        "color": theme.app.background,
                        "width": 1 if span["bordered"] else 0,
                    },
                },
                name=str(segment["name"]),
                customdata=[[segment["name"], segment["count"], segment["share"]]],
                hovertemplate=(
                    "%{customdata[0]}: %{customdata[1]:,.0f}"
                    + (f" {unit}" if unit else "")
                    + " (%{customdata[2]:.1%})<extra></extra>"
                ),
                showlegend=False,
            ),
            **placement,
        )
    labels = [
        stripe_label(
            name,
            share,
            min_label_share=min_label_share,
            min_name_share=min_name_share,
        )
        for name, share in zip(segments["name"], segments["share"], strict=True)
    ]
    figure.add_trace(
        go.Scatter(
            x=segments["middle"],
            y=[0.5] * len(segments),
            mode="text",
            text=labels,
            textfont={
                "size": label_size,
                "color": [theme.readable_text_on(color) for color in segments["color"]],
            },
            hoverinfo="skip",
            showlegend=False,
            cliponaxis=False,
        ),
        **placement,
    )
    hidden_axis = {
        "range": [0, 1],
        "fixedrange": True,
        "showgrid": False,
        "zeroline": False,
        "showticklabels": False,
        "showline": False,
        "ticks": "",
        "title": None,
    }
    figure.update_xaxes(hidden_axis, **placement)
    figure.update_yaxes(hidden_axis, **placement)


# --------------------------------------------------------------------- charts


def TallyPie(
    tally: Mapping[str, float] | pd.Series | None = None,
    *,
    data: pd.DataFrame | None = None,
    value: str | None = None,
    top: int | None = None,
    min_share: float = 0.001,
    min_categories: int = 2,
    hole: float = 0.5,
    show_legend: bool = False,
    label_size: int = 11,
    interactive: bool = True,
    colors: ConceptColors | None = None,
    **style: Unpack[StyleKwargs],
) -> go.Figure:
    """A donut of counts per category: from a tally (mapping or Series), or
    from `data` and the `value` column to count.

    * top (default: the palette size) categories keep their own slice and
      color; the rest, and slices under min_share of the total, fold into
      "Others (n)". Use `c` for explicit colors, e.g.
      `c=theme.polarity_colors("Disagree", "Neutral", "Agree")`; those
      categories are never folded.
    * With fewer than min_categories categories (default 2: a single 100%
      slice says little), returns an empty figure, which WebGraph shows as an
      empty state.
    * hole=0 draws a full pie.
    * Slice labels are colored for contrast with their slice, and hidden when
      they won't fit at a readable size.
    * Hover and clicks are on; interactive=False makes it a static image,
      which is cheaper when a page shows many small donuts.

    Defaults to 120 x 120 pixels with no margins. Click data: the slice label.

    Arguments: tally: counts per category (a mapping or Series), instead of `data`;
    value: with `data`, the column whose values are counted; min_share: slices smaller
    than this share of the total fold into "Others"; min_categories: with fewer
    categories than this, an empty figure (a single 100% slice says little); hole: the
    donut's hole, as a fraction of its radius (0: a full pie).
    """
    theme = current_theme(style.get("theme"))
    style = {"h": 120, "w": 120, **style}
    counts = tally_counts(tally, data, value)
    counts = counts[counts > 0]
    if len(counts) < max(min_categories, 1):
        return apply_style(go.Figure(), style)  # WebGraph shows an empty state

    explicit = dict(style["c"]) if isinstance(style.get("c"), Mapping) else {}
    slices = tally_slices(
        counts,
        top=len(theme.data.categorical) if top is None else top,
        min_share=min_share,
        explicit=explicit,
        colors=colors,
        theme=theme,
    )
    figure = go.Figure(
        go.Pie(
            labels=slices["name"],
            values=slices["count"],
            hole=hole,
            sort=False,  # largest first, "Others" last, as tally_slices ordered
            direction="clockwise",
            marker={"colors": slices["color"].tolist()},
            textposition="inside",
            textinfo="percent+label",
            insidetextfont={
                "color": [theme.readable_text_on(color) for color in slices["color"]],
                "size": label_size,
            },
            hovertemplate="%{label}: %{value:,} (%{percent})<extra></extra>",
            showlegend=show_legend,
        ),
    )
    # Hide labels that would need to shrink below 8px to fit their slice.
    figure.update_layout(uniformtext={"minsize": 8, "mode": "hide"})
    set_interactive(figure, interactive)
    title_space = 30 if style.get("title") else 0
    style = with_automatic_margin(style, {"l": 0, "r": 0, "t": title_space, "b": 0})
    return apply_style(figure, style)


def TallyBar(
    tally: Mapping[str, float] | pd.Series | None = None,
    *,
    data: pd.DataFrame | None = None,
    value: str | None = None,
    top: int | None = None,
    min_share: float = 0.001,
    min_categories: int = 2,
    label_size: int = 11,
    min_label_share: float = 0.05,
    min_name_share: float = 0.15,
    interactive: bool = True,
    colors: ConceptColors | None = None,
    **style: Unpack[StyleKwargs],
) -> go.Figure:
    """One 100%-stacked stripe of counts per category; TallyPie's slices, laid
    out as lengths, which are easier to compare than a donut's angles.

    Grouping and colors follow TallyPie (top, min_share, `c`, Others). Segments
    show "name percent" when at least min_name_share wide, just the percent
    when at least min_label_share, else nothing (hover always works).

    Defaults to 36 pixels tall with no margins, filling the available width.

    Arguments: tally: counts per category (a mapping or Series), instead of `data`;
    value: with `data`, the column whose values are counted; min_share: segments smaller
    than this share of the total fold into "Others"; min_categories: with fewer
    categories than this, an empty figure; min_label_share: a segment at least this wide
    shows its percent; min_name_share: a segment at least this wide shows its name and
    percent.
    """
    theme = current_theme(style.get("theme"))
    style = {"h": 36, **style}
    counts = tally_counts(tally, data, value)
    counts = counts[counts > 0]
    if len(counts) < max(min_categories, 1):
        return apply_style(go.Figure(), style)  # WebGraph shows an empty state

    explicit = dict(style["c"]) if isinstance(style.get("c"), Mapping) else {}
    slices = tally_slices(
        counts,
        top=len(theme.data.categorical) if top is None else top,
        min_share=min_share,
        explicit=explicit,
        colors=colors,
        theme=theme,
    )
    figure = go.Figure()
    add_tally_stripe(
        figure,
        slices,
        theme=theme,
        label_size=label_size,
        min_label_share=min_label_share,
        min_name_share=min_name_share,
    )
    figure.update_layout(showlegend=False, dragmode=False, hovermode="closest")
    set_interactive(figure, interactive)
    title_space = 30 if style.get("title") else 0
    style = with_automatic_margin(style, {"l": 0, "r": 0, "t": title_space, "b": 0})
    return apply_style(figure, style)
