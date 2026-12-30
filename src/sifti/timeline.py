"""Timelines: how often things happen over time, and how a value is distributed
over time.

* TimelineHistogram: counts per time bin, stacked by category, e.g. documents
  per outlet, or documents agreeing / neutral / disagreeing with a claim.
* TimelineDensity: a density map of any numeric value over time.
* RegardTimeline: TimelineDensity for a regard axis, e.g. where opposition and
  advocacy concentrate over time.

Several timelines stacked on one screen should share a time range and bin size,
so their bars and peaks line up: pass the same `time_range` (see
shared_time_range) and `bin` to each.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from typing import Any, Literal, Unpack

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from .cells import holds_lists, missing_cell
from .colors import ConceptColors, assign_concept_colors, current_concept_colors
from .events import add_key_events
from .i18n import format_number, tr
from .polar import NICE_RADII, nice_radius
from .style import (
    DEFAULT_HEIGHT,
    StyleKwargs,
    adopt_graph_size,
    apply_style,
    current_automatic_margin,
    resolve_margin,
    with_automatic_margin,
    with_legend_space,
)
from .tally import add_tally_stripe
from .theme import Theme, as_hex, contrast_ratio, current_theme, with_alpha

TimeBin = Literal["auto", "day", "week", "month"]

# Height of the timeline's date labels, which sit between the timeline and a
# stripe below it; the gap between the two rows has to clear them.
# Plotly sometimes writes date labels on two lines ("Jan 5" over "2026"),
# so this clears two.
DATE_LABEL_SPACE = 34

# --------------------------------------------------------------- data helpers


# Server-side binning. Charts count their data into bins here and send plotly
# only the counts: a fixed, small payload however many rows there are (a 2D
# histogram of ~500k mentions shipped as raw points was ~18 MB of JSON).

# "auto" picks a bin width from the time span: about 30 to 150 bins.
_AUTO_BINS = ((pd.Timedelta(days=120), "day"), (pd.Timedelta(days=3 * 365), "week"))


def time_bin_edges(
    times: pd.Series,
    bin: TimeBin = "auto",
    time_range: list[Any] | None = None,
) -> pd.DatetimeIndex:
    """UTC bin edges covering the times (or time_range): days start at
    midnight, weeks on Monday, months on the 1st. "auto" picks day, week, or
    month from the span, so bars stay visibly wide."""
    stamps = pd.to_datetime(times, utc=True).dropna()
    if time_range is not None:
        start, end = (pd.Timestamp(bound) for bound in time_range)
        start = start.tz_localize("UTC") if start.tzinfo is None else start
        end = end.tz_localize("UTC") if end.tzinfo is None else end
    else:
        start, end = stamps.min(), stamps.max()
    if bin == "auto":
        span = end - start
        bin = next((name for limit, name in _AUTO_BINS if span <= limit), "month")
    if bin == "day":
        first, step, frequency = start.normalize(), pd.Timedelta(days=1), "D"
    elif bin == "week":
        first = (start - pd.Timedelta(days=start.weekday())).normalize()
        step, frequency = pd.Timedelta(days=7), "7D"
    elif bin == "month":
        first, step, frequency = start.normalize().replace(day=1), None, "MS"
    else:
        raise ValueError(f"bin must be one of auto/day/week/month, got {bin!r}")
    beyond = end + (step if step is not None else pd.DateOffset(months=1))
    # Nanoseconds throughout: pandas 3 may store times in other units, and
    # comparing raw integers across units would silently misplace every bin.
    edges = pd.date_range(first, beyond, freq=frequency).as_unit("ns")
    # Keep edges up to the first one past the end, so the last bin holds it.
    past_end = int(np.searchsorted(edges.asi8, end.value, side="right"))
    return edges[: past_end + 1]


def bin_index(times: pd.Series, edges: pd.DatetimeIndex) -> np.ndarray:
    """Each time's bin (0-based), or -1 for times outside the edges."""
    stamps = pd.Series(pd.to_datetime(times, utc=True)).dt.as_unit("ns")
    nanoseconds = stamps.array.asi8  # NaT becomes a huge negative: "outside"
    positions = np.searchsorted(edges.as_unit("ns").asi8, nanoseconds, side="right") - 1
    outside = (positions < 0) | (positions >= len(edges) - 1) | stamps.isna().to_numpy()
    return np.where(outside, -1, positions)


def bin_centers(edges: pd.DatetimeIndex) -> tuple[pd.DatetimeIndex, np.ndarray]:
    """Each bin's middle, and its width in milliseconds (plotly's unit for bar
    widths on a date axis); months vary, so widths do too."""
    nanoseconds = edges.as_unit("ns").asi8
    widths = np.diff(nanoseconds)
    centers = pd.to_datetime(nanoseconds[:-1] + widths // 2, unit="ns", utc=True)
    return centers, widths / 1e6


def density_grid(
    times: pd.Series,
    values: pd.Series,
    *,
    time_edges: pd.DatetimeIndex,
    value_edges: np.ndarray,
) -> np.ndarray:
    """Counts per (value bin, time bin), every row counted once; rows outside
    the edges are left out. The top value edge is inclusive, so a score of
    exactly +1 isn't lost."""
    time_bins = bin_index(times, time_edges)
    value_array = values.to_numpy(dtype=float)
    value_bins = np.searchsorted(value_edges, value_array, side="right") - 1
    value_bins[value_array == value_edges[-1]] = len(value_edges) - 2
    inside = (
        (time_bins >= 0)
        & (value_bins >= 0)
        & (value_bins < len(value_edges) - 1)
        & ~np.isnan(value_array)
    )
    grid = np.zeros((len(value_edges) - 1, len(time_edges) - 1), dtype=np.int64)
    np.add.at(grid, (value_bins[inside], time_bins[inside]), 1)
    return grid


def binned_counts(
    data: pd.DataFrame,
    time: str,
    *,
    edges: pd.DatetimeIndex,
    color: str | None = None,
) -> pd.DataFrame:
    """Rows per time bin (and per category of `color`): columns bin, center,
    width_ms, n (and the color column), zero counts left out."""
    bins = bin_index(data[time], edges)
    keys = pd.DataFrame({"bin": bins})
    if color is not None:
        keys[color] = data[color].astype(str).to_numpy()
    keys = keys[keys["bin"] >= 0]
    group_columns = ["bin"] + ([color] if color is not None else [])
    counts = keys.groupby(group_columns, sort=True).size().rename("n").reset_index()
    centers, widths = bin_centers(edges)
    counts["center"] = centers[counts["bin"].to_numpy()]
    counts["width_ms"] = widths[counts["bin"].to_numpy()]
    return counts


def dated_rows(data: pd.DataFrame, time: str) -> tuple[pd.DataFrame, int]:
    """The rows with a time value, and how many rows had none.

    Frames should mark unknown dates as missing (never as 1970 placeholders), so
    undated rows are simply left out, and charts can say how many.
    """
    has_time = data[time].notna()
    return data[has_time], int((~has_time).sum())


def shared_time_range(
    frames: Iterable[pd.DataFrame],
    time: str = "published_date",
    *,
    pad: str | pd.Timedelta = "1D",
) -> list[pd.Timestamp] | None:
    """One time range covering every frame, padded so edge bins aren't cut.

    Pass the result as `time_range=` to each timeline on a screen so their time
    axes line up. Returns None if no frame has any dated rows.
    """
    starts, ends = [], []
    for frame in frames:
        times = frame[time].dropna()
        if len(times):
            starts.append(times.min())
            ends.append(times.max())
    if not starts:
        return None
    padding = pd.Timedelta(pad)
    return [min(starts) - padding, max(ends) + padding]


def _legend_ranks(
    counts: pd.DataFrame,
    color: str | None,
    order: list[str],
    explicit: Mapping[str, str],
    others_name: str | None,
) -> dict[str, int]:
    """Each category's legend position (plotly's legendrank, lower first):
    most frequent first, "Others" last; or, with explicit colors, whose order
    means something (Disagree, Neutral, Agree), the stacking order."""
    if color is None:
        return {}
    if explicit:
        return {name: rank for rank, name in enumerate(order)}
    totals = counts.groupby(color, observed=True)["n"].sum()
    ranked = sorted(
        (name for name in order if name != others_name),
        key=lambda name: (-totals.get(name, 0), order.index(name)),
    )
    if others_name is not None:
        ranked.append(others_name)
    return {name: rank for rank, name in enumerate(ranked)}


def _add_marginal(
    figure: go.Figure,
    values: pd.Series,
    *,
    bounds: tuple[float, float],
    width: float,
    gap: float,
    zero_line: bool,
    baseline: bool,
    theme: Theme,
) -> None:
    """A filled density curve of `values` in a column right of the plot, on
    the plot's own value axis, in the theme's neutral muted color (it says
    nothing about direction), with a solid tick at the mean and, with
    zero_line, a dotted muted line at zero: a fixed reference, styled apart
    from the measured mean. The column sits on the page, not the plot's
    backdrop. baseline draws the curve's axis (density zero) along the
    column's left edge; gap is the space between map and column."""
    if gap < 0:
        raise ValueError(f"marginal_gap can't be negative; got {gap}")
    grid, density = bounded_kde(values, bounds)
    peak = float(density.max()) or 1.0
    reach = peak * 1.08  # room so the curve's peak doesn't touch the edge
    muted = theme.app.muted_text
    figure.update_layout(
        xaxis={"domain": [0, 1 - width - gap]},
        xaxis2={
            "domain": [1 - width, 1],
            "anchor": "y",
            "range": [0, reach],
            "visible": False,
            "fixedrange": True,
        },
    )
    figure.add_shape(  # the page behind the column, not the map's backdrop
        type="rect",
        xref="x2 domain",
        yref="y domain",
        x0=0,
        x1=1,
        y0=0,
        y1=1,
        fillcolor=theme.app.background,
        line={"width": 0},
        layer="below",
    )
    if baseline:
        figure.add_shape(  # the curve's own axis: density zero, top to bottom
            type="line",
            xref="x2",
            yref="y domain",
            x0=0,
            x1=0,
            y0=0,
            y1=1,
            line={"color": muted, "width": 1},
        )
    figure.add_trace(
        go.Scatter(
            x=density,
            y=grid,
            xaxis="x2",
            yaxis="y",
            mode="lines",
            fill="tozerox",
            line={"color": muted, "width": 1},
            fillcolor=with_alpha(as_hex(muted), 0.25),
            hovertemplate="%{y:.2f}<extra></extra>",
            showlegend=False,
            name="distribution",
        ),
    )
    if zero_line and bounds[0] < 0 < bounds[1]:
        figure.add_trace(
            go.Scatter(
                x=[0, reach],
                y=[0, 0],
                xaxis="x2",
                yaxis="y",
                mode="lines",
                line={"color": muted, "width": 1, "dash": "dot"},
                hoverinfo="skip",
                showlegend=False,
                name="zero",
            ),
        )
    shown = values[(values >= bounds[0]) & (values <= bounds[1])]
    if len(shown):
        mean = float(shown.mean())
        figure.add_trace(
            go.Scatter(
                x=[0, reach],
                y=[mean, mean],
                xaxis="x2",
                yaxis="y",
                mode="lines",
                line={"color": theme.app.text, "width": 1.5},
                hovertemplate=f"mean {mean:.2f}<extra></extra>",
                showlegend=False,
                name="mean",
            ),
        )


def bounded_kde(
    values: Iterable[float],
    bounds: tuple[float, float],
    *,
    points: int = 400,
) -> tuple[np.ndarray, np.ndarray]:
    """A smooth density of values that can't leave `bounds` (regard scores:
    -1 to 1): (grid, density), the density integrating to 1 over the bounds.

    A plain kernel estimate spills weight past the bounds and so sags near
    them, understating the extremes; reflecting at each bound folds the
    spill back inside, so the curve is right up to the ends. Counted into
    `points` fine bins and smoothed in one step (fast for millions of
    values), with Silverman's rule-of-thumb bandwidth, never finer than two
    bins. Values outside the bounds are left out.
    """
    lower, upper = bounds
    numbers = np.asarray(
        values if hasattr(values, "__array__") else list(values),
        dtype=float,
    )
    numbers = numbers[(numbers >= lower) & (numbers <= upper)]
    edges = np.linspace(lower, upper, points + 1)
    width = edges[1] - edges[0]
    centers = (edges[:-1] + edges[1:]) / 2
    if numbers.size == 0:
        return centers, np.zeros(points)
    counts, _ = np.histogram(numbers, edges)
    spread = float(numbers.std())
    bandwidth = 1.06 * spread * numbers.size ** (-1 / 5) if spread > 0 else 0.0
    sigma = max(bandwidth, 2 * width) / width  # the kernel's width, in bins
    reach = int(np.ceil(4 * sigma))
    # Mirror the counts past each bound, so the spill folds back inside.
    padded = np.pad(counts.astype(float), reach, mode="symmetric")
    offsets = np.arange(-reach, reach + 1)
    kernel = np.exp(-0.5 * (offsets / sigma) ** 2)
    smoothed = np.convolve(padded, kernel / kernel.sum(), mode="same")
    inside = smoothed[reach : reach + points]
    return centers, inside / (inside.sum() * width)


def member_rows(
    data: pd.DataFrame,
    column: str,
    *,
    members: Sequence[Any] | None = None,
    top: int | None = None,
) -> tuple[pd.DataFrame, list[Any]]:
    """One row per row and member, for a column of lists: each row repeated
    once for each wanted member its list holds (each member once per row,
    however often it's listed), with `column` holding that member. Only
    matches are built, never the whole expansion.

    The members wanted are `members`, in order, or else the `top` most common
    (by how many rows list them). Returns (rows, the members, in order).
    """
    cells = data[column]
    if members is None:
        listed_by: dict[Any, int] = {}  # how many rows list each member
        for cell in cells:
            if not missing_cell(cell):
                for member in dict.fromkeys(cell):
                    listed_by[member] = listed_by.get(member, 0) + 1
        ranked = sorted(
            listed_by,
            key=lambda member: (-listed_by[member], str(member)),
        )
        members = ranked if top is None else ranked[:top]
    wanted = list(dict.fromkeys(members))
    wanted_set = set(wanted)
    positions, values = [], []
    for position, cell in enumerate(cells):
        if missing_cell(cell):
            continue
        for member in dict.fromkeys(cell):
            if member in wanted_set:
                positions.append(position)
                values.append(member)
    rows = data.iloc[positions].copy()
    rows[column] = values
    return rows, wanted


def ranked_categories(data: pd.DataFrame, column: str) -> list[str]:
    """Categories of `column`, most frequent first (ties in first-seen order)."""
    counts = data[column].astype(str).value_counts(sort=False)
    return counts.sort_values(ascending=False, kind="stable").index.tolist()


def fold_into_others(
    data: pd.DataFrame,
    column: str,
    *,
    keep: Collection[str],
) -> tuple[pd.DataFrame, str | None]:
    """Relabel every category not in `keep` as one "Others (n)" category.

    Returns the relabeled frame and the label used (None if nothing was folded).
    The label carries the number of categories folded, so "Others (12)" says
    how much is hiding in it.
    """
    values = data[column].astype(str)
    folded = values[~values.isin(keep)]
    if folded.empty:
        return data.assign(**{column: values}), None
    label = tr("Others ({count})", count=folded.nunique())
    return data.assign(**{column: values.where(values.isin(keep), label)}), label


# --------------------------------------------------------------------- charts


def TimelineHistogram(
    data: pd.DataFrame,
    *,
    time: str = "published_date",
    color: str | None = None,
    top: int | None = None,
    members: Sequence[Any] | None = None,
    bin: TimeBin = "auto",
    barmode: Literal["stack", "group", "overlay", "relative"] = "stack",
    time_range: list[Any] | None = None,
    inner_title: str | None = None,
    inner_title_color: str | None = None,
    show_dates: bool = True,
    select_time: bool = True,
    select_direction: Literal["h", "v", "any"] = "h",
    note_undated: bool = True,
    legend_title: str | None = None,
    stripe: bool = False,
    stripe_height: int = 32,
    stripe_gap: int = 6,
    colors: ConceptColors | None = None,
    events: Sequence[Mapping[str, Any]] = (),
    events_key: bool = True,
    **style: Unpack[StyleKwargs],
) -> go.Figure:
    """Counts per time bin, optionally stacked by the categories in `color`.

    * bin: "auto" (plotly picks), or "day", "week", "month". Over long spans,
      day bins come out hairline-thin; week or month give bars visible width.
    * stripe=True adds a 100%-stacked stripe under the timeline showing each
      category's share of the whole period, aligned to the timeline's width,
      with the same colors and the same "Others" grouping (see TallyBar).
      stripe_gap is the space between the date labels and the stripe. Without
      `h`, the chart grows by the stripe, its gap, and the date labels, so the
      timeline keeps its size. Hover then works per bar or segment ("closest").
    * The legend has no title unless legend_title is given.

    * Categories get concept colors, most frequent first; beyond `top` (default:
      the palette size) they fold into one "Others (n)". Categories given
      explicit colors through `c` are never folded, and stack in the order
      given (first at the bottom), so for polarities use e.g.
      `c=theme.polarity_colors("Disagree", "Neutral", "Agree")`.
    * select_time=True makes dragging select a time span (Dash callbacks receive
      it as selectedData), instead of zooming; select_direction="any" selects
      rectangles instead. See selection_bounds and rows_in_selection.
    * show_dates=False hides the date labels, e.g. for timelines stacked above
      one that shows them (give all of them the same time_range and bin).
    * inner_title is written inside the plot's top-left corner, in
      inner_title_color (default: the theme's heading color).
    * Undated rows are left out; note_undated=True says how many on the chart.
    * The legend lists categories most frequent first, whatever their
      stacking order, with "Others" last; with explicit colors (`c`), whose
      order carries meaning (polarities), it keeps the stacking order.
    * members=[...] shows exactly those values of `color`, stacked in the
      order given (first at the bottom); rows with other values aren't
      counted, and nothing folds into "Others". It replaces `top`.
    * `color` may hold lists (e.g. hashtags): each row then counts once under
      each member its list holds, so a stack's height counts occurrences, not
      rows (hover says which). Without members, the most common members show
      (up to `top`), with no "Others". The stripe then shows each member's
      share of all occurrences, and says so in hover.
    * events=[{date, end, label, note}]: key events (sifti.events), those
      within the axis's dates drawn as lines or bands, keyed beneath.

    Click data: plotly's histogram click gives the bin's x and the trace name
    (the category); selectedData gives the selected time span.

    Arguments: members: exactly these values of `color`, stacked in this order (first at
    the bottom); barmode: "stack", "group", "overlay", or "relative": how categories
    share a bin; stripe: a 100%-stacked stripe beneath, each category's share of the
    whole period; stripe_height: the stripe's height, in pixels; stripe_gap: the space
    between the date labels and the stripe, in pixels; events: key events ({date, end,
    label, note}: sifti.events), those within the axis's dates drawn, keyed beneath;
    events_key: False draws them unkeyed (on a chart stacked above another).
    """
    theme = current_theme(style.get("theme"))
    style = adopt_graph_size(style)  # the stripe row is laid out in pixels
    dated, undated_count = dated_rows(data, time)
    if dated.empty:
        return apply_style(go.Figure(), style)  # WebGraph shows an empty state

    if stripe and color is None:
        raise ValueError("stripe=True needs a color column to split by")
    if members is not None and top is not None:
        raise ValueError(
            "give members (exactly these) or top (the most common), not both",
        )
    lists = color is not None and holds_lists(dated[color], color)
    if lists:
        limit = len(theme.data.categorical) if top is None else top
        dated, members = member_rows(dated, color, members=members, top=limit)
    elif members is not None:
        dated = dated[dated[color].isin(list(members))]
    color_arguments: dict[str, Any] = {
        "color_discrete_sequence": [theme.app.marks],
    }
    order: list[str] = []
    color_map: dict[str, str] = {}
    explicit: dict[str, str] = {}
    others_name: str | None = None
    if color is not None and members is not None:
        # Exactly these, in the order given: nothing folds into "Others".
        explicit = dict(style["c"]) if isinstance(style.get("c"), Mapping) else {}
        present = set(dated[color])
        order = [member for member in dict.fromkeys(members) if member in present]
        concept_colors = current_concept_colors(colors) or assign_concept_colors(
            [member for member in order if member not in explicit],
            theme=theme,
        )
        color_map = {
            member: explicit.get(member) or concept_colors.color_of(member)
            for member in order
        }
        color_arguments = {
            "color_discrete_map": color_map,
            "category_orders": {color: order},
        }
    elif color is not None:
        explicit = dict(style["c"]) if isinstance(style.get("c"), Mapping) else {}
        ranked = ranked_categories(dated, color)
        limit = len(theme.data.categorical) if top is None else top
        candidates = [value for value in ranked if value not in explicit][:limit]
        concept_colors = current_concept_colors(colors) or assign_concept_colors(
            candidates,
            theme=theme,
        )
        colored = [value for value in candidates if value in concept_colors]
        dated, others_label = fold_into_others(
            dated,
            color,
            keep=set(explicit) | set(colored),
        )
        # Categories with explicit colors stack in the order they were given
        # (for polarities: negative at the bottom, neutral, positive on top),
        # so the stack doesn't reshuffle by frequency from chart to chart;
        # concept-colored ones follow, most frequent first.
        present = set(ranked)
        order = [value for value in explicit if value in present] + [
            value for value in ranked if value in colored
        ]
        color_map = {
            value: explicit.get(value) or concept_colors.color_of(value)
            for value in order
        }
        if others_label is not None:
            order.append(others_label)
            color_map[others_label] = theme.data.others
            others_name = others_label
        color_arguments = {
            "color_discrete_map": color_map,
            "category_orders": {color: order},
        }

    # Count per bin here and send bars: a few numbers per bin and category,
    # rather than every row for plotly to count in the browser.
    edges = time_bin_edges(dated[time], bin, time_range)
    counts = binned_counts(dated, time, edges=edges, color=color)
    legend_ranks = _legend_ranks(counts, color, order, explicit, others_name)
    figure = go.Figure()
    series = order if color is not None else [None]
    for name in series:
        rows = counts if name is None else counts[counts[color] == name]
        figure.add_trace(
            go.Bar(
                x=rows["center"],
                y=rows["n"],
                width=rows["width_ms"],
                name=name or "",
                legendrank=legend_ranks.get(name, 1000),
                marker_color=(
                    color_map[name]
                    if name is not None
                    else color_arguments["color_discrete_sequence"][0]
                ),
                hovertemplate=(
                    (f"{name}<br>" if name is not None else "")
                    + "%{x|%Y-%m-%d}: %{y:,}"
                    + (" " + tr("listing it") if lists else "")
                    + "<extra></extra>"
                ),
            ),
        )
    # Room for the legend above the plot, reserved before the stripe row's
    # pixel heights are worked out from the margins.
    style = with_legend_space(style, color is not None)
    style = _timeline_margins(style, show_dates=show_dates)
    if stripe:
        # Without date labels between the rows, the gap needs only stripe_gap.
        date_space = DATE_LABEL_SPACE if show_dates else 0
        if "h" not in style:
            stripe_space = stripe_height + stripe_gap + date_space
            style = {**style, "h": DEFAULT_HEIGHT + stripe_space}
        figure = _add_stripe_row(
            figure,
            timeline_stripe_slices(dated, color, order, color_map),
            theme=theme,
            style=style,
            stripe_height=stripe_height,
            stripe_gap=stripe_gap + date_space,
            # List members overlap: the stripe's shares are of occurrences.
            unit="occurrences" if lists else None,
        )
    figure.update_layout(
        barmode=barmode,
        barcornerradius=1,
        # With a stripe, hover per mark: "x" would match by date in the
        # timeline row and by share in the stripe row, which reads oddly.
        hovermode="closest" if stripe else "x",
        showlegend=color is not None,
        legend={"title": {"text": legend_title or ""}},
        xaxis={
            # The data's own span, as on density charts, so stacked timelines
            # line up; the first and last bars may be cut at the data's ends.
            "range": list(time_range or data_time_span(dated[time], edges)),
            "title": None,
            "showticklabels": show_dates,
        },
        yaxis={"title": None},
    )
    # Key events (sifti.events): within the axis's dates, keyed beneath.
    add_key_events(
        figure,
        events,
        span=list(time_range or data_time_span(dated[time], edges)),
        theme=theme,
        key=events_key,
    )
    _finish_timeline(
        figure,
        theme=theme,
        inner_title=inner_title,
        inner_title_color=inner_title_color or theme.app.heading,
        select_time=select_time,
        select_direction=select_direction,
        undated_count=undated_count if note_undated else 0,
        note_background=with_alpha(theme.app.background, 0.75),
    )
    return apply_style(figure, style)


def TimelineDensity(
    data: pd.DataFrame,
    *,
    value: str,
    time: str = "published_date",
    value_range: tuple[float, float] | Literal["auto"] | None = None,
    coverage: float = 0.98,
    bin: TimeBin = "auto",
    value_bins: int = 60,
    contours: int = 20,
    emphasis: Literal["linear", "sqrt", "log"] = "sqrt",
    normalize: Literal["bin", "documents"] | None = None,
    collected: Any = None,
    volume: bool = False,
    volume_height: float = 0.14,
    volume_gap: float = 0.0,
    trend: Literal["median", "mean"] | None = None,
    trend_min_count: int = 5,
    show_contour_labels: bool = True,
    zero_line: bool = True,
    pole_labels: tuple[str, str] | None = None,
    time_range: list[Any] | None = None,
    inner_title: str | None = None,
    inner_title_color: str | None = None,
    show_dates: bool = True,
    select_time: bool = True,
    select_direction: Literal["h", "v", "any"] = "any",
    note_undated: bool = True,
    marginal: bool = False,
    marginal_width: float = 0.05,
    marginal_gap: float = 0.0,
    marginal_bounds: tuple[float, float] | None = None,
    marginal_zero_line: bool = True,
    marginal_baseline: bool = True,
    events: Sequence[Mapping[str, Any]] = (),
    events_key: bool = True,
    **style: Unpack[StyleKwargs],
) -> go.Figure:
    """A density map of `value` over time, colored with the theme's sequential
    scale (Plasma by default); the plot's backdrop is the scale's low end, so
    empty regions read as "no density".

    * Counting happens on the server: the chart sends a grid of counts (time
      bins from `bin` by value_bins), a small, fixed payload however many
      rows there are, with every row counted (no sampling).
    * value_range: (low, high); None for the data's own extent; or "auto"
      for a range symmetric around 0 that fits `coverage` of the values,
      snapped to 0.25, 0.5, 0.75, or 1.0 (like the polar charts), so values
      bunched near neutral get room to show their shape. Values beyond the
      range aren't drawn; the chart notes how many.
    * Gain: emphasis="sqrt" (the default) or "log" compresses counts before
      coloring, lifting sparse regions toward the middle of the scale ("log"
      most), since a few dense spots would otherwise leave most of the map
      at the scale's dark end; contour labels then switch off, since bands
      no longer show raw counts. emphasis="linear" colors raw counts, and
      labels the contours with them.
      contours sets how many bands; bin and value_bins the grid's coarseness.
    * normalize: None counts rows; "bin" makes each time bin's column sum to
      1 (the mix of values in that bin, whatever its volume); "documents"
      divides each bin by how many items were collected in it (`collected`:
      their times, e.g. every document's publication date), so a heavily
      collected week doesn't look dense everywhere, while a real surge of
      attention still shows. Contour labels switch off (bands no longer show
      counts).
    * volume=True adds a strip above the map (volume_height of the height,
      volume_gap below it: none by default, so the strip sits on the map), styled as the marginal: a filled curve of when
      items were collected (`collected`, or the map's own rows when not
      given), on the same time axis, scaled to items per time bin: the
      collection's cadence, to read the map against. marginal_baseline
      draws its baseline too.
    * trend="mean" (or "median") draws the value's central tendency per time
      bin over the map, in a neutral color with a dark under-stroke so it
      reads over bright and dark regions; bins with fewer than
      trend_min_count values leave a gap. Hover shows each bin's value and n.
      RegardTimeline draws the mean by default.
    * zero_line=True draws a faint line at 0 when the value range spans it.
    * pole_labels=(negative, positive) names what down and up mean: "▲
      positive" just above the neutral line and "▼ negative" just below it,
      at the left edge (or at the top and bottom edges when the range doesn't
      span 0). RegardTimeline fills these in from the regard axis.
    * marginal=True adds a column (marginal_width of the width) right of the
      map with the values' distribution over the chart's time range: a filled
      curve in a neutral color, on the map's own value axis, with a tick at
      the mean (solid), and a dotted line at zero (marginal_zero_line), so
      the two aren't confused; marginal_baseline draws the curve's own axis
      along the column's left edge, and marginal_gap (of the width; none by
      default, so the column meets the map) separates the column from the map. Its density is reflected at
      marginal_bounds (default: the data's own range), so it doesn't sag at
      the ends; RegardTimeline uses -1 to 1. Stacked timelines line up when all have
      the column, or none.
    * select_time=True makes dragging select a zone: a rectangle in time and
      value (select_direction="any"), or a time span ("h"). A Dash callback
      can listen to the graph's relayoutData, which reports box selections
      on any chart (selectedData may not fire for a contour, which has no
      selectable points); rows_in_selection(frame, relayoutData, value=...)
      returns the rows inside the zone.
    * show_dates=False hides the date labels, e.g. for stacked timelines.
    * inner_title is written inside the plot's top-left corner, by default in
      black or white, whichever reads better on the color scale's backdrop.

    events=[{date, end, label, note}]: key events (sifti.events), those
    within the shown dates drawn as lines or bands, keyed beneath.

    Click data: none per point (it's a density).

    Arguments: value: the column of values the map shows the density of; coverage: with
    value_range="auto", the share of values the symmetric range fits; value_bins: how
    many bins the value axis is counted in; contours: how many color bands; emphasis:
    "sqrt" (the default) or "log" lifts sparse regions toward the middle of the scale,
    "linear" colors raw counts;
    volume: a strip above the map of how many items were collected over time;
    volume_height: the volume strip's share of the height; volume_gap: the space below
    the volume strip, as a share of the height; trend: "mean" or "median" draws the
    value's central tendency per time bin over the map; trend_min_count: time bins with
    fewer values than this leave the trend a gap; show_contour_labels: labels on the
    contours (with linear emphasis); zero_line: a faint line at zero when the value
    range spans it; marginal_width: the marginal column's share of the width;
    marginal_gap: the space between the map and the marginal, as a share of the width;
    marginal_bounds: where the marginal's density is reflected, (low, high) (default:
    the data's range); marginal_zero_line: a dotted line at zero in the marginal;
    marginal_baseline: the marginal curve's own axis along its left edge; bin: the time
    bins counted in, "day", "week", "month", or "auto" (one picked from the span);
    marginal: a column right of the map with the values' distribution over the time
    range; events: key events ({date, end, label, note}: sifti.events), those within
    the shown dates drawn, keyed beneath; events_key: False draws them unkeyed (on a
    chart stacked above another that keys them).
    """
    theme = current_theme(style.get("theme"))
    dated, undated_count = dated_rows(data, time)
    dated = dated[dated[value].notna()]
    if dated.empty:
        return apply_style(go.Figure(), style)

    scale = theme.data.sequential
    # The scale's "nothing here" end: the plot's background, and the basis for
    # every label color on the map (trend line, pole labels, title).
    backdrop = px.colors.sample_colorscale(scale, [0])[0]
    if value_range == "auto":
        value_range = symmetric_range(dated[value], coverage=coverage)
    low, high = value_range or (float(dated[value].min()), float(dated[value].max()))
    beyond_count = int(((dated[value] < low) | (dated[value] > high)).sum())
    style = _timeline_margins(style, show_dates=show_dates)
    if low == high:  # every value identical: give the grid some height
        low, high = low - 0.5, high + 0.5
    time_edges = time_bin_edges(dated[time], bin, time_range)
    # The axis shows the data's own span (or the caller's time_range), not
    # the bins': bins start on natural boundaries (Mondays, the 1st), which
    # can reach up to a bin before the first date and after the last.
    shown_range = time_range or data_time_span(dated[time], time_edges)
    value_edges = np.linspace(low, high, value_bins + 1)
    grid = density_grid(
        dated[time],
        dated[value],
        time_edges=time_edges,
        value_edges=value_edges,
    )
    collected_times = None if collected is None else pd.Series(collected)
    if normalize == "documents" and collected_times is None:
        raise ValueError('normalize="documents" needs collected= (the items\' times)')
    per_bin = (
        collected_counts(collected_times, time_edges)
        if collected_times is not None
        else grid.sum(axis=0)
    )
    if normalize is not None:
        grid = normalized_grid(grid, normalize, per_bin)
    time_centers, _ = bin_centers(time_edges)
    contour_x, contour_y, shading = reach_the_edges(
        density_shading(grid, emphasis),
        time_centers=time_centers,
        time_edges=time_edges,
        value_edges=value_edges,
    )
    figure = go.Figure(
        go.Contour(
            x=contour_x,
            y=contour_y,
            z=shading,
            colorscale=scale,
            ncontours=contours,
            showscale=False,
            contours={
                "coloring": "fill",
                # Labels would show transformed values under sqrt/log emphasis.
                "showlabels": (
                    show_contour_labels and emphasis == "linear" and normalize is None
                ),
            },
            line={"smoothing": 1.0, "color": "rgba(0,0,0,0.45)"},
            # "none", not "skip": both hide hover labels, but "skip" also stops
            # the trace's interaction events, which broke zone selection.
            hoverinfo="none",
        ),
    )
    if trend is not None:
        _add_trend_line(
            figure,
            binned_trend(
                dated[time],
                dated[value],
                edges=time_edges,
                statistic=trend,
                min_count=trend_min_count,
            ),
            statistic=trend,
            color=_readable_on(backdrop, theme),
            under_color=with_alpha(_as_hex(backdrop), 0.7),
        )
    if select_time:
        # A contour has no selectable points, and newer plotly versions can
        # skip a box selection entirely when nothing on the chart is
        # selectable, so no selectedData or relayoutData ever arrives. Two
        # invisible points at opposite corners give the selection something to
        # act on, so it runs and reports its range as usual. They sit at the
        # shown span's ends, so they never widen the axis.
        figure.add_trace(
            go.Scatter(
                x=list(shown_range),
                y=[low, high],
                mode="markers",
                marker={"opacity": 0, "size": 1},
                hoverinfo="none",
                showlegend=False,
                name="selection",
            ),
        )
    figure.update_layout(
        # Not transparent: the backdrop continues the scale's "nothing here" end.
        plot_bgcolor=backdrop,
        xaxis={
            "range": list(shown_range),
            "showgrid": False,
            "title": None,
            "showticklabels": show_dates,
        },
        yaxis={
            "range": list(value_range) if value_range else None,
            "showgrid": False,
            "zeroline": False,
            "title": None,
        },
    )
    if volume:
        _add_volume(
            figure,
            collected_times if collected_times is not None else dated[time],
            time_edges,
            height=volume_height,
            gap=volume_gap,
            baseline=marginal_baseline,
            theme=theme,
        )
    if marginal:
        # The values' distribution beside the map, over the chart's time range
        # (the rows the map shows).
        window = dated
        if time_range is not None:
            start, end = pd.to_datetime(list(time_range), utc=True)
            window = dated[(dated[time] >= start) & (dated[time] <= end)]
        bounds = marginal_bounds or (
            float(dated[value].min()),
            float(dated[value].max()),
        )
        _add_marginal(
            figure,
            window[value],
            bounds=bounds,
            width=marginal_width,
            gap=marginal_gap,
            zero_line=marginal_zero_line,
            baseline=marginal_baseline,
            theme=theme,
        )
    # Labels on the plot sit on the color scale, not the page.
    on_scale_color = inner_title_color or _readable_on(backdrop, theme)
    if pole_labels:
        _add_pole_labels(
            figure,
            pole_labels,
            spans_zero=low < 0 < high,
            beside_title=bool(inner_title),
            color=on_scale_color,
            # The scale's own "nothing here" color, translucent: legible over
            # bright density, barely there over dark.
            background=with_alpha(_as_hex(backdrop), 0.6),
        )
    if zero_line and low < 0 < high:
        figure.add_hline(
            y=0,
            line_width=1,
            line_dash="dash",
            line_color="rgba(255,255,255,0.5)",  # on the colorscale, not the app
        )
    # Key events (sifti.events): within the shown dates, keyed beneath; light
    # on the color scale's dark end.
    add_key_events(
        figure,
        events,
        span=list(shown_range),
        theme=theme,
        color=on_scale_color,
        key=events_key,
    )
    _finish_timeline(
        figure,
        theme=theme,
        inner_title=inner_title,
        inner_title_color=on_scale_color,
        select_time=select_time,
        select_direction=select_direction,
        undated_count=undated_count if note_undated else 0,
        beyond=(beyond_count, _beyond_text(low, high)),
        note_color=on_scale_color,
    )
    return apply_style(figure, style)


def timeline_stripe_slices(
    dated: pd.DataFrame,
    color: str,
    order: list[str],
    color_map: Mapping[str, str],
) -> pd.DataFrame:
    """Slices for a timeline's stripe, reusing the histogram's own grouping:
    the same categories in the same order and colors, "Others" included, so the
    stripe can never group differently from the bars above it."""
    counts = dated[color].astype(str).value_counts()
    slices = pd.DataFrame(
        {
            "name": order,
            "count": [int(counts.get(name, 0)) for name in order],
            "color": [color_map[name] for name in order],
        },
    )
    return slices[slices["count"] > 0].reset_index(drop=True)


def _add_stripe_row(
    figure: go.Figure,
    slices: pd.DataFrame,
    *,
    theme: Theme,
    style: Mapping[str, Any],
    stripe_height: int,
    stripe_gap: int,
    unit: str | None = None,
) -> go.Figure:
    """The timeline in a top row and a tally stripe in a fixed-height row below.

    One figure with two rows, so both share the same left and right edges
    (separate figures would drift apart with the y-axis label width).
    """
    from plotly.subplots import make_subplots

    height = style["h"] if isinstance(style.get("h"), int) else DEFAULT_HEIGHT
    margin = resolve_margin(style)
    plot_height = max(height - margin["t"] - margin["b"], stripe_height * 3)
    stripe_share = stripe_height / plot_height
    # The timeline's date labels sit in the gap, so it must clear them too.
    gap_share = (stripe_gap + DATE_LABEL_SPACE) / plot_height
    combined = make_subplots(
        rows=2,
        cols=1,
        # make_subplots shares (1 - spacing) among the rows by these weights,
        # which leaves the stripe exactly stripe_height pixels tall.
        row_heights=[1 - gap_share - stripe_share, stripe_share],
        vertical_spacing=gap_share,
    )
    for trace in figure.data:
        combined.add_trace(trace, row=1, col=1)
    add_tally_stripe(combined, slices, theme=theme, unit=unit, row=2, col=1)
    return combined


def _finish_timeline(
    figure: go.Figure,
    *,
    theme: Theme,
    inner_title: str | None,
    inner_title_color: str,
    select_time: bool,
    select_direction: str,
    undated_count: int,
    beyond: tuple[int, str] | None = None,
    note_color: str | None = None,
    note_background: str | None = None,
) -> None:
    """Shared touches: selection, an inner title, and the hidden-rows inlay."""
    if select_time:
        figure.update_layout(dragmode="select", selectdirection=select_direction)
    if inner_title:
        figure.add_annotation(
            text=inner_title,
            xref="x domain",  # the plot's own area, wherever its edges are
            yref="y domain",
            x=0,
            y=1,
            xanchor="left",
            yanchor="top",
            showarrow=False,
            font={"size": 18, "color": inner_title_color},
        )
    inlay = hidden_rows_inlay(undated_count, beyond)
    if inlay:
        short, details = inlay
        # Inside the plot's top-right corner (the inner title and pole labels
        # use the left), so it costs no margin; the breakdown is on hover.
        figure.add_annotation(
            text=short,
            hovertext=details,
            xref="x domain",
            yref="y domain",
            x=1,
            y=1,
            xanchor="right",
            yanchor="top",
            xshift=-4,
            yshift=-3,
            showarrow=False,
            bgcolor=note_background,
            borderpad=2,
            font={"size": 10, "color": note_color or theme.app.muted_text},
        )


def hidden_rows_inlay(
    undated_count: int,
    beyond: tuple[int, str] | None,
) -> tuple[str, str] | None:
    """The short inlay text ("49 not shown") and its hover breakdown ("37
    beyond ±0.5 · 12 undated, not shown"), or None when nothing is hidden."""
    parts = []
    hidden = 0
    if beyond and beyond[0]:
        parts.append(f"{format_number(beyond[0])} {beyond[1]}")
        hidden += beyond[0]
    if undated_count:
        parts.append(tr("{count} undated", count=undated_count))
        hidden += undated_count
    if not parts:
        return None
    return (
        tr("{count} not shown", count=hidden),
        tr("{parts}, not shown", parts=" · ".join(parts)),
    )


# The bottom margin without date labels: just enough that marks aren't clipped,
# so timelines stacked above one that shows dates sit close together.
DATELESS_BOTTOM = 2


def _timeline_margins(
    style: Mapping[str, Any],
    *,
    show_dates: bool,
) -> dict[str, Any]:
    """A timeline's own margins: a slim bottom without date labels."""
    margins = current_automatic_margin(style)
    if not show_dates:
        margins["b"] = DATELESS_BOTTOM
    return with_automatic_margin(style, margins)


def binned_trend(
    times: pd.Series,
    values: pd.Series,
    *,
    edges: pd.DatetimeIndex,
    statistic: Literal["median", "mean"] = "median",
    min_count: int = 5,
) -> pd.DataFrame:
    """The central tendency of `values` per time bin: columns center, value,
    n, one row per bin in order. Bins with fewer than min_count values get a
    missing value, so a line drawn through them breaks rather than zigzagging
    through a median of two."""
    bins = bin_index(times, edges)
    frame = pd.DataFrame({"bin": bins, "value": values.to_numpy(dtype=float)})
    frame = frame[(frame["bin"] >= 0) & frame["value"].notna()]
    grouped = frame.groupby("bin")["value"]
    per_bin = pd.DataFrame(
        {"value": grouped.agg(statistic), "n": grouped.size()},
    ).reindex(range(len(edges) - 1))
    per_bin["n"] = per_bin["n"].fillna(0).astype(int)
    per_bin.loc[per_bin["n"] < min_count, "value"] = np.nan
    centers, _ = bin_centers(edges)
    return per_bin.assign(center=centers).reset_index(drop=True)


def data_time_span(
    times: pd.Series,
    edges: pd.DatetimeIndex,
) -> tuple[pd.Timestamp, pd.Timestamp]:
    """The first and last times in the data, for a time axis that covers the
    data rather than its bins. If they're the same instant, the single bin's
    edges instead, so the axis never collapses to zero width."""
    stamps = pd.to_datetime(times, utc=True).dropna()
    first, last = stamps.min(), stamps.max()
    if first == last:
        return edges[0], edges[-1]
    return first, last


def reach_the_edges(
    shading: np.ndarray,
    *,
    time_centers: pd.DatetimeIndex,
    time_edges: pd.DatetimeIndex,
    value_edges: np.ndarray,
) -> tuple[list[Any], np.ndarray, np.ndarray]:
    """A density grid extended from its bin centers out to its bin edges.

    A contour is drawn between the points it's given, so a grid placed at bin
    centers stops half a bin short of every edge, leaving bare strips of
    backdrop that read as a stark drop to zero, and wider ones whenever the
    axis is pinned to a time_range. Repeating the outermost row and column at
    the edges carries the contour all the way out.
    """
    value_centers = (value_edges[:-1] + value_edges[1:]) / 2
    contour_x = [time_edges[0], *time_centers, time_edges[-1]]
    contour_y = np.concatenate([[value_edges[0]], value_centers, [value_edges[-1]]])
    return contour_x, contour_y, np.pad(shading, 1, mode="edge")


def collected_counts(times: pd.Series, time_edges: pd.DatetimeIndex) -> np.ndarray:
    """How many of these times fall in each time bin (unparsable and
    out-of-range times left out)."""
    parsed = pd.Series(pd.to_datetime(times, utc=True, errors="coerce"))
    bins = bin_index(parsed[parsed.notna()], time_edges)
    bins = bins[(bins >= 0) & (bins < len(time_edges) - 1)]
    return np.bincount(bins, minlength=len(time_edges) - 1)


def normalized_grid(
    grid: np.ndarray,
    how: str,
    per_bin: np.ndarray | None = None,
) -> np.ndarray:
    """A density grid (value bins by time bins) normalized per time bin:
    "bin", each column's share of its own total (columns sum to 1); or
    "documents", each column divided by per_bin, the items collected in that
    bin. A bin with nothing to divide by stays 0."""
    grid = grid.astype(float)
    if how == "bin":
        divisor = grid.sum(axis=0)
    elif how == "documents":
        if per_bin is None:
            raise ValueError('normalize="documents" needs the items per time bin')
        divisor = np.asarray(per_bin, dtype=float)
    else:
        raise ValueError(f"normalize must be None, 'bin', or 'documents'; got {how!r}")
    return np.divide(grid, divisor, out=np.zeros_like(grid), where=divisor > 0)


def volume_curve(
    times: pd.Series,
    time_edges: pd.DatetimeIndex,
) -> tuple[pd.DatetimeIndex, np.ndarray] | None:
    """A smooth curve of when items were collected, over the edges' span:
    (moments, items per time bin there), a density reflected at the span's
    ends (bounded_kde) scaled by the items and the average bin's length, so
    evenly spread items come out near their count over the bins. None with
    fewer than two items in the span."""
    parsed = pd.Series(pd.to_datetime(times, utc=True, errors="coerce")).dropna()
    first, last = time_edges[0], time_edges[-1]
    parsed = parsed[(parsed >= first) & (parsed <= last)]
    if len(parsed) < 2:
        return None
    seconds = (parsed - first).dt.total_seconds()
    span = (last - first).total_seconds()
    grid, density = bounded_kde(seconds, (0.0, span))
    per_bin = density * len(parsed) * (span / (len(time_edges) - 1))
    return first + pd.to_timedelta(grid, unit="s"), per_bin


def _add_volume(
    figure: go.Figure,
    times: pd.Series,
    time_edges: pd.DatetimeIndex,
    *,
    height: float,
    gap: float,
    baseline: bool,
    theme: Theme,
) -> None:
    """A strip above the map, styled as the marginal is: a filled density
    curve of when items were collected, over the map's time range, in the
    theme's neutral muted color, on the page rather than the map's backdrop,
    with its own axis hidden (and, with baseline, a line at zero along its
    foot). Scaled to items per time bin, which hover reads ("≈120 per bin");
    gap is the space between map and strip."""
    if gap < 0:
        raise ValueError(f"volume_gap can't be negative; got {gap}")
    figure.update_layout(yaxis={"domain": [0, 1 - height - gap]})
    curve = volume_curve(times, time_edges)
    if curve is None:
        return  # nothing to draw a curve of
    moments, per_bin = curve
    reach = float(per_bin.max()) * 1.08 or 1.0  # the peak clear of the edge
    muted = theme.app.muted_text
    figure.update_layout(
        yaxis2={
            "domain": [1 - height, 1],
            "anchor": "x",
            "range": [0, reach],
            "visible": False,
            "fixedrange": True,
        },
    )
    figure.add_shape(  # the page behind the strip, not the map's backdrop
        type="rect",
        xref="x domain",
        yref="y2 domain",
        x0=0,
        x1=1,
        y0=0,
        y1=1,
        fillcolor=theme.app.background,
        line={"width": 0},
        layer="below",
    )
    if baseline:
        figure.add_shape(  # the curve's own axis: no items, along its foot
            type="line",
            xref="x domain",
            yref="y2",
            x0=0,
            x1=1,
            y0=0,
            y1=0,
            line={"color": muted, "width": 1},
        )
    figure.add_trace(
        go.Scatter(
            x=moments,
            y=per_bin,
            yaxis="y2",
            mode="lines",
            fill="tozeroy",
            line={"color": muted, "width": 1},
            fillcolor=with_alpha(as_hex(muted), 0.25),
            hovertemplate="≈%{y:,.0f} per bin<extra></extra>",
            showlegend=False,
            name="volume",
        ),
    )


def density_shading(grid: np.ndarray, emphasis: str = "linear") -> np.ndarray:
    """The values a density contour colors: the counts as they are, or
    compressed ("sqrt", or "log" via log1p so empty cells stay 0) to lift
    sparse regions toward the middle of the color scale."""
    transforms = {"linear": lambda counts: counts, "sqrt": np.sqrt, "log": np.log1p}
    if emphasis not in transforms:
        raise ValueError(f"emphasis must be linear, sqrt, or log; got {emphasis!r}")
    return transforms[emphasis](grid.astype(float))


def symmetric_range(
    values: pd.Series,
    *,
    coverage: float = 0.98,
    steps: Sequence[float] = NICE_RADII,
) -> tuple[float, float]:
    """A range symmetric around 0 that fits `coverage` of the values' sizes,
    snapped to the first of `steps` (0.25, 0.5, 0.75, 1.0) that's large
    enough, as the polar charts pick their radius.

    A quantile rather than the largest value: among thousands of mentions one
    is nearly always near +/-1, which would pin every chart at the full range.
    """
    sizes = np.abs(pd.to_numeric(values, errors="coerce").dropna().to_numpy())
    typical = float(np.quantile(sizes, coverage)) if sizes.size else steps[-1]
    limit = nice_radius(typical, steps)
    return (-limit, limit)


def _beyond_text(low: float, high: float) -> str:
    """How hidden values are described: "beyond ±0.5", or "outside 0 to 1"."""
    if low == -high:
        return tr("beyond ±{limit}", limit=f"{high:g}")
    return tr("outside {low} to {high}", low=f"{low:g}", high=f"{high:g}")


def _add_trend_line(
    figure: go.Figure,
    trend: pd.DataFrame,
    *,
    statistic: str,
    color: str,
    under_color: str,
) -> None:
    """A neutral trend line over a density map: a wide translucent dark
    under-stroke (plotly lines can't have outlines), then the line itself."""
    shared = {
        "x": trend["center"],
        "y": trend["value"],
        "mode": "lines",
        "connectgaps": False,  # sparse bins break the line
        "showlegend": False,
    }
    figure.add_trace(
        go.Scatter(
            **shared,
            line={"color": under_color, "width": 4.5},
            hoverinfo="skip",
            name="trend outline",
        ),
    )
    figure.add_trace(
        go.Scatter(
            **shared,
            line={"color": color, "width": 1.75},
            customdata=trend["n"],
            hovertemplate=(
                f"%{{x|%Y-%m-%d}}: {tr(statistic)} %{{y:+.2f}} "
                "(n = %{customdata:,})<extra></extra>"
            ),
            name="trend",
        ),
    )


def _add_pole_labels(
    figure: go.Figure,
    pole_labels: tuple[str, str],
    *,
    spans_zero: bool,
    beside_title: bool,
    color: str,
    background: str | None = None,
) -> None:
    """Name the value axis's poles on the plot, over the data: just above and
    below the neutral line when there is one, else at the top and bottom edges
    (on the right if an inner title already holds the top-left corner). A
    translucent background keeps them legible over bright regions."""
    negative, positive = pole_labels
    on_right = beside_title and not spans_zero
    for text, above in ((f"▲ {positive}", True), (f"▼ {negative}", False)):
        if spans_zero:
            # Either side of the neutral line, each label pointing away from it.
            placement = {
                "y": 0,
                "yref": "y",
                "yshift": 3 if above else -3,
                "yanchor": "bottom" if above else "top",
            }
        else:
            # Just inside the top and bottom edges.
            placement = {
                "y": 1 if above else 0,
                "yref": "y domain",
                "yshift": -3 if above else 3,
                "yanchor": "top" if above else "bottom",
            }
        figure.add_annotation(
            text=text,
            x=1 if on_right else 0,
            xref="x domain",
            xanchor="right" if on_right else "left",
            xshift=-6 if on_right else 6,
            showarrow=False,
            bgcolor=background,
            borderpad=2,
            font={"size": 11, "color": color},
            **placement,
        )


def _as_hex(color: str) -> str:
    """A plotly color string such as "rgb(13, 8, 135)" (what sample_colorscale
    returns) as hex, via the theme's shared parser."""
    return as_hex(color)


def _readable_on(color: str, theme: Theme) -> str:
    """Black or white, whichever reads better on a plotly or hex color."""
    hex_color = _as_hex(color)
    return max(
        ("#000000", "#ffffff"),
        key=lambda candidate: contrast_ratio(candidate, hex_color),
    )


# -------------------------------------------------------- selected zones


# The axis a timeline's times are on; selections elsewhere (the marginal
# column, a stripe row) are ignored.
TIME_AXIS = "x"


def selection_bounds(selection: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """The zone a box selection on a timeline describes, or None if there isn't one.

    Accepts any of the shapes a Dash callback can receive:

    * selectedData: {"range": {"x": [...], "y": [...]}, "points": [...]}
    * relayoutData: {"selections": [{"type": "rect", "x0", "x1", "y0", "y1"}]},
      which plotly (2.13+) reports for every box selection, including on charts
      whose traces have no selectable points, like a density contour;
    * the graph's figure (e.g. State(graph_id, "figure")), whose
      layout.selections always holds the complete current selection.

    Resizing an existing box reports only the coordinates that changed (e.g.
    {"selections[0].x1": ...}); those return None, so read the figure instead.
    Only selections on the time axis count: a box dragged over a marginal
    column or a stripe row returns None, as no selection.

    Returns {"start", "end"} as UTC timestamps, plus {"low", "high"} for the
    value axis when the selection was a rectangle (None for a time span).
    """
    if not selection:
        return None
    x_range = y_range = None
    if "range" in selection:  # selectedData
        # Only the time axis, x, counts: the marginal column (x2) and the
        # stripe row have their own axes, and a box dragged there would read
        # their values as times.
        ranges = selection["range"]
        x_range = ranges.get(TIME_AXIS)
        y_range = ranges.get("y")
    else:
        layout = selection.get("layout", selection)  # a figure, or relayoutData
        boxes = [
            box
            for box in layout.get("selections") or []
            if box.get("type", "rect") == "rect"
            and {"x0", "x1"} <= set(box)
            and box.get("xref", TIME_AXIS) == TIME_AXIS  # not the marginal
        ]
        if boxes:
            latest = boxes[-1]
            x_range = [latest["x0"], latest["x1"]]
            if {"y0", "y1"} <= set(latest):
                y_range = [latest["y0"], latest["y1"]]
    if not x_range:
        return None
    # Plotly writes each end at whatever precision the drag landed on
    # ("2026-01-05" and "2026-01-01 12:34:56.789"), so the format can differ
    # between the two; ISO 8601 parsing takes each as it comes.
    start, end = sorted(pd.to_datetime(list(x_range), utc=True, format="ISO8601"))
    low = high = None
    if y_range:
        low, high = sorted(float(bound) for bound in y_range)
    return {"start": start, "end": end, "low": low, "high": high}


def rows_in_selection(
    frame: pd.DataFrame,
    selection: Mapping[str, Any] | None,
    *,
    time: str = "published_date",
    value: str | None = None,
) -> pd.DataFrame:
    """The rows of `frame` inside a timeline's selected zone: `time` within the
    selected span and, for rectangles, `value` within the selected range.
    `selection` is selectedData, relayoutData, or the graph's figure (see
    selection_bounds).

    For a regard density timeline, pass the same regard frame (with its time
    column attached) and value=<axis>; the result can go straight to
    RegardReader, attach_texts, or a claims lookup. With no selection, returns
    an empty frame.
    """
    bounds = selection_bounds(selection)
    if bounds is None:
        return frame.iloc[0:0]
    times = pd.to_datetime(frame[time], utc=True)
    inside = (times >= bounds["start"]) & (times <= bounds["end"])
    if value is not None and bounds["low"] is not None:
        inside &= frame[value].between(bounds["low"], bounds["high"])
    return frame[inside.fillna(False).to_numpy()]
