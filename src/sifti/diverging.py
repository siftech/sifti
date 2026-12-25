"""Diverging bar charts: per category, how much is negative, neutral, positive.

Each category gets one horizontal bar centered on zero: negative to the left,
positive to the right, and neutral split evenly across the middle. Color shows
polarity (red, neutral gray, blue) and position shows the category, so these
charts need no concept colors.

Three entry points share one drawing function:

* DivergingChart: from per-category counts (n_negative, n_neutral, n_positive).
* DivergingSurveyChart: from raw values classified with low/high thresholds,
  e.g. agree/disagree survey responses.
* RegardDivergingChart: from a regard summary, using the stored pole flags so it
  always agrees with them (e.g. opposed/neutral/advocated per concept).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Literal, Unpack

import pandas as pd
import plotly.graph_objects as go

from .basic import SIGNIFICANCE_COLUMN_SPACE, draw_significance, truncate_label
from .clicks import ClickPayload, with_payloads
from .findings import (
    attach_findings,
    attach_omnibus,
    diverging_findings,
    omnibus_sentence,
)
from .glyphs import gathered
from .i18n import tr
from .significance import (
    COMPARISONS,
    Significance,
    comparison_words,
    significance_marks,
    with_stars,
)
from .stats import category_lean_tests, lean_omnibus
from .style import (
    StyleKwargs,
    apply_style,
    fit_rows,
)
from .theme import current_theme

SEGMENTS = ("n_negative", "n_neutral", "n_positive")


# --------------------------------------------------------------- data helpers


def diverging_counts(
    data: pd.DataFrame,
    *,
    category: str,
    value: str,
    low: float,
    high: float,
) -> pd.DataFrame:
    """Count each category's values as negative (<= low), positive (>= high), or
    neutral (strictly between). Returns columns: category, n_negative,
    n_neutral, n_positive (one row per category, in first-seen order).
    """
    if low > high:
        raise ValueError(f"low ({low}) must not exceed high ({high})")
    values = data[value]
    flags = pd.DataFrame(
        {
            category: data[category].astype(str),
            "n_negative": values <= low,
            "n_neutral": (values > low) & (values < high),
            "n_positive": values >= high,
        },
    )
    return flags.groupby(category, sort=False).sum().reset_index()


def balance_order(counts: pd.DataFrame, *, category: str) -> list[str]:
    """Categories by ascending balance (positive share minus negative share).

    Plotly draws the first category at the bottom, so the most negative ends
    up at the bottom and the most positive at the top.
    """
    totals = counts[list(SEGMENTS)].sum(axis="columns").replace(0, 1)
    balance = (counts["n_positive"] - counts["n_negative"]) / totals
    ordered = counts.assign(balance=balance).sort_values("balance", kind="stable")
    return ordered[category].astype(str).tolist()


def diverging_extent(counts: pd.DataFrame, *, as_percent: bool) -> float:
    """The farthest any bar reaches from zero, on either side.

    Each side of a bar is its own pole plus half its own neutral, so this is
    exact rather than combining maxima from different categories.
    """
    if counts.empty:
        return 1.0
    totals = counts[list(SEGMENTS)].sum(axis="columns").replace(0, 1)
    scale = 100 / totals if as_percent else 1
    half_neutral = counts["n_neutral"] / 2
    left = (counts["n_negative"] + half_neutral) * scale
    right = (counts["n_positive"] + half_neutral) * scale
    return float(max(left.max(), right.max()))


# --------------------------------------------------------------------- charts


def DivergingChart(
    counts: pd.DataFrame,
    *,
    category: str,
    segment_labels: tuple[str, str, str] = ("Negative", "Neutral", "Positive"),
    as_percent: bool = True,
    order: Literal["balance"] | Sequence[str] | None = "balance",
    symmetric: bool = False,
    labels: Mapping[str, str] | None = None,
    max_label_chars: int | None = None,
    bold_labels: bool = False,
    show_legend: bool = False,
    bar_thickness: float = 0.3,
    corner_radius: int = 4,
    height_per_bar: int = 16,
    base_height: int = 0,
    x_title: str | None = None,
    significance: Significance = None,
    baseline: str | None = None,
    stars_by: Literal["q", "p"] = "q",
    significance_display: Literal["plot", "labels"] = "plot",
    show_direction: bool = True,
    show_untested: bool = True,
    click_payload: ClickPayload | None = None,
    **style: Unpack[StyleKwargs],
) -> go.Figure:
    """One diverging bar per category from columns n_negative/n_neutral/n_positive.

    * order: "balance" (most negative at the bottom), an explicit list of
      categories (bottom to top), or None for first-seen order.
    * labels maps categories to display text; it never filters categories.
    * symmetric=True centers zero by giving both sides the same range.
    * significance marks categories that lean further toward positive or
      negative than: "zero" (no lean; Wilcoxon signed-rank), "rest" (all other
      categories; Mann-Whitney), "baseline" (the `baseline` category); or pass
      your own frame or {category: p-value}. Each answer or mention scores -1,
      0, or +1, so neutrals count, pulling a row toward the middle (see
      sifti.stats.category_lean_tests). "Higher" means leaning more positive.
      Marks sit between the axis and each category's label
      (significance_display="plot"): sifti's significance glyph, a triangle
      pointing up or down (higher or lower than the comparison) with one to
      three dots for the level (see sifti.glyphs); hover a mark for its
      values. With "labels", stars follow each label instead.
      show_direction=False draws the dots alone. Levels follow FDR q-values
      unless stars_by="p".
      Categories that couldn't be tested show a muted "–" (hover says why:
      too few values, no variation, pooled); the baseline shows "ref".
      show_untested=False leaves them blank.
    * Without `h`, each bar gets exactly height_per_bar pixels, plus margins
      with room for the x-axis labels (and base_height extra pixels, if any).

    Click data: [category, segment label, count, percent];
    click_payload: the app's own data per category, handed back by
    click_payload(click_data).

    Arguments: counts: one row per category, with columns n_negative, n_neutral, and
    n_positive; segment_labels: the three segments' names, (negative, neutral,
    positive); as_percent: bars as percentages of each category's total (else counts);
    symmetric: centers zero by giving both sides the same range; bar_thickness: each
    bar's thickness, as a fraction of its row; corner_radius: the bars' rounded corners,
    in pixels; category: the column naming each row's category.
    """
    theme = current_theme(style.get("theme"))
    if counts.empty:
        return apply_style(go.Figure(), style)  # WebGraph shows an empty state

    counts = counts.assign(**{category: counts[category].astype(str)})
    if order == "balance":
        bottom_to_top = balance_order(counts, category=category)
    elif order is None:
        bottom_to_top = counts[category].tolist()
    else:
        bottom_to_top = [str(value) for value in order]
    style = fit_rows(
        style,
        len(bottom_to_top),
        height_per_bar,
        extra=base_height,
        legend_on_top=show_legend,
    )

    totals = counts[list(SEGMENTS)].sum(axis="columns").replace(0, 1)
    scale = 100 / totals if as_percent else pd.Series(1, index=counts.index)
    negative_label, neutral_label, positive_label = segment_labels
    unit = "%" if as_percent else ""

    def segment(column: str, label: str, color: str, side: float, legend: bool):
        """A bar trace; side is -1 (left), +1 (right), or +/-0.5 (neutral halves)."""
        shown = counts[column] * scale
        return go.Bar(
            y=counts[category],
            x=shown * side,
            name=label,
            orientation="h",
            marker_color=color,
            width=bar_thickness,
            showlegend=show_legend and legend,
            legendgroup=label,
            # Hover shows the real share and count, never a negative value.
            customdata=with_payloads(
                zip(
                    counts[category],
                    [label] * len(counts),
                    counts[column],
                    shown.round(1),
                    strict=True,
                ),
                counts[category],
                click_payload,
            ),
            hovertemplate=(
                "%{customdata[0]}<br>%{customdata[1]}: %{customdata[3]}"
                + unit
                + " (%{customdata[2]})<extra></extra>"
            ),
        )

    # Trace order matters for barmode="relative": each side stacks outward from
    # zero in the order added, so the neutral halves come first.
    figure = go.Figure(
        [
            segment("n_neutral", neutral_label, theme.neutral_fill, -0.5, legend=False),
            segment("n_negative", negative_label, theme.data.negative, -1, legend=True),
            segment("n_neutral", neutral_label, theme.neutral_fill, 0.5, legend=True),
            segment("n_positive", positive_label, theme.data.positive, 1, legend=True),
        ],
    )
    figure.add_vline(x=0, line_width=1, line_color=theme.app.border)

    marks = significance_marks(
        significance,
        run_tests=lambda compare, base: category_lean_tests(
            counts,
            category=category,
            compare=compare,
            baseline=base,
        ),
        baseline=baseline,
        stars_by=stars_by,
    )
    if isinstance(significance, str) and significance in COMPARISONS:
        attach_findings(
            figure,
            diverging_findings(
                marks,
                negative_label=segment_labels[0],
                positive_label=segment_labels[2],
                comparison=_balance_comparison(significance, baseline) or "",
                compare=significance,
            ),
        )
        # Across all the groups at once (three or more).
        overall = lean_omnibus(counts, category=category)
        if overall is not None:
            attach_omnibus(
                figure,
                overall,
                statement=omnibus_sentence(
                    overall,
                    differ=tr("The groups lean differently overall"),
                    same=tr("No overall difference in lean between the groups"),
                ),
                measure="lean",
            )
    in_labels = significance_display == "labels"
    tick_text = [
        with_stars(
            truncate_label((labels or {}).get(value, value), max_label_chars),
            marks[value].stars if in_labels and value in marks else "",
        )
        for value in bottom_to_top
    ]
    if not in_labels:
        compared_with = _balance_comparison(significance, baseline)
        drawn = False
        with gathered(figure):
            for value in bottom_to_top:
                mark = marks.get(value)
                if mark is not None:
                    # Just left of the plot, beside the bar's label.
                    drawn |= draw_significance(
                        figure,
                        mark,
                        x=0,
                        y=value,
                        xref="paper",
                        yref="y",
                        dx=-SIGNIFICANCE_COLUMN_SPACE / 2,
                        show_direction=show_direction,
                        show_untested=show_untested,
                        compared_with=compared_with,
                        theme=theme,
                    )
        if drawn:
            # Invisible ticks push the labels left, opening a column for the
            # marks between the plot and its labels.
            figure.update_yaxes(
                ticks="outside",
                ticklen=SIGNIFICANCE_COLUMN_SPACE,
                tickcolor="rgba(0,0,0,0)",
            )
    if bold_labels:
        tick_text = [f"<b>{text}</b>" for text in tick_text]
    x_axis: dict[str, Any] = {"title": x_title, "ticksuffix": unit}
    if symmetric:
        reach = diverging_extent(counts, as_percent=as_percent)
        x_axis.update(range=[-reach, reach], autorange=False)
    figure.update_layout(
        barmode="relative",
        barcornerradius=corner_radius,
        bargap=0.1,
        showlegend=show_legend,
        xaxis=x_axis,
        yaxis={
            "type": "category",
            "categoryorder": "array",
            "categoryarray": bottom_to_top,
            "tickmode": "array",
            "tickvals": bottom_to_top,
            "ticktext": tick_text,
        },
    )
    return apply_style(figure, style)


def DivergingSurveyChart(
    data: pd.DataFrame,
    *,
    category: str,
    value: str,
    low: float = 1 / 3,
    high: float = 2 / 3,
    order_by: Literal["mean", "balance"] | None = "mean",
    segment_labels: tuple[str, str, str] = ("Negative", "Neutral", "Positive"),
    **options: Any,
) -> go.Figure:
    """Diverging bars from raw values: <= low is negative, >= high positive,
    anything between is neutral. For agree/disagree survey responses scaled to
    0..1, the default thresholds split the scale into thirds.

    order_by="mean" sorts by each category's mean value (lowest at the bottom).
    Other keyword arguments are DivergingChart's (labels, symmetric, h, ...).

    Click data: [category, segment label, count, percent];
    click_payload: the app's own data per category, handed back by
    click_payload(click_data).
    """
    counts = diverging_counts(data, category=category, value=value, low=low, high=high)
    if order_by == "mean":
        means = (
            data.assign(**{category: data[category].astype(str)})
            .groupby(
                category,
                sort=False,
            )[value]
            .mean()
        )
        order: Any = means.sort_values(kind="stable").index.tolist()
    else:
        order = order_by
    return DivergingChart(
        counts,
        category=category,
        segment_labels=segment_labels,
        order=order,
        **options,
    )


def _balance_comparison(significance: Any, baseline: str | None) -> str:
    """How findings and hover name the comparison: for lean tests, "zero"
    means no lean either way, i.e. neutral."""
    if significance == "zero":
        return "neutral"
    return comparison_words(significance, baseline) or ""
