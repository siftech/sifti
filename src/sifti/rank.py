"""Rankings: the top-n of anything, as horizontal bars.

* mode="top": the largest values, longest bar first.
* mode="both": the strongest positive *and* strongest negative values, bars as
  magnitudes, colored blue (positive) and red (negative), with hover showing the
  signed value.

RegardRank applies this to a regard summary: e.g. the most advocated versus the
most opposed concepts.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any, Literal, Unpack

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from .basic import SIGNIFICANCE_COLUMN_SPACE, draw_significance, truncate_label
from .clicks import (
    ClickPayload,
    side_payloads,
    single_payload,
    with_payloads,
)
from .colors import (
    ConceptColors,
    assign_concept_colors,
    current_concept_colors,
    explicit_colors,
)
from .findings import Finding, attach_findings, log_odds_findings
from .glyphs import gathered
from .i18n import tr
from .significance import Mark
from .stats import log_odds_ratios, significance_stars
from .style import (
    StyleKwargs,
    apply_style,
    extend_automatic_margin,
    fit_rows,
)
from .theme import current_theme, mix

# How far bar fills are blended toward the page background. At 0.55, text
# in the app's own color stays at >= 4.5:1 contrast over every data color, on
# light and dark pages alike, so labels can sit on (and run past) the bars.
BAR_TINT = 0.55

# --------------------------------------------------------------- data helpers


def rank_rows(
    data: pd.DataFrame,
    *,
    category: str,
    value: str,
    top: int | None = 10,
    mode: Literal["top", "both"] = "top",
    positive_threshold: float | None = None,
    negative_threshold: float | None = None,
    nonzero: bool = True,
) -> pd.DataFrame:
    """The rows to show, in display order (top of the chart first).

    * Thresholds keep values >= positive_threshold *or* <= negative_threshold;
      with only one given, only that side's test applies.
    * mode="top": the `top` largest values, descending.
    * mode="both": up to half of `top` from each side (largest positives, then
      the most negative last), lending unused slots to the other side, so a
      chart with few negatives still fills up with positives.
    """
    rows = data[[category, value]].copy()
    rows = rows[rows[value].notna()]
    if nonzero:
        rows = rows[rows[value] != 0]
    if positive_threshold is not None or negative_threshold is not None:
        keep = pd.Series(False, index=rows.index)
        if positive_threshold is not None:
            keep |= rows[value] >= positive_threshold
        if negative_threshold is not None:
            keep |= rows[value] <= negative_threshold
        rows = rows[keep]

    descending = rows.sort_values(value, ascending=False, kind="stable")
    if mode == "top":
        return (descending if top is None else descending.head(top)).reset_index(
            drop=True,
        )

    positives = descending[descending[value] > 0]
    negatives = descending[descending[value] < 0]  # least negative first
    if top is None:
        positive_count, negative_count = len(positives), len(negatives)
    else:
        positive_count = min(len(positives), math.ceil(top / 2))
        negative_count = min(len(negatives), top - positive_count)
        # Give any slots the negatives couldn't fill back to the positives.
        positive_count = min(len(positives), top - negative_count)
    shown = pd.concat(
        [positives.head(positive_count), negatives.tail(negative_count)],
    )
    return shown.reset_index(drop=True)


def ranking_frame(
    data: pd.DataFrame | Mapping[str, float],
    *,
    category: str,
    value: str,
) -> pd.DataFrame:
    """Accept a {category: value} mapping as well as a frame."""
    if isinstance(data, Mapping):
        return pd.DataFrame({category: list(data), value: list(data.values())})
    return data


# --------------------------------------------------------------------- charts


def RankChart(
    data: pd.DataFrame | Mapping[str, float],
    *,
    category: str = "name",
    value: str = "value",
    top: int | None = 10,
    mode: Literal["top", "both"] = "top",
    positive_threshold: float | None = None,
    negative_threshold: float | None = None,
    nonzero: bool = True,
    scale: float = 1.0,
    color: str | None = None,
    percent: bool = False,
    value_range: tuple[float, float] | None = None,
    labels_inside: bool = True,
    label_size: int = 14,
    bold_labels: bool = False,
    outline: bool = True,
    labels: Mapping[str, str] | None = None,
    hover_text: Mapping[str, str] | None = None,
    side_colors: tuple[str, str] | None = None,
    side_labels: tuple[str, str] | None = None,
    bar_height: int = 17,
    base_height: int = 0,
    findings: list[Finding] | None = None,
    marks: Mapping[str, Mark] | None = None,
    max_label_chars: int | None = None,
    colors: ConceptColors | None = None,
    click_payload: ClickPayload | None = None,
    sign_payloads: tuple[Any, Any] | None = None,
    **style: Unpack[StyleKwargs],
) -> go.Figure:
    """Horizontal bars ranking `value` per `category`.

    * `data` may be a frame or a {category: value} mapping.
    * scale multiplies values first (e.g. -1 to flip a scale, 100 for percents).
    * Colors: in mode="both", red/blue by sign, unless side_colors gives the
      (negative side, positive side) colors, e.g. when the sign means "which
      corpus" rather than regard. side_labels adds a legend naming the sides.
      Otherwise by the `color` column (concept colors, or c={value: color}
      by name, like plotly's color_discrete_map), else a single color `c`,
      else the app's marks color.
    * labels maps categories to display text (e.g. with significance stars);
      hover_text adds a line of hover detail per category.
    * findings are recorded on the figure (LogOddsChart passes its own).
    * marks={category: Mark} draws sifti's significance dots (undirected:
      the bar's side already shows direction) in a column just left of the
      plot, the same distance from every bar.
    * max_label_chars shortens the drawn labels; hover keeps the full text.
    * percent=True formats values as percentages (values are fractions, 0.25).
    * labels_inside=True left-aligns each label at the start of its bar, over
      the bar and past its end as needed, which saves width in narrow layouts.
      Bars are tinted toward the page background (BAR_TINT) so labels in the
      app's text color stay readable, with a full-color outline unless
      outline=False.
    * Without `h`, each bar gets exactly bar_height pixels, plus margins with
      room for the x-axis labels (and base_height extra pixels, if any).

    sign_payloads=(negative, positive) instead gives each bar the payload
    of its sign (none at zero): a side's payload, for two-sided charts.

    Click data: [category, signed value, hover detail] (detail is None
    without hover_text); click_payload: the app's own data per category, handed back by
    click_payload(click_data).

    Arguments: mode: "top" ranks the largest values, "both" ranks by size with the sign
    as color; positive_threshold: keeps values at least this (with negative_threshold,
    either); negative_threshold: keeps values at most this (with positive_threshold,
    either); nonzero: leaves out zeros; scale: multiplies the values first (-1 flips a
    scale, 100 makes percents); labels_inside: labels start inside their bars, saving
    width in narrow layouts; outline: the bars' full-color outline (they're tinted so
    labels stay readable); hover_text: a line of hover detail per category; category:
    the column naming each bar's category; value: the column of the values ranked.
    """
    theme = current_theme(style.get("theme"))
    frame = ranking_frame(data, category=category, value=value)
    if scale != 1.0:
        frame = frame.assign(**{value: frame[value] * scale})
    columns = [category, value] + ([color] if color else [])
    ranked = rank_rows(
        frame[columns],
        category=category,
        value=value,
        top=top,
        mode=mode,
        positive_threshold=positive_threshold,
        negative_threshold=negative_threshold,
        nonzero=nonzero,
    )
    if ranked.empty:
        return apply_style(go.Figure(), style)  # WebGraph shows an empty state
    if color:
        ranked = ranked.merge(
            frame[[category, color]].drop_duplicates(category),
            on=category,
            how="left",
        )

    keys = ranked[category].astype(str).tolist()
    display_labels = [
        truncate_label((labels or {}).get(key, key), max_label_chars) for key in keys
    ]
    signed = ranked[value].astype(float).tolist()
    lengths = [abs(number) for number in signed] if mode == "both" else signed
    if mode == "both":
        negative_color, positive_color = side_colors or (
            theme.data.negative,
            theme.data.positive,
        )
        bar_colors = [
            positive_color if number > 0 else negative_color for number in signed
        ]
    elif color:
        series = ranked[color].astype(str)
        # Colors named in `c` come first; concept colors cover the rest.
        chosen = explicit_colors(style)
        series_colors = current_concept_colors(colors) or assign_concept_colors(
            [name for name in pd.unique(series) if name not in chosen],
            theme=theme,
        )
        bar_colors = [
            chosen.get(name) or series_colors.color_of(name) for name in series
        ]
    else:
        single = style.get("c") if isinstance(style.get("c"), str) else None
        bar_colors = [single or theme.app.marks] * len(keys)

    value_format = ".1%" if percent else ",.3~f"
    details = [(hover_text or {}).get(key, "") for key in keys]
    bar: dict[str, Any] = {
        "x": lengths,
        # Keys (not display labels) position the bars, so two categories whose
        # labels happen to match can't merge into one bar.
        "y": keys,
        "orientation": "h",
        "marker": {
            "color": [
                mix(color, theme.app.background, BAR_TINT) for color in bar_colors
            ],
            "line": {"color": bar_colors, "width": 1 if outline else 0},
        },
        "customdata": with_payloads(
            [
                [key, number, detail]
                for key, number, detail in zip(keys, signed, details, strict=True)
            ],
            keys,
            _payload_per_bar(keys, signed, click_payload, sign_payloads),
        ),
        "hovertemplate": (
            "%{customdata[0]}: %{customdata[1]:"
            + value_format
            + "}"
            + ("<br>%{customdata[2]}" if hover_text else "")
            + "<extra></extra>"
        ),
    }
    figure = go.Figure(go.Bar(**bar, showlegend=False))
    if mode == "both" and side_labels:
        # Legend-only markers naming the two sides (no data of their own).
        sides = zip(side_labels, (negative_color, positive_color), strict=True)
        for side_label, side_color in sides:
            figure.add_trace(
                go.Scatter(
                    x=[None],
                    y=[None],
                    mode="markers",
                    marker={
                        "color": mix(side_color, theme.app.background, BAR_TINT),
                        "line": {"color": side_color, "width": 1 if outline else 0},
                        "size": 10,
                        "symbol": "square",
                    },
                    name=side_label,
                    showlegend=True,
                ),
            )

    if value_range is None:
        low, high = min(0.0, min(lengths)), max(0.0, max(lengths))
        value_range = (low, high if high > low else low + 1)
    figure.update_layout(
        dragmode=False,
        hovermode="closest",
        barcornerradius=4,
        showlegend=bool(mode == "both" and side_labels),
        legend={"orientation": "h", "y": 1.02, "yanchor": "bottom", "x": 0},
        xaxis={
            "range": list(value_range),
            # Plotly picks round steps (1, 2, or 5 times a power of ten); a
            # fixed range / 4 gave ticks like 0.0824 that crowded together.
            "nticks": 5,
            # "~" drops trailing zeros, so 5% stays "5%" but 0.5% isn't
            # rounded up to a misleading "1%".
            "tickformat": ".2~%" if percent else None,
            "zeroline": True,
            "zerolinecolor": theme.app.border,
            "title": None,
        },
        yaxis={
            "categoryorder": "array",
            "categoryarray": list(reversed(keys)),  # plotly draws bottom-up
            "tickmode": "array",
            "tickvals": keys,
            "ticktext": [
                f"<b>{label}</b>" if bold_labels else label for label in display_labels
            ],
            # "inside" starts each label at the left edge of the plot, over its
            # bar; tick labels draw above the bars, so they overlap cleanly.
            "ticklabelposition": "inside" if labels_inside else "outside",
            # Never hide the first or last label for touching the plot's edge
            # (plotly's default for inside labels, which hid them in short rows).
            "ticklabeloverflow": "allow",
            "tickfont": {"size": label_size, "color": theme.app.text},
            "title": None,
        },
    )
    style = fit_rows(
        style,
        len(keys),
        bar_height,
        extra=base_height,
        legend_on_top=bool(mode == "both" and side_labels),
    )
    drawn = False
    with gathered(figure):
        for key in keys:
            mark = (marks or {}).get(key)
            if mark is not None:
                # In a column just left of the plot, the same distance from every
                # bar, however long its label.
                drawn |= draw_significance(
                    figure,
                    mark,
                    x=0,
                    y=key,
                    xref="paper",
                    yref="y",
                    dx=-SIGNIFICANCE_COLUMN_SPACE / 2,
                    show_direction=False,
                    show_untested=False,
                    theme=theme,
                )
    if drawn:
        if labels_inside:
            # Labels start at the plot's edge: widen the margin for the column.
            style = extend_automatic_margin(style, l=SIGNIFICANCE_COLUMN_SPACE)
        else:
            # Invisible ticks push outside labels left, opening the column
            # between the axis and its labels, as on diverging charts.
            figure.update_yaxes(
                ticks="outside",
                ticklen=SIGNIFICANCE_COLUMN_SPACE,
                tickcolor="rgba(0,0,0,0)",
            )
    if findings:
        attach_findings(figure, findings)
    return apply_style(figure, style)


def _payload_per_bar(
    keys: list[str],
    signed: list[float],
    click_payload: ClickPayload | None,
    sign_payloads: tuple[Any, Any] | None,
) -> ClickPayload | None:
    """Each bar's payload: by its category, or by its sign."""
    if sign_payloads is None:
        return click_payload
    if click_payload is not None:
        raise ValueError("give click_payload (per category) or sign_payloads, not both")
    negative, positive = sign_payloads
    by_key = {
        key: positive if number > 0 else negative if number < 0 else None
        for key, number in zip(keys, signed, strict=True)
    }
    return by_key.get


def _pooled_sd(
    summary: pd.DataFrame,
    *,
    axis: str,
    by: str,
    means: pd.DataFrame,
) -> pd.Series:
    """The standard deviation over all a category's mentions, from its rows'
    counts, means, and standard deviations: the variance within each row plus
    the variance between the rows' means (not an average of the rows' sds).
    Missing where a category has a single mention."""
    rows = summary[[by, "n_mentions", axis, f"{axis}_sd"]].copy()
    # Plain floats: mapping a categorical column (terms and concepts are) gives
    # a categorical result, even of numbers, and those can't be subtracted.
    rows["overall"] = rows[by].map(means[axis]).astype(float)
    # A one-mention row has no sd, and contributes nothing within itself.
    rows["within"] = (rows["n_mentions"] - 1) * rows[f"{axis}_sd"].fillna(0) ** 2
    rows["between"] = rows["n_mentions"] * (rows[axis] - rows["overall"]) ** 2
    sums = rows.groupby(by, observed=True, sort=False)[["within", "between"]].sum()
    mentions = means["n_mentions"]
    variance = (sums["within"] + sums["between"]) / (mentions - 1)
    return np.sqrt(variance.where(mentions > 1))


def LogOddsChart(
    data: pd.DataFrame,
    *,
    category: str = "label",
    name: str = "Target",
    reference_name: str = "Reference",
    positive: str = "pos",
    negative: str = "neg",
    reference_positive: str = "ref_pos",
    reference_negative: str = "ref_neg",
    alpha: float | None = 0.01,
    significance: Literal["q", "p"] = "q",
    correction: Literal["haldane", "zeros", "none"] = "haldane",
    label_significance: bool = True,
    significance_display: Literal["plot", "labels"] = "plot",
    top: int | None = 10,
    side_colors: tuple[str, str] | None = None,
    side_labels: tuple[str, str] | None = None,
    show_legend: bool = True,
    colors: ConceptColors | None = None,
    side_payload: Mapping[str, Any] | None = None,
    **options: Any,
) -> go.Figure:
    """Which categories are over-represented in the target versus the reference.

    Each row of `data` holds a category and its 2x2 counts (see sifti.stats).
    Bars show |log odds ratio|, colored by the corpus they lean toward, using
    the two corpus names' concept colors so they match the rest of the screen.

    * alpha keeps rows whose q-value (default; false-discovery-rate adjusted)
      or p-value (significance="p") is at most alpha. None keeps every row.
    * correction="haldane" keeps zero-count rows (often the most one-sided)
      with finite, conservative estimates.
    * label_significance marks significant terms: by default with sifti's
      significance dots in a column just left of the bars (undirected; the
      bar's side shows the direction), or with stars appended to the label
      (significance_display="labels"). Levels follow the same value the rows
      are kept by: q-values, or p-values with significance="p".
    * side_colors=(reference color, target color) sets the two sides' colors
      directly, as on RankChart: (negative side, positive side). Without it,
      they're the corpus names' concept colors.
    * The legend names the sides ("More in BBC", "More in RT"); side_labels
      changes the wording, and show_legend=False hides it (and the room
      reserved for it), e.g. for a page of charts sharing one explanation.

    Other keyword arguments are RankChart's, except those this chart sets
    itself (see _LOG_ODDS_SETS); click_payload passes through. Click data:
    [category, log odds, hover detail], the side shown by the sign (positive:
    the target).

    A domain library counts these from its documents, for any column of
    single values or lists (hashtags).

    side_payload={name: ..., reference_name: ...} gives each bar the payload
    of the side it leans toward (its color), keyed by the names given here;
    click_payload(click_data) hands it back. One or the other with
    click_payload (per term), not both.

    Arguments: category: the column naming each row's category; negative: the column of
    the target's other counts (its rows without the category); reference_positive: the
    column of the reference's counts of the category; reference_negative: the column of
    the reference's other counts; alpha: keeps rows whose q-value (or p-value, with
    significance="p") is at most this; correction: "haldane" adds 0.5 to every cell
    (zero-count rows get finite, conservative estimates), "zeros" only to rows with a
    zero cell, "none" leaves those rows without log odds; label_significance: marks
    significant terms with sifti's significance dots; name: the target's name, in the
    side labels ("More in ...") and as its side's key in side_payload; reference_name:
    the reference's name, in the side labels and as its side's key in side_payload.
    """
    single_payload(options.get("click_payload"), side_payload)
    clashing = sorted(_LOG_ODDS_SETS & set(options))
    if clashing:
        raise TypeError(
            f"LogOddsChart sets {', '.join(clashing)} itself; see its own "
            "arguments (side_colors, side_labels, show_legend, top, ...)",
        )
    theme = current_theme(options.get("theme"))
    scored = log_odds_ratios(
        data,
        positive=positive,
        negative=negative,
        reference_positive=reference_positive,
        reference_negative=reference_negative,
        correction=correction,
        adjust="fdr" if significance == "q" else "none",
    )
    scored = scored[scored["log_odds"].notna()]
    if alpha is not None:
        test_column = "q_value" if significance == "q" else "p_value"
        scored = scored[scored[test_column] <= alpha]

    corpus_colors = current_concept_colors(colors) or assign_concept_colors(
        [name, reference_name],
        theme=theme,
    )
    keys = scored[category].astype(str)
    # Shorten the term, never its stars: RankChart gets finished labels.
    max_label_chars = options.pop("max_label_chars", None)
    basis = "q_value" if significance == "q" else "p_value"
    in_labels = label_significance and significance_display == "labels"
    display = {
        key: (
            f"{truncate_label(key, max_label_chars)} "
            f"{significance_stars(level_value)}".rstrip()
            if in_labels
            else truncate_label(key, max_label_chars)
        )
        for key, level_value in zip(keys, scored[basis], strict=True)
    }
    marks = (
        {
            key: Mark(
                significance_stars(row[basis]),
                p_value=row["p_value"],
                q_value=row["q_value"],
                basis=basis[0],
            )
            for key, row in zip(keys, scored.to_dict("records"), strict=True)
        }
        if label_significance and not in_labels
        else None
    )
    # One short fact per line, for narrow charts: which side, both raw counts
    # (so a term absent from one corpus is plain), then the statistics.
    hover = {
        key: log_odds_hover(
            row,
            name=name,
            reference_name=reference_name,
            positive=positive,
            negative=negative,
            reference_positive=reference_positive,
            reference_negative=reference_negative,
        )
        for key, row in zip(keys, scored.to_dict("records"), strict=True)
    }
    return RankChart(
        scored.assign(**{category: keys}),
        category=category,
        value="log_odds",
        top=top,
        mode="both",
        labels=display,
        hover_text=hover,
        marks=marks,
        side_colors=side_colors
        or (
            corpus_colors.color_of(reference_name),
            corpus_colors.color_of(name),
        ),
        side_labels=(
            (
                side_labels
                or (
                    tr("More in {name}", name=reference_name),
                    tr("More in {name}", name=name),
                )
            )
            if show_legend
            else None  # no legend, and no room reserved for one
        ),
        # Only the terms the chart actually shows, so the listing never links
        # to a chart where its term isn't drawn.
        findings=log_odds_findings(
            _shown_rows(scored.assign(**{category: keys}), category, top),
            category=category,
            name=name,
            reference_name=reference_name,
        ),
        sign_payloads=side_payloads(side_payload, (reference_name, name)),
        **options,
    )


def log_odds_hover(
    row: Mapping[str, Any],
    *,
    name: str,
    reference_name: str,
    positive: str = "pos",
    negative: str = "neg",
    reference_positive: str = "ref_pos",
    reference_negative: str = "ref_neg",
) -> str:
    """A log-odds bar's hover detail, one short line per fact (joined with
    <br> for plotly): the side it leans toward and by how much ("11× the
    odds", the same way round for either side), each corpus's raw count, then
    p and q. A ratio from a zero count is shown as "≈": it exists only thanks
    to the 0.5 correction, so it's an estimate."""
    target_count = int(row[positive])
    target_total = target_count + int(row[negative])
    reference_count = int(row[reference_positive])
    reference_total = reference_count + int(row[reference_negative])
    log_odds = float(row["log_odds"])
    estimated = target_count == 0 or reference_count == 0
    lines = [
        tr("more in {name}", name=name if log_odds > 0 else reference_name),
        tr(
            "{ratio}× the odds",
            ratio=f"{'≈ ' if estimated else ''}{_ratio_text(np.exp(abs(log_odds)))}",
        ),
        tr(
            "{name}: {count} of {total}",
            name=name,
            count=target_count,
            total=target_total,
        ),
        tr(
            "{name}: {count} of {total}",
            name=reference_name,
            count=reference_count,
            total=reference_total,
        ),
        f"p {float(row['p_value']):.2g}",
        f"q {float(row['q_value']):.2g}",
    ]
    return "<br>".join(lines)


def _ratio_text(ratio: float) -> str:
    """Compact: one decimal below 10 ("2.4"), whole numbers above ("175")."""
    return f"{ratio:.1f}" if ratio < 10 else f"{ratio:,.0f}"


# RankChart arguments LogOddsChart sets from its own; passing them through
# **options would collide ("got multiple values for keyword argument").
_LOG_ODDS_SETS = frozenset(
    {
        "category",
        "value",
        "mode",
        "labels",
        "hover_text",
        "findings",
        "marks",
        "sign_payloads",
    },
)


def _shown_rows(scored: pd.DataFrame, category: str, top: int | None) -> pd.DataFrame:
    """The rows a "both"-mode RankChart of log odds will draw (see rank_rows)."""
    shown = rank_rows(scored, category=category, value="log_odds", top=top, mode="both")
    return scored[scored[category].isin(set(shown[category]))]
