"""General-purpose charts for any long-form frame: BarChart and BoxChart.

Unlike RegardPolar, these don't expect a particular standard frame; they take
column names. Theme, concept colors, and the shared style keywords work the same.
Wrap the result with WebGraph to put it on a page.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Literal, Unpack

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from .clicks import ClickPayload, with_payloads
from .colors import (
    OTHERS_LABEL,
    ConceptColors,
    assign_concept_colors,
    current_concept_colors,
    others_label,
)
from .findings import (
    attach_findings,
    attach_omnibus,
    box_findings,
    omnibus_sentence,
)
from .glyphs import add_annotation, add_glyph, gathered
from .i18n import tr
from .significance import (
    COMPARISONS,
    Significance,
    comparison_words,
    significance_marks,
    with_stars,
)
from .stats import category_mean_tests, category_omnibus
from .style import (
    StyleKwargs,
    apply_style,
    with_legend_space,
)
from .theme import current_theme

# --------------------------------------------------------------- data helpers


def pool_small_categories(
    data: pd.DataFrame,
    column: str,
    min_rows: int,
    *,
    label: str | None = None,
) -> pd.DataFrame:
    """Relabel categories with fewer than `min_rows` rows as one pooled category.

    Pooling only happens when at least two categories are small: "pooling" a
    single category would just rename it.
    """
    label = label or others_label()  # in the user's language
    counts = data[column].value_counts()
    small = counts[counts < min_rows].index
    if len(small) < 2:
        return data
    pooled = data.copy()
    is_small = pooled[column].isin(small)
    pooled[column] = pooled[column].astype(str).where(~is_small, label)
    return pooled


def category_order(
    data: pd.DataFrame,
    x: str,
    y: str,
    by: Literal["mean", "median"] | None,
    *,
    last: str | None = OTHERS_LABEL,
) -> list[str]:
    """Categories of `x` in ascending order of `y`'s mean or median.

    `by=None` keeps first-seen order. `last` (the pooled "Others") always goes
    at the end, whatever its value, since it isn't one category.
    """
    if last == OTHERS_LABEL:
        last = others_label()  # the pooled label as drawn
    if by is None:
        ordered = [str(value) for value in pd.unique(data[x])]
    else:
        statistic = (
            data.groupby(x, observed=True)[y]
            .agg(by)
            .sort_values(
                kind="stable",
            )
        )
        ordered = [str(value) for value in statistic.index]
    if last is not None and last in ordered:
        ordered = [value for value in ordered if value != last] + [last]
    return ordered


def truncate_label(text: str, max_chars: int | None) -> str:
    """Shorten a *displayed* label; the category itself is never changed."""
    if max_chars is None or len(text) <= max_chars:
        return text
    return text[:max_chars].rstrip() + "…"


def shortened_ticks(
    categories: Sequence[Any],
    max_label_chars: int | None,
) -> dict[str, Any]:
    """Axis settings that draw each category's label shortened to
    max_label_chars (with "…"); {} when nothing needs shortening. Only the
    drawn label changes: the categories themselves, and hover, keep the full
    text, and two labels that start alike still mark two separate rows."""
    names = [str(category) for category in categories]
    if max_label_chars is None or all(len(name) <= max_label_chars for name in names):
        return {}
    return {
        "tickmode": "array",
        "tickvals": names,
        "ticktext": [truncate_label(name, max_label_chars) for name in names],
    }


def fitted_size(
    category_count: int,
    *,
    per_category: int,
    base: int,
    minimum: int = 50,
) -> int:
    """A length (width or height) that grows with the number of boxes or bars,
    so each keeps its size."""
    return max(base + category_count * per_category, minimum)


# The hidden column carrying click payloads into plotly express charts.
PAYLOAD_COLUMN = "_sifti_click_payload"


def _payload_column(
    data: pd.DataFrame,
    category: str,
    click_payload: ClickPayload | None,
) -> list[str]:
    """Add each row's wrapped click payload (by its `category`) as a hidden
    column of `data`, in place, and name it for custom_data; nothing without
    a click_payload."""
    if click_payload is None:
        return []
    rows = with_payloads([[]] * len(data), data[category], click_payload)
    data[PAYLOAD_COLUMN] = [row[0] for row in rows]
    return [PAYLOAD_COLUMN]


def _series_colors(
    data: pd.DataFrame,
    color: str | None,
    colors: ConceptColors | None,
    style: Mapping[str, Any],
) -> dict[str, Any]:
    """plotly.express color arguments: concept colors per series, else one color."""
    theme = current_theme(style.get("theme"))
    if color is None:
        # One series: `c` if given, else the app's meaning-free marks color.
        single = style.get("c") if isinstance(style.get("c"), str) else None
        return {"color_discrete_sequence": [single or theme.app.marks]}
    series = [str(value) for value in pd.unique(data[color].dropna())]
    series_colors = current_concept_colors(colors) or assign_concept_colors(
        series,
        theme=theme,
    )
    color_map = series_colors.for_plotly(series)
    if isinstance(style.get("c"), Mapping):
        color_map.update(style["c"])  # explicit per-category colors win
    return {"color_discrete_map": color_map}


def _category_axis(
    order: list[str],
    *,
    max_label_chars: int | None,
    bold_labels: bool,
    stars: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """A category axis in `order`, with shortened (and optionally bold) tick text,
    and significance stars after each label (never truncated away)."""
    tick_text = [
        with_stars(truncate_label(value, max_label_chars), (stars or {}).get(value, ""))
        for value in order
    ]
    if bold_labels:
        tick_text = [f"<b>{text}</b>" for text in tick_text]
    return {
        "categoryorder": "array",
        "categoryarray": order,
        "tickmode": "array",
        "tickvals": order,
        "ticktext": tick_text,
    }


# --------------------------------------------------------------------- charts


def BarChart(
    data: pd.DataFrame,
    *,
    x: str,
    y: str,
    color: str | None = None,
    orientation: Literal["v", "h"] = "v",
    barmode: Literal["group", "stack", "relative", "overlay"] = "group",
    x_title: str | None = None,
    y_title: str | None = None,
    bargap: float | None = None,
    bargroupgap: float | None = None,
    legend_title: str | None = None,
    max_label_chars: int | None = None,
    colors: ConceptColors | None = None,
    plotly_options: Mapping[str, Any] | None = None,
    click_payload: ClickPayload | None = None,
    **style: Unpack[StyleKwargs],
) -> go.Figure:
    """Bars of `y` per `x`, one series per `color` value.

    Axis titles are hidden unless given (x_title/y_title). `plotly_options` is
    passed straight to plotly.express.bar for anything not covered here.
    max_label_chars shortens the category labels (x, or y when horizontal);
    hover keeps the full text.

    Click data: [x, color] (color omitted when there's no color column);
    click_payload: the app's own data per category, handed back by
    click_payload(click_data).

    Arguments: orientation: "v" (upright bars) or "h" (sideways, for long labels);
    barmode: how series share a category: "group" (side by side), "stack", "relative"
    (stacked, negatives below zero), or "overlay"; bargap: the gap between categories,
    as a fraction of a bar's width (Plotly's); bargroupgap: the gap between bars within
    a group (Plotly's).
    """
    data = data.copy()
    if color is not None:
        data[color] = data[color].astype(str)  # categories, even if numeric
    custom_columns = [x] if color is None else [x, color]
    custom_columns += _payload_column(data, x, click_payload)
    figure = px.bar(
        data,
        x=x,
        y=y,
        color=color,
        orientation=orientation,
        barmode=barmode,
        custom_data=custom_columns,
        **_series_colors(data, color, colors, style),
        **(plotly_options or {}),
    )
    figure.update_layout(
        xaxis_title=x_title,
        yaxis_title=y_title,
        bargap=bargap,
        bargroupgap=bargroupgap,
        showlegend=color is not None,
        # px titles the legend with the raw column name; hidden unless given.
        legend={"title": {"text": legend_title or ""}},
    )
    category = x if orientation == "v" else y
    ticks = shortened_ticks(pd.unique(data[category].astype(str)), max_label_chars)
    if ticks:
        if orientation == "v":
            figure.update_xaxes(**ticks)
        else:
            figure.update_yaxes(**ticks)
    return apply_style(figure, with_legend_space(style, color is not None))


def ols_line(
    x: Sequence[Any] | np.ndarray,
    y: Sequence[Any] | np.ndarray,
) -> tuple[list[Any], list[float]] | None:
    """A least-squares line through the points, as its two ends: ([x0, x1],
    [y0, y1]) at the smallest and largest x. Dates work (fitted on their
    timestamps). None without two distinct x values to fit, or for x that
    isn't numbers or dates."""
    xs = pd.Series(list(x))
    ys = pd.to_numeric(pd.Series(list(y)), errors="coerce")
    dated = (
        pd.api.types.is_datetime64_any_dtype(xs)
        or xs.map(
            lambda value: isinstance(value, (pd.Timestamp, np.datetime64)),
        ).all()
    )
    if dated:
        # Nanoseconds explicitly: pandas may pick microseconds, and the ends
        # are rebuilt from nanoseconds below.
        moments = pd.to_datetime(xs, utc=True, errors="coerce")
        moments = moments.astype("datetime64[ns, UTC]")
        numbers = moments.astype("int64").where(moments.notna())
    else:
        numbers = pd.to_numeric(xs, errors="coerce")
    usable = numbers.notna() & ys.notna()
    numbers, ys = numbers[usable].astype(float), ys[usable].astype(float)
    if numbers.nunique() < 2:
        return None  # a vertical line, or nothing: no fit
    # Fit relative to the smallest x: timestamps (~1.7e18 ns) would otherwise
    # swamp the line's precision.
    origin = numbers.min()
    slope, intercept = np.polyfit(numbers - origin, ys, 1)
    ends = [origin, numbers.max()]
    heights = [float(slope * (end - origin) + intercept) for end in ends]
    if dated:
        return [pd.Timestamp(int(end), tz="UTC") for end in ends], heights
    return [float(end) for end in ends], heights


def ScatterChart(
    data: pd.DataFrame | Mapping[str, Any],
    *,
    x: str,
    y: str,
    color: str | None = None,
    trendline: bool | str | None = None,
    mode: str | None = None,
    facet_col: str | None = None,
    x_title: str | None = None,
    y_title: str | None = None,
    legend_title: str | None = None,
    colors: ConceptColors | None = None,
    plotly_options: Mapping[str, Any] | None = None,
    click_payload: ClickPayload | None = None,
    **style: Unpack[StyleKwargs],
) -> go.Figure:
    """Points of `y` against `x`, one series per `color` value, optionally in
    facet columns.

    trendline=True or "ols": a least-squares line per drawn series (per
    color, per facet), in its color, computed by sifti, so it needs no
    statsmodels; other values ("lowess", ...) go to plotly, which needs
    statsmodels for them. mode changes the points' traces only
    ("lines+markers"), never the trendlines. Axis titles are hidden unless
    given. `graph=True` (or WebGraph options) wraps the figure for Dash, with
    title, h, w, and margin as on every chart.

    Click data: [x, y, color] (color omitted without a color column);
    click_payload: the app's own data per color series.

    Arguments: trendline: True or "ols" for a least-squares line per drawn series, in
    its color; mode: the points' traces' mode ("markers", "lines+markers"), never the
    trendlines'; facet_col: a column splitting the points into side-by-side panels, one
    per value.
    """
    frame = data.copy() if isinstance(data, pd.DataFrame) else pd.DataFrame(data)
    if color is not None:
        frame[color] = frame[color].astype(str)  # series, even if numeric
    custom_columns = [x, y] if color is None else [x, y, color]
    if color is not None:
        custom_columns += _payload_column(frame, color, click_payload)
    own_fit = trendline is True or trendline == "ols"
    figure = px.scatter(
        frame,
        x=x,
        y=y,
        color=color,
        facet_col=facet_col,
        trendline=None if own_fit else (trendline or None),
        custom_data=custom_columns,
        **_series_colors(frame, color, colors, style),
        **(plotly_options or {}),
    )
    points = list(figure.data)
    if mode:
        figure.update_traces(mode=mode, selector={"mode": "markers"})
    if own_fit:
        for trace in points:
            line = ols_line(trace.x, trace.y)
            if line is None:
                continue
            figure.add_trace(
                go.Scatter(
                    x=line[0],
                    y=line[1],
                    mode="lines",
                    line={"color": trace.marker.color, "width": 1.5},
                    xaxis=trace.xaxis,
                    yaxis=trace.yaxis,
                    name=f"{trace.name} trend" if trace.name else "trend",
                    showlegend=False,
                    hoverinfo="skip",  # the points carry the data
                ),
            )
    figure.update_layout(
        xaxis_title=x_title,
        yaxis_title=y_title,
        showlegend=color is not None,
        # px titles the legend with the raw column name; hidden unless given.
        legend={"title": {"text": legend_title or ""}},
    )
    return apply_style(figure, with_legend_space(style, color is not None))


def BoxChart(
    data: pd.DataFrame,
    *,
    x: str,
    y: str,
    color: str | None = None,
    order_by: Literal["mean", "median"] | None = "mean",
    others_below: int | None = None,
    max_label_chars: int | None = None,
    bold_labels: bool = False,
    show_mean: Literal["sd", "mean"] | None = "sd",
    show_points: Literal["all", "outliers"] | None = None,
    notched: bool = False,
    zeroline: bool = False,
    y_range: tuple[float, float] | None = None,
    x_title: str | None = None,
    y_title: str | None = None,
    width_per_box: int = 20,
    base_width: int = 45,
    legend_title: str | None = None,
    significance: Significance = None,
    baseline: str | None = None,
    test: Literal["t", "rank"] = "t",
    stars_by: Literal["q", "p"] = "q",
    significance_display: Literal["plot", "labels"] = "plot",
    show_direction: bool = True,
    show_untested: bool = True,
    measure: str | None = None,
    colors: ConceptColors | None = None,
    click_payload: ClickPayload | None = None,
    **style: Unpack[StyleKwargs],
) -> go.Figure:
    """Distribution of `y` per `x` category, as box plots.

    * order_by sorts categories by ascending mean or median of `y` (None keeps
      first-seen order); a pooled "Others" always comes last.
    * others_below pools categories with fewer rows than this into "Others"
      (when at least two are that small).
    * max_label_chars shortens only the displayed labels; hover shows the full
      category, and distinct categories never merge.
    * show_mean="sd" marks the mean and +/- one standard deviation in each box.
    * Without `w`, the width grows with the number of boxes (width_per_box
      each, plus base_width), so wide charts scroll rather than squash.
    * significance marks categories that differ from: "zero" (mean vs. 0),
      "rest" (all other categories), "baseline" (the `baseline` category); or
      pass your own frame or {category: p-value}. test="t" uses t-tests,
      "rank" Wilcoxon / Mann-Whitney. A pooled "Others" gets no mark.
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
    * With a built-in comparison, the significant results are also recorded
      as findings (see sifti.findings), phrased with `measure` (default:
      the y column's name).
      See sifti.significance and sifti.stats.

    Click data: [x, color] (color omitted when there's no color column);
    click_payload: the app's own data per category, handed back by
    click_payload(click_data).

    Arguments: order_by: "mean" or "median" sorts categories ascending by it (None:
    first-seen order); others_below: pools categories with fewer rows than this into
    "Others" (when at least two are that small); show_mean: "sd" marks the mean and one
    standard deviation either side, "mean" the mean alone; show_points: "all" draws
    every point beside its box, "outliers" only those (None: none); notched: notches
    each box at its median's confidence interval; zeroline: draws the value axis's zero
    line; y_range: the value axis's range, (low, high); width_per_box: without `w`, each
    box's share of the width, in pixels; base_width: without `w`, the width before the
    boxes, in pixels; measure: what the values measure, for the findings' sentences
    (default: the y column's name).
    """
    theme = current_theme(style.get("theme"))
    prepared = data.copy()
    prepared[x] = prepared[x].astype(str)
    if others_below is not None:
        prepared = pool_small_categories(prepared, x, others_below)
    if color is not None:
        prepared[color] = prepared[color].astype(str)

    order = category_order(prepared, x, y, order_by)
    marks = significance_marks(
        significance,
        run_tests=lambda compare, base: category_mean_tests(
            prepared,
            category=x,
            value=y,
            compare=compare,
            baseline=base,
            test=test,
        ),
        baseline=baseline,
        stars_by=stars_by,
        untested={others_label(): tr("pooled categories aren't tested")},
    )
    box_count = len(order) * (prepared[color].nunique() if color else 1)
    if "w" not in style:
        style = {
            **style,
            "w": fitted_size(box_count, per_category=width_per_box, base=base_width),
        }

    custom_columns = [x] if color is None else [x, color]
    custom_columns += _payload_column(prepared, x, click_payload)
    figure = px.box(
        prepared,
        x=x,
        y=y,
        color=color,
        notched=notched,
        points=show_points or False,
        custom_data=custom_columns,
        **_series_colors(prepared, color, colors, style),
    )
    figure.update_traces(boxmean=show_mean or False, line_width=1.5)
    y_axis: dict[str, Any] = {}
    if y_range is not None:
        y_axis["range"] = list(y_range)
    if zeroline:
        y_axis.update(zeroline=True, zerolinecolor=theme.app.border, zerolinewidth=1)
    figure.update_layout(
        xaxis={
            **_category_axis(
                order,
                max_label_chars=max_label_chars,
                bold_labels=bold_labels,
                stars=(
                    {name: mark.stars for name, mark in marks.items()}
                    if significance_display == "labels"
                    else None
                ),
            ),
            "title": x_title,
        },
        yaxis={**y_axis, "title": y_title},
        showlegend=color is not None,
        legend={"title": {"text": legend_title or ""}},
    )
    if isinstance(significance, str) and significance in COMPARISONS:
        measure_words = measure or y.replace("_", " ")
        attach_findings(
            figure,
            box_findings(
                marks,
                measure=measure_words,
                comparison=comparison_words(significance, baseline) or "",
                compare=significance,
                test=test,
            ),
        )
        # Across all the groups at once (three or more; pooled Others aside).
        overall = category_omnibus(
            prepared[prepared[x] != others_label()],
            category=x,
            value=y,
            test=test,
        )
        if overall is not None:
            attach_omnibus(
                figure,
                overall,
                statement=omnibus_sentence(
                    overall,
                    differ=tr(
                        "The groups differ overall in {measure}",
                        measure=measure_words,
                    ),
                    same=tr(
                        "No overall difference in {measure} between the groups",
                        measure=measure_words,
                    ),
                ),
                measure=measure_words,
            )
    if significance_display == "plot":
        drawn = _mark_categories(
            figure,
            order,
            marks,
            theme=theme,
            show_direction=show_direction,
            show_untested=show_untested,
            compared_with=comparison_words(significance, baseline),
        )
        if drawn:
            # Invisible ticks push the labels down (plotly sets labels off the
            # axis by the tick length), opening a row for the marks right above
            # each label, whichever way the labels are rotated.
            figure.update_xaxes(
                ticks="outside",
                ticklen=SIGNIFICANCE_ROW_SPACE,
                tickcolor="rgba(0,0,0,0)",
            )
    return apply_style(figure, with_legend_space(style, color is not None))


# The row (under a box plot's axis) or column (beside a diverging or delta
# chart's labels) opened between an axis and its labels for significance
# glyphs: a glyph's size with a little air.
SIGNIFICANCE_ROW_SPACE = 16
SIGNIFICANCE_COLUMN_SPACE = 18
PLACEHOLDER_SIZE = 11


def _mark_categories(
    figure: go.Figure,
    order: list[str],
    marks: Mapping[str, Any],
    *,
    theme: Any,
    show_direction: bool,
    show_untested: bool,
    compared_with: str | None,
) -> bool:
    """Mark each category just below the plot, above its label; True if any
    mark was drawn."""
    drawn = False
    with gathered(figure):
        for name in order:
            mark = marks.get(name)
            if mark is None:
                continue
            drawn |= draw_significance(
                figure,
                mark,
                x=name,
                y=0,
                xref="x",
                yref="paper",
                dy=-SIGNIFICANCE_ROW_SPACE / 2,
                show_direction=show_direction,
                show_untested=show_untested,
                compared_with=compared_with,
                theme=theme,
            )
    return drawn


def draw_significance(
    figure: go.Figure,
    mark: Any,
    *,
    x: Any,
    y: Any,
    xref: str,
    yref: str,
    dx: float = 0.0,
    dy: float = 0.0,
    show_direction: bool = True,
    show_untested: bool = True,
    compared_with: str | None = None,
    theme: Any,
    color: str | None = None,
) -> bool:
    """One category's significance at a point, the same way on every chart.

    * Significant: the glyph (see sifti.glyphs), a triangle pointing up
      or down with one to three dots, or the dots alone when the result has
      no direction (or show_direction=False). In the text color unless
      `color` is given (polar charts use each series' color).
    * Not tested (too few values, the baseline, a pooled "Others"): a muted
      "–" or "ref", with the reason on hover, if show_untested.
    * Tested but not significant: nothing.

    (dx, dy) shift it in pixels, dy positive = up. True if anything was drawn.
    """
    if mark.level:
        direction = (
            mark.direction
            if show_direction and mark.direction in ("higher", "lower")
            else None
        )
        add_glyph(
            figure,
            level=mark.level,
            direction=direction,
            x=x,
            y=y,
            xref=xref,
            yref=yref,
            color=color or theme.app.text,
            dx=dx,
            dy=dy,
            hover=mark.hover(compared_with),
        )
        return True
    if show_untested and not mark.tested:
        add_annotation(
            figure,
            x=x,
            y=y,
            xref=xref,
            yref=yref,
            xshift=dx,
            yshift=dy,
            xanchor="center",
            yanchor="middle",
            text=mark.placeholder(),
            showarrow=False,
            font={"size": PLACEHOLDER_SIZE, "color": theme.app.muted_text},
            hovertext=mark.placeholder_hover(),
        )
        return True
    return False
