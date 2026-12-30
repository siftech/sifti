"""Drift charts: how things drift between two sides over time.

Two poles, one hanging from the ceiling and one rising from the floor, are
two sets of documents (a stance, a category, everyone else); between them,
a ribbon for each thing that drifts (a claim, a topic), day by day:

    DriftChart(
        days,                    # one row per day: what was collected
        ribbons,                 # one row per ribbon and day: its hits
        top_label="RU state media",
        bottom_label="everyone else",
    )

How it reads:

- A ribbon's height compares how common it is on each side, as rates, not
  counts: r = the pole's documents hitting it / the pole's documents, and
  height = (r_top - r_bottom) / (r_top + r_bottom). By the ceiling, only the
  top pole has it; by the floor, only the bottom; at the middle, it's as
  common on either side, whatever the poles' sizes.
- Its thickness: documents hitting it per 1,000 collected
  (measure="proportion"), or per day ("count"); weight="interactions"
  counts interactions (documents weighted by likes, shares, ...) instead.
  impact=True splits each ribbon at its center line, documents below,
  interactions above (lightened): a top half bigger than its bottom half
  drew more than its share of attention.
- A pole's flow: the proportion of its documents hitting any ribbon (or
  their count), drawn from the ceiling down, or from the floor up.
- Everything is smoothed over days with a Gaussian kernel, numerators and
  denominators apart (then divided), heights with a wider kernel than
  thicknesses, so thin ribbons don't jitter.
- Faded: a ribbon its caller marks (a partial sample, say), and any stretch
  where either pole has fewer than `min_documents` in the height kernel's
  window. Hatched: gaps in collection (two or more days with nothing
  collected), never drawn as a dip to zero. A strip under the floor shows
  what was collected each day.
- A span (span=(start, end)): everything is smoothed over every day,
  then drawn between those days, scaled to what's drawn, so the edges
  don't sag for want of the days beyond them. span_of_interest(days)
  suggests one: the days without the thin stretches beyond gaps at either
  end (a few stray documents years early, say).
- Labels: each ribbon has a key number (its legend entry: the number and
  its label); ribbons reaching the right edge are labeled there (two lines,
  then "…", the whole label on hover); those ending earlier show their key
  at their peak. The legend sits above the plot.
- Emphasized: a ribbon its caller marks (one the person pinned, say) is
  outlined in the page's text color, and its label and legend entry are
  bold and starred: emphasis by weight and a glyph, never by color, so the
  ribbons' colors keep meaning what they mean.
- Hovering a ribbon, its legend entry, or its label fades the others
  (sifti.style.set_emphasis, done in the page by sifti.js); clicking a
  legend entry hides or shows its ribbon, and its label with it.

The geometry (drift_geometry) is worked out apart from plotly, so it can be
tested, and drawn by other means, without a figure.

Frames:

- days: a `date` column (or a date index), one row per day (missing days
  count as nothing collected), with `collected`, and for each pole
  `top_total` (its documents), `top_engaged` (those hitting any ribbon),
  `bottom_total`, `bottom_engaged`; and, for weight="interactions" or
  impact=True, the same columns ending `_interactions`.
- ribbons: `date`, `ribbon` (an id), `label` (else the id), `top_hits`,
  `top_total`, `bottom_hits`, `bottom_total` (the poles' documents a
  ribbon could be found in: its own reach), `hits`, `total` (everyone's);
  for interactions, the same ending `_interactions`; optional per ribbon:
  `faded` (true to fade it all), `emphasized` (true to draw it bold),
  `color`.
"""

from __future__ import annotations

import math
import textwrap
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Unpack

import numpy as np
import pandas as pd

from .colors import ConceptColors, assign_concept_colors, current_concept_colors
from .i18n import tr
from .style import (
    StyleKwargs,
    apply_style,
    extend_automatic_margin,
    set_emphasis,
    with_legend_space,
)
from .theme import current_theme, mix, with_alpha

Measure = Literal["proportion", "count"]
Weight = Literal["documents", "interactions"]

# Where things sit, in the chart's own units: the floor at -1, the ceiling
# at 1. A pole's flow reaches at most POLE_REACH in from its edge; ribbons'
# centers stay within the band between (±BAND), so a ribbon never hides
# under a pole's flow and the height scale stays the same day to day.
POLE_REACH = 0.28
BAND = 1 - POLE_REACH - 0.06
RIBBON_MOST = 0.2  # the thickest ribbon's thickness, in the same units
INTERACTIONS_MOST = 2 * RIBBON_MOST  # an impact-mode top half's most (whole)
BANDWIDTH = 2.0  # days: flows and thicknesses
HEIGHT_BANDWIDTH = 7.0  # days: heights, wider so thin ribbons don't jitter
MIN_DOCUMENTS = 10  # in the height kernel's window, on either side
GAP_DAYS = 2  # days running with nothing collected, to be a gap
# span_of_interest: a stretch at either end, beyond a gap, holding less than
# this share of everything collected is trimmed off (stray early or late
# documents), again and again; gaps within what's left stay.
EDGE_SHARE = 0.01
ALIVE = 0.5  # a ribbon is drawn where its smoothed hits in a window reach this
RIGHT_LABEL_WIDTH = 24  # characters on a line of a right-edge label
RIGHT_LABEL_LINES = 2
LABEL_GAP = 0.17  # right-edge labels' least distance apart (two lines), in chart units
OPACITY, FADED_OPACITY = 0.78, 0.3
EMPHASIS_WIDTH = 2  # an emphasized ribbon's outline, in pixels
EMPHASIS_GLYPH = "★"  # before an emphasized ribbon's key
LIGHTENED = 0.55  # how far interactions' fill is mixed toward the page
STRIP_SHARE = 0.16  # the collection strip's share of the plot's height


def smooth(values: Sequence[float] | np.ndarray, bandwidth: float) -> np.ndarray:
    """Daily values smoothed with a Gaussian kernel of `bandwidth` days, as a
    weighted mean of the days around each: NaN days are left out (and given
    the mean of their neighbors), and the kernel is renormalized at the ends,
    so a series doesn't sag where it starts or stops."""
    numbers = np.asarray(values, dtype=float)
    known = ~np.isnan(numbers)
    if numbers.size == 0:
        return numbers
    sigma = max(float(bandwidth), 1e-9)
    reach = int(math.ceil(4 * sigma))
    offsets = np.arange(-reach, reach + 1)
    kernel = np.exp(-0.5 * (offsets / sigma) ** 2)
    total = np.convolve(np.where(known, numbers, 0.0), kernel, mode="full")
    mass = np.convolve(known.astype(float), kernel, mode="full")
    total, mass = (
        total[reach : reach + numbers.size],
        mass[reach : reach + numbers.size],
    )
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(mass > 1e-12, total / mass, np.nan)


def window(bandwidth: float) -> float:
    """How many days a smoothed daily mean stands for: the kernel's
    effective width, so mean x window is about the count in its reach."""
    return math.sqrt(2 * math.pi) * max(float(bandwidth), 1e-9)


def gap_days(collected: np.ndarray, least: int = GAP_DAYS) -> np.ndarray:
    """Which days are in a gap: runs of at least `least` days with nothing
    collected. Shorter quiet spells are just quiet."""
    empty = np.asarray(collected, dtype=float) <= 0
    gaps = np.zeros(empty.size, dtype=bool)
    start = None
    for index, quiet in enumerate([*empty, False]):
        if quiet and start is None:
            start = index
        elif not quiet and start is not None:
            if index - start >= least:
                gaps[start:index] = True
            start = None
    return gaps


def wrap_label(text: str, width: int = RIGHT_LABEL_WIDTH) -> str:
    """A label in at most RIGHT_LABEL_LINES lines of `width` characters, the
    rest cut with "…" (plotly's line breaks)."""
    lines = textwrap.wrap(str(text), width) or [""]
    if len(lines) > RIGHT_LABEL_LINES:
        kept = lines[:RIGHT_LABEL_LINES]
        kept[-1] = kept[-1][: width - 1].rstrip() + "…"
        lines = kept
    return "<br>".join(lines)


@dataclass
class PoleShape:
    """A pole's flow, day by day: its value (a proportion or a count), how
    far in from its edge it reaches (chart units), and for impact mode the
    interactions' reach behind it."""

    side: str
    label: str
    color: str
    values: np.ndarray
    reach: np.ndarray
    interactions_reach: np.ndarray | None = None


@dataclass
class RibbonShape:
    """A ribbon, day by day: its center and its edges (NaN where it isn't
    drawn), its rates on each side, its thickness's value, which days are
    thin (faded), and for impact mode its interactions' upper edge."""

    ribbon: str
    label: str
    key: int
    color: str
    faded: bool
    center: np.ndarray
    lower: np.ndarray
    upper: np.ndarray
    top_rate: np.ndarray
    bottom_rate: np.ndarray
    value: np.ndarray
    thin: np.ndarray
    interactions_upper: np.ndarray | None = None
    interactions_value: np.ndarray | None = None
    peak: int | None = None
    at_end: bool = False
    emphasized: bool = False  # drawn bold: outlined, its label starred

    @property
    def key_text(self) -> str:
        """Its key as labels show it: starred when emphasized."""
        return f"{EMPHASIS_GLYPH} {self.key}" if self.emphasized else str(self.key)


@dataclass
class DriftGeometry:
    """Everything a drift chart draws, in chart units (floor -1, ceiling 1)
    over its days."""

    dates: pd.DatetimeIndex
    gaps: list[tuple[pd.Timestamp, pd.Timestamp]]
    poles: dict[str, PoleShape]
    ribbons: list[RibbonShape]
    collected: np.ndarray
    right_labels: list[tuple[str, float]] = field(default_factory=list)


def _daily(frame: pd.DataFrame, dates: pd.DatetimeIndex) -> pd.DataFrame:
    """A frame's rows on every day (missing days as zeros)."""
    dated = frame.copy()
    if "date" in dated.columns:
        dated = dated.set_index("date")
    dated.index = pd.to_datetime(dated.index).normalize()
    numbers = dated.select_dtypes("number")
    return numbers.groupby(level=0).sum().reindex(dates, fill_value=0)


def _span(days: pd.DataFrame, ribbons: pd.DataFrame) -> pd.DatetimeIndex:
    """Every day from the first to the last either frame has."""
    found = []
    for frame in (days, ribbons):
        if frame is None or frame.empty:
            continue
        values = frame["date"] if "date" in frame.columns else frame.index
        found.append(pd.to_datetime(pd.Series(values)).dt.normalize())
    if not found:
        return pd.DatetimeIndex([])
    every = pd.concat(found)
    return pd.date_range(every.min(), every.max(), freq="D")


def _kept(dates: pd.DatetimeIndex, span: tuple[Any, Any] | None) -> slice:
    """The days of a span (start, end; inclusive, either None for open), as
    a slice of dates: every day without a span, or when none of its days is
    among them."""
    if span is None or len(dates) == 0:
        return slice(None)
    start, end = span
    first = 0 if start is None else int(dates.searchsorted(pd.Timestamp(start)))
    after = (
        len(dates)
        if end is None
        else int(dates.searchsorted(pd.Timestamp(end), side="right"))
    )
    if first >= after:
        return slice(None)
    return slice(first, after)


def span_of_interest(
    days: pd.DataFrame,
    least_share: float = EDGE_SHARE,
) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """The days worth drawing (first, last): every day, less any stretch at
    either end, beyond a gap in collection, holding under least_share of
    everything collected, trimmed again and again (stray documents years
    early or late stretch a chart into hatching). Gaps within what's left
    stay: a meaningful collection can have a few. None for no days."""
    dates = _span(days, None)
    if len(dates) == 0:
        return None
    collected = _column(_daily(days, dates), "collected", "documents")
    gaps = gap_days(collected)
    runs: list[tuple[int, int]] = []  # each stretch between gaps (inclusive)
    start = None
    for index, gap in enumerate([*gaps, True]):
        if not gap and start is None:
            start = index
        elif gap and start is not None:
            runs.append((start, index - 1))
            start = None
    total = float(np.nansum(collected))
    if not runs or total <= 0:
        return dates[0], dates[-1]

    def share(run: tuple[int, int]) -> float:
        return float(np.nansum(collected[run[0] : run[1] + 1])) / total

    while len(runs) > 1:
        if share(runs[0]) < least_share:
            runs.pop(0)
        elif share(runs[-1]) < least_share:
            runs.pop()
        else:
            break
    return dates[runs[0][0]], dates[runs[-1][1]]


def _column(frame: pd.DataFrame, name: str, weight: Weight) -> np.ndarray:
    """A count column, or its interactions' version, as floats (zeros when
    the frame lacks it)."""
    wanted = f"{name}_interactions" if weight == "interactions" else name
    if wanted not in frame.columns:
        if weight == "interactions":
            raise ValueError(
                f"weight='interactions' needs a {wanted!r} column (and impact "
                "mode needs the _interactions columns too)",
            )
        return np.zeros(len(frame))
    return frame[wanted].to_numpy(dtype=float)


def _thickness(
    hits: np.ndarray,
    total: np.ndarray,
    measure: Measure,
    bandwidth: float,
    gaps: np.ndarray,
) -> np.ndarray:
    """A ribbon's (or pole's) daily value: per 1,000 of everything collected
    in its reach, or per day; smoothed, numerators and denominators apart;
    gap days left out of the smoothing and not drawn."""
    hits = np.where(gaps, np.nan, hits)
    smoothed = smooth(hits, bandwidth)
    if measure == "count":
        value = smoothed
    else:
        base = smooth(np.where(gaps, np.nan, total), bandwidth)
        with np.errstate(invalid="ignore", divide="ignore"):
            value = np.where(base > 0, 1000 * smoothed / base, np.nan)
    return np.where(gaps, np.nan, value)


def drift_geometry(
    days: pd.DataFrame,
    ribbons: pd.DataFrame,
    *,
    top_label: str,
    bottom_label: str,
    top_color: str,
    bottom_color: str,
    colors: Mapping[str, str],
    measure: Measure = "proportion",
    weight: Weight = "documents",
    impact: bool = False,
    bandwidth: float = BANDWIDTH,
    height_bandwidth: float = HEIGHT_BANDWIDTH,
    min_documents: float = MIN_DOCUMENTS,
    span: tuple[Any, Any] | None = None,
) -> DriftGeometry:
    """A drift chart's geometry (see the module's notes): the poles' flows,
    each ribbon's center and edges, the gaps, and where labels go. span:
    (start, end), the days drawn (smoothed over every day, scaled to these:
    see the module's notes)."""
    every = _span(days, ribbons)
    daily = _daily(days, every)
    all_gaps = gap_days(_column(daily, "collected", "documents"))
    keep = _kept(every, span)
    dates, gaps = every[keep], all_gaps[keep]
    poles: dict[str, PoleShape] = {}
    flows: dict[str, np.ndarray] = {}
    interaction_flows: dict[str, np.ndarray] = {}
    for side, label, color in (
        ("top", top_label, top_color),
        ("bottom", bottom_label, bottom_color),
    ):
        # Smoothed over every day, then cut to the span's.
        flows[side] = _pole_flow(daily, side, measure, weight, bandwidth, all_gaps)[
            keep
        ]
        if impact:
            interaction_flows[side] = _pole_flow(
                daily, side, measure, "interactions", bandwidth, all_gaps
            )[keep]
        poles[side] = PoleShape(side, label, color, flows[side], flows[side])
    # One scale for both poles (and their interactions), so their flows
    # compare: the largest reaches POLE_REACH.
    most = max(
        (
            float(np.nanmax(values))
            for values in [*flows.values(), *interaction_flows.values()]
            if np.isfinite(values).any()
        ),
        default=0.0,
    )
    scale = POLE_REACH / most if most > 0 else 0.0
    for side, pole in poles.items():
        pole.reach = pole.values * scale
        if impact:
            pole.interactions_reach = interaction_flows[side] * scale

    shapes = _ribbon_shapes(
        ribbons,
        every,
        all_gaps,
        keep=keep,
        colors=colors,
        measure=measure,
        weight=weight,
        impact=impact,
        bandwidth=bandwidth,
        height_bandwidth=height_bandwidth,
        min_documents=min_documents,
    )
    geometry = DriftGeometry(
        dates=dates,
        gaps=_gap_ranges(dates, gaps),
        poles=poles,
        ribbons=shapes,
        collected=np.where(gaps, 0.0, _column(daily, "collected", weight)[keep]),
    )
    geometry.right_labels = _right_labels(shapes)
    return geometry


def _pole_flow(
    daily: pd.DataFrame,
    side: str,
    measure: Measure,
    weight: Weight,
    bandwidth: float,
    gaps: np.ndarray,
) -> np.ndarray:
    """A pole's flow: the share of its documents hitting any ribbon (or
    their count per day), smoothed."""
    engaged = np.where(gaps, np.nan, _column(daily, f"{side}_engaged", weight))
    smoothed = smooth(engaged, bandwidth)
    if measure == "count":
        return np.where(gaps, np.nan, smoothed)
    total = smooth(
        np.where(gaps, np.nan, _column(daily, f"{side}_total", weight)), bandwidth
    )
    with np.errstate(invalid="ignore", divide="ignore"):
        share = np.where(total > 0, smoothed / total, np.nan)
    return np.where(gaps, np.nan, share)


def _ribbon_shapes(
    ribbons: pd.DataFrame,
    dates: pd.DatetimeIndex,
    gaps: np.ndarray,
    *,
    keep: slice = slice(None),
    colors: Mapping[str, str],
    measure: Measure,
    weight: Weight,
    impact: bool,
    bandwidth: float,
    height_bandwidth: float,
    min_documents: float,
) -> list[RibbonShape]:
    """Each ribbon's center and edges, on one thickness scale for all:
    worked out over every day (dates, gaps), then cut to keep's (a span's
    days), and scaled to those."""
    if ribbons is None or ribbons.empty:
        return []
    identities = list(dict.fromkeys(ribbons["ribbon"].astype(str)))
    shapes: list[RibbonShape] = []
    values: list[np.ndarray] = []
    for key, identity in enumerate(identities, start=1):
        rows = ribbons[ribbons["ribbon"].astype(str) == identity]
        daily = _daily(rows.drop(columns=["ribbon"], errors="ignore"), dates)
        label = (
            str(rows["label"].dropna().iloc[0])
            if "label" in rows.columns and rows["label"].notna().any()
            else identity
        )
        faded = bool("faded" in rows.columns and rows["faded"].fillna(False).any())
        emphasized = bool(
            "emphasized" in rows.columns and rows["emphasized"].fillna(False).any(),
        )
        top_rate, bottom_rate, thin = _rates(
            daily, gaps, height_bandwidth, min_documents
        )
        with np.errstate(invalid="ignore", divide="ignore"):
            height = (top_rate - bottom_rate) / (top_rate + bottom_rate)
        value = _thickness(
            _column(daily, "hits", weight),
            _column(daily, "total", weight),
            measure,
            bandwidth,
            gaps,
        )
        # Drawn only where there's something to see: enough hits nearby.
        nearby = smooth(
            np.where(gaps, np.nan, _column(daily, "hits", "documents")), bandwidth
        )
        alive = (nearby * window(bandwidth) >= ALIVE) & np.isfinite(height) & ~gaps
        center = np.where(alive, height * BAND, np.nan)
        interactions_value = (
            _thickness(
                _column(daily, "hits", "interactions"),
                _column(daily, "total", "interactions"),
                measure,
                bandwidth,
                gaps,
            )
            if impact
            else None
        )
        # Cut to the span's days (smoothed over every day, before).
        center = center[keep]
        value = np.where(alive, value, np.nan)[keep]
        shapes.append(
            RibbonShape(
                ribbon=identity,
                label=label,
                key=key,
                color=colors.get(identity, "#888888"),
                faded=faded,
                emphasized=emphasized,
                center=center,
                lower=center.copy(),
                upper=center.copy(),
                top_rate=top_rate[keep],
                bottom_rate=bottom_rate[keep],
                value=value,
                thin=thin[keep],
                interactions_value=(
                    np.where(alive, interactions_value, np.nan)[keep]
                    if interactions_value is not None
                    else None
                ),
            ),
        )
        # One scale, from documents: in impact mode interactions share it
        # (both are per 1,000, or a day), so a claim drawing more than its
        # share of attention shows a bigger top half, up to INTERACTIONS_MOST.
        values.append(value)
    finite = [np.nanmax(series) for series in values if np.isfinite(series).any()]
    most = max(finite, default=0.0)
    scale = RIBBON_MOST / most if most > 0 else 0.0
    last = len(dates[keep]) - 1
    for shape in shapes:
        thickness = np.nan_to_num(shape.value, nan=0.0) * scale
        if impact and shape.interactions_value is not None:
            # Documents below the center line, interactions above, each half
            # as thick as it would be whole.
            shape.lower = shape.center - thickness / 2
            shape.upper = shape.center.copy()
            above = np.minimum(
                np.nan_to_num(shape.interactions_value, nan=0.0) * scale,
                INTERACTIONS_MOST,
            )
            shape.interactions_upper = shape.center + above / 2
        else:
            shape.lower = shape.center - thickness / 2
            shape.upper = shape.center + thickness / 2
        drawn = np.isfinite(shape.center)
        if drawn.any():
            sizes = np.where(drawn, thickness, -1)
            shape.peak = int(np.argmax(sizes))
            # Reaching the right edge: drawn within the last few days.
            shape.at_end = bool(drawn[max(last - 3, 0) :].any())
    return shapes


def _rates(
    daily: pd.DataFrame,
    gaps: np.ndarray,
    bandwidth: float,
    min_documents: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Each pole's rate (its documents hitting the ribbon, over its
    documents in the ribbon's reach), smoothed with the height kernel, and
    which days are thin on either side."""
    rates = []
    thin = np.zeros(len(daily), dtype=bool)
    for side in ("top", "bottom"):
        hits = smooth(
            np.where(gaps, np.nan, _column(daily, f"{side}_hits", "documents")),
            bandwidth,
        )
        total = smooth(
            np.where(gaps, np.nan, _column(daily, f"{side}_total", "documents")),
            bandwidth,
        )
        with np.errstate(invalid="ignore", divide="ignore"):
            rates.append(np.where(total > 0, hits / total, np.nan))
        thin |= ~(np.nan_to_num(total) * window(bandwidth) >= min_documents)
    return rates[0], rates[1], thin


def _gap_ranges(
    dates: pd.DatetimeIndex,
    gaps: np.ndarray,
) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Each gap as (its first day, the day after its last)."""
    ranges = []
    start = None
    for index, gap in enumerate([*gaps, False]):
        if gap and start is None:
            start = index
        elif not gap and start is not None:
            ranges.append((dates[start], dates[index - 1] + pd.Timedelta(days=1)))
            start = None
    return ranges


def _right_labels(shapes: list[RibbonShape]) -> list[tuple[str, float]]:
    """Where ribbons reaching the right edge are labeled: at their last
    center, nudged apart (LABEL_GAP) so none overlap, within the band."""
    wanted = []
    for shape in shapes:
        if not shape.at_end:
            continue
        drawn = np.flatnonzero(np.isfinite(shape.center))
        wanted.append([shape.ribbon, float(shape.center[drawn[-1]])])
    wanted.sort(key=lambda pair: pair[1])
    for index in range(1, len(wanted)):
        wanted[index][1] = max(wanted[index][1], wanted[index - 1][1] + LABEL_GAP)
    if wanted and wanted[-1][1] > BAND + 0.1:
        # Pushed past the top: shift them all down, keeping their gaps.
        shift = wanted[-1][1] - (BAND + 0.1)
        for pair in wanted:
            pair[1] -= shift
    return [(identity, place) for identity, place in wanted]


def _segments(
    dates: pd.DatetimeIndex,
    lower: np.ndarray,
    upper: np.ndarray,
    keep: np.ndarray,
) -> tuple[list[Any], list[Any]]:
    """Filled shapes for each run of days kept and drawn: the upper edge
    forward, the lower back, a gap (None) between shapes."""
    xs: list[Any] = []
    ys: list[Any] = []
    drawn = keep & np.isfinite(lower) & np.isfinite(upper)
    start = None
    for index, on in enumerate([*drawn, False]):
        if on and start is None:
            start = index
        elif not on and start is not None:
            run = range(start, index)
            xs += [dates[i] for i in run] + [dates[i] for i in reversed(run)] + [None]
            ys += [float(upper[i]) for i in run]
            ys += [float(lower[i]) for i in reversed(run)] + [None]
            start = None
    return xs, ys


def DriftChart(  # noqa: N802  (a chart, as sifti's others)
    days: pd.DataFrame,
    ribbons: pd.DataFrame,
    *,
    top_label: str,
    bottom_label: str,
    top_color: str | None = None,
    bottom_color: str | None = None,
    measure: Measure = "proportion",
    weight: Weight = "documents",
    impact: bool = False,
    bandwidth: float = BANDWIDTH,
    height_bandwidth: float = HEIGHT_BANDWIDTH,
    min_documents: float = MIN_DOCUMENTS,
    span: tuple[Any, Any] | None = None,
    events: Sequence[Mapping[str, Any]] = (),
    colors: ConceptColors | None = None,
    unit: str | None = None,
    **style: Unpack[StyleKwargs],
) -> Any:
    """How ribbons drift between two poles over time (see the module's
    notes for the frames, and how it reads).

    top_label, bottom_label: the poles' names; top_color, bottom_color:
    theirs (default: the theme's ink and a gray). measure: "proportion" (per
    1,000 collected, and a pole's flow as a share of its documents) or
    "count" (per day). weight: "documents" or "interactions". impact: each
    ribbon split, documents below, interactions above. bandwidth,
    height_bandwidth: the smoothing kernels, in days. min_documents: fewer
    in either pole's height window fades a stretch. span: (start, end),
    the days drawn (smoothed over every day; span_of_interest suggests
    one). events: {date, text}
    marked by a line and a note at the top. colors: the ribbons' (a
    ribbon's own `color` column wins), else the screen's concept colors,
    else assigned. unit: the word for what's counted (default "documents",
    or "interactions").

    Click data: [ribbon] (a click on a ribbon: its `ribbon` value, as
    sifti.clicks' click_values reads it).

    Arguments: days: each day's collection (date, collected, and each pole's total and
    engaged), as the module's notes describe; ribbons: each ribbon's hits per day and
    pole (date, ribbon, label, top_hits, bottom_hits, and their totals).
    """
    theme = current_theme(style.get("theme"))
    from plotly.subplots import make_subplots  # sifti[charts]

    page = theme.app.background
    top_color = top_color or theme.app.text
    bottom_color = bottom_color or theme.app.muted_text
    palette = _ribbon_colors(ribbons, colors, theme)
    geometry = drift_geometry(
        days,
        ribbons,
        top_label=top_label,
        bottom_label=bottom_label,
        top_color=top_color,
        bottom_color=bottom_color,
        colors=palette,
        measure=measure,
        weight=weight,
        impact=impact,
        bandwidth=bandwidth,
        height_bandwidth=height_bandwidth,
        min_documents=min_documents,
        span=span,
    )
    counted = unit or (
        tr("interactions") if weight == "interactions" else tr("documents")
    )
    figure = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        row_heights=[1 - STRIP_SHARE, STRIP_SHARE],
        vertical_spacing=0.02,
    )
    dates = geometry.dates
    _month_stripes(figure, dates, theme)
    _poles(figure, geometry, page, measure, counted)
    for shape in geometry.ribbons:
        _ribbon(
            figure,
            dates,
            shape,
            page,
            measure,
            counted,
            top_label,
            bottom_label,
            ink=theme.app.text,
        )
    _gaps(figure, geometry, theme)
    _strip(figure, geometry, theme, counted)
    _borders(figure, geometry.dates, theme)
    if len(dates):
        # The dates the data covers, half a day past each end for the strip's
        # outer bars: left to itself, Plotly ran the axis (its ticks, the
        # dashed middle line) on past the last day. The right-edge labels
        # live in the margin, not in the plot.
        half_day = pd.Timedelta(hours=12)
        figure.update_xaxes(range=[dates[0] - half_day, dates[-1] + half_day])
    _labels(figure, geometry, theme)
    _events(figure, events, theme)
    figure.update_yaxes(
        range=[-1.04, 1.04],
        showticklabels=False,
        showgrid=False,
        zeroline=False,
        row=1,
        col=1,
    )
    figure.add_hline(
        y=0,
        line={"color": theme.app.grid, "width": 1, "dash": "dot"},
        row=1,
        col=1,
    )
    figure.update_yaxes(
        showgrid=False,
        zeroline=False,
        title={"text": ""},
        row=2,
        col=1,
    )
    figure.update_xaxes(showgrid=False, row=1, col=1)
    # The legend (each ribbon's key and label) sits above the plot, where the
    # template puts every chart's: below, it ran into the strip's dates.
    figure.update_layout(showlegend=bool(geometry.ribbons), hovermode="closest")
    # Hovering a ribbon, its legend entry, or its label fades the others.
    set_emphasis(figure)
    room = extend_automatic_margin(style, r=170)
    return apply_style(figure, with_legend_space(room, bool(geometry.ribbons)))


def _ribbon_colors(
    ribbons: pd.DataFrame,
    colors: ConceptColors | None,
    theme: Any,
) -> dict[str, str]:
    """Each ribbon's color: its own `color`, else the screen's concept
    colors (by label, so a claim matches itself elsewhere), else assigned."""
    if ribbons is None or ribbons.empty:
        return {}
    named = ribbons.drop_duplicates("ribbon")
    labels = {
        str(row["ribbon"]): str(row.get("label") or row["ribbon"])
        for _, row in named.iterrows()
    }
    concept = current_concept_colors(colors) or assign_concept_colors(
        list(labels.values()),
        theme=theme,
    )
    palette = {identity: concept.color_of(label) for identity, label in labels.items()}
    if "color" in named.columns:
        for _, row in named.iterrows():
            if isinstance(row["color"], str) and row["color"]:
                palette[str(row["ribbon"])] = row["color"]
    return palette


def _month_stripes(figure: Any, dates: pd.DatetimeIndex, theme: Any) -> None:
    """Every other month shaded, behind everything."""
    if len(dates) == 0:
        return
    months = pd.date_range(dates[0].replace(day=1), dates[-1], freq="MS")
    for index, start in enumerate(months):
        if index % 2:
            continue
        figure.add_shape(
            type="rect",
            x0=max(start, dates[0]),
            x1=min(start + pd.offsets.MonthBegin(1), dates[-1] + pd.Timedelta(days=1)),
            y0=0,
            y1=1,
            xref="x",
            yref="paper",  # across both rows
            fillcolor=theme.app.grid,
            opacity=0.35,
            line={"width": 0},
            layer="below",
        )


def _poles(
    figure: Any,
    geometry: DriftGeometry,
    page: str,
    measure: Measure,
    counted: str,
) -> None:
    """Each pole's flow, from its edge inward; in impact mode, interactions
    lightened behind with a dashed edge."""
    dates = geometry.dates
    for side, pole in geometry.poles.items():
        edge = 1.0 if side == "top" else -1.0
        inward = -1.0 if side == "top" else 1.0
        keep = np.ones(len(dates), dtype=bool)
        if pole.interactions_reach is not None:
            inner = edge + inward * pole.interactions_reach
            xs, ys = _segments(dates, np.full(len(dates), edge), inner, keep)
            figure.add_trace(
                _area(
                    xs,
                    ys,
                    mix(pole.color, page, LIGHTENED),
                    line={"color": pole.color, "width": 1, "dash": "dash"},
                    name=f"{pole.label} ({tr('interactions')})",
                ),
                row=1,
                col=1,
            )
        inner = edge + inward * pole.reach
        xs, ys = _segments(dates, np.full(len(dates), edge), inner, keep)
        figure.add_trace(
            _area(xs, ys, with_alpha(pole.color, 0.55), name=pole.label),
            row=1,
            col=1,
        )
        shown = (
            [f"{value:.0%}" if np.isfinite(value) else "" for value in pole.values]
            if measure == "proportion"
            else [f"{value:.1f}" if np.isfinite(value) else "" for value in pole.values]
        )
        figure.add_trace(
            _hover_line(
                dates,
                inner,
                [
                    f"<b>{pole.label}</b><br>{day:%Y-%m-%d}: {text} "
                    + (tr("engaged") if measure == "proportion" else counted)
                    for day, text in zip(dates, shown, strict=True)
                ],
            ),
            row=1,
            col=1,
        )
        figure.add_annotation(
            x=dates[0] if len(dates) else 0,
            y=edge,
            text=f"<b>{pole.label}</b>",
            showarrow=False,
            xanchor="left",
            yanchor="top" if side == "top" else "bottom",
            font={"color": pole.color, "size": 12},
            bgcolor=with_alpha(page, 0.7) if page.startswith("#") else None,
            row=1,
            col=1,
        )


def _ribbon(
    figure: Any,
    dates: pd.DatetimeIndex,
    shape: RibbonShape,
    page: str,
    measure: Measure,
    counted: str,
    top_label: str,
    bottom_label: str,
    *,
    ink: str = "#000000",
) -> None:
    """A ribbon: solid where both poles are thick enough, faded where thin
    (or all faded, if marked); in impact mode, interactions above its
    center, lightened; emphasized, outlined in `ink` (the page's text
    color). One legend entry: its key and label (bold and starred when
    emphasized)."""
    every = np.ones(len(dates), dtype=bool)
    solid = every & ~shape.thin & (not shape.faded)
    name = (
        f"<b>{shape.key_text} · {_short(shape.label)}</b>"
        if shape.emphasized
        else f"{shape.key} · {_short(shape.label)}"
    )
    outline = {"width": EMPHASIS_WIDTH, "color": ink} if shape.emphasized else None
    group = f"ribbon-{shape.key}"
    for keep, opacity, legend in (
        (every, FADED_OPACITY, not solid.any()),
        (solid, OPACITY, bool(solid.any())),
    ):
        if not keep.any():
            continue
        if shape.interactions_upper is not None:
            xs, ys = _segments(dates, shape.center, shape.interactions_upper, keep)
            figure.add_trace(
                _area(
                    xs,
                    ys,
                    with_alpha(mix(shape.color, page, LIGHTENED), opacity),
                    name=name,
                    group=group,
                ),
                row=1,
                col=1,
            )
        xs, ys = _segments(dates, shape.lower, shape.upper, keep)
        figure.add_trace(
            _area(
                xs,
                ys,
                with_alpha(shape.color, opacity),
                name=name,
                group=group,
                legend=legend,
                line=outline,
            ),
            row=1,
            col=1,
        )
    unit = tr("per 1,000") if measure == "proportion" else tr("a day")
    texts = []
    for index, day in enumerate(dates):
        if not np.isfinite(shape.center[index]):
            texts.append("")
            continue
        top = shape.top_rate[index]
        bottom = shape.bottom_rate[index]
        texts.append(
            f"<b>{shape.key_text} · {shape.label}</b><br>{day:%Y-%m-%d}<br>"
            f"{top_label}: {top:.1%} · {bottom_label}: {bottom:.1%}<br>"
            f"{shape.value[index]:.1f} {counted} {unit}"
            + (f" ({tr('thin')})" if shape.thin[index] or shape.faded else ""),
        )
    figure.add_trace(
        _hover_line(dates, shape.center, texts, group=group, ribbon=shape.ribbon),
        row=1,
        col=1,
    )


def _area(
    xs: list[Any],
    ys: list[Any],
    color: str,
    *,
    name: str = "",
    group: str | None = None,
    legend: bool = False,
    line: Mapping[str, Any] | None = None,
) -> Any:
    """A filled shape (or several, None between them), hover left to its
    hover line."""
    import plotly.graph_objects as go

    return go.Scatter(
        x=xs,
        y=ys,
        mode="lines",
        fill="toself",
        fillcolor=color,
        line=dict(line) if line else {"width": 0, "color": color},
        name=name,
        legendgroup=group,
        showlegend=legend,
        hoverinfo="skip",
    )


def _hover_line(
    dates: pd.DatetimeIndex,
    values: np.ndarray,
    texts: list[str],
    *,
    group: str | None = None,
    ribbon: str | None = None,
) -> Any:
    """An invisible line carrying hover text, and its ribbon's identity as
    click data (the ribbon's shapes skip hover, so clicks land here)."""
    import plotly.graph_objects as go

    return go.Scatter(
        x=list(dates),
        y=[float(value) if np.isfinite(value) else None for value in values],
        mode="lines",
        line={"width": 0},
        hovertext=texts,
        hoverinfo="text",
        customdata=None if ribbon is None else [[ribbon]] * len(dates),
        legendgroup=group,
        showlegend=False,
    )


def _gaps(figure: Any, geometry: DriftGeometry, theme: Any) -> None:
    """Gaps in collection, hatched over both rows."""
    import plotly.graph_objects as go

    for start, end in geometry.gaps:
        for row, (low, high) in ((1, (-1.04, 1.04)), (2, (0, None))):
            top = (
                high if high is not None else float(np.nanmax(geometry.collected) or 1)
            )
            figure.add_trace(
                go.Scatter(
                    x=[start, end, end, start, start],
                    y=[low, low, top, top, low],
                    mode="lines",
                    fill="toself",
                    fillcolor="rgba(0,0,0,0)",
                    fillpattern={
                        "shape": "/",
                        "fgcolor": theme.app.muted_text,
                        "size": 8,
                        "solidity": 0.15,
                    },
                    line={"width": 0},
                    hovertext=tr("Nothing collected"),
                    hoverinfo="text",
                    showlegend=False,
                ),
                row=row,
                col=1,
            )


def _strip(figure: Any, geometry: DriftGeometry, theme: Any, counted: str) -> None:
    """What was collected each day, as thin bars under the floor."""
    import plotly.graph_objects as go

    figure.add_trace(
        go.Bar(
            x=list(geometry.dates),
            y=[float(value) for value in geometry.collected],
            marker={"color": theme.app.muted_text, "line": {"width": 0}},
            opacity=0.6,
            hovertemplate=f"%{{x|%Y-%m-%d}}: %{{y:,.0f}} {counted} {tr('collected')}"
            "<extra></extra>",
            showlegend=False,
        ),
        row=2,
        col=1,
    )


def _borders(figure: Any, dates: pd.DatetimeIndex, theme: Any) -> None:
    """Lines in the page's text color (near black, or near white on a dark
    page) along the ceiling and the floor, setting the drift apart from the
    legend above and the collection strip below; and along the strip's
    foot, setting its bars apart from the dates. Each spans the data alone
    (the plot runs on to the right, for the labels): the ceiling and floor
    from the first day to the last, the strip's foot under its bars, half a
    day past each end."""
    if not len(dates):
        return
    line = {"color": theme.app.text, "width": 1}
    for edge in (1, -1):  # the ceiling and the floor
        figure.add_shape(
            type="line",
            x0=dates[0],
            x1=dates[-1],
            y0=edge,
            y1=edge,
            xref="x",
            yref="y",
            line=line,
            layer="above",
        )
    half_day = pd.Timedelta(hours=12)
    figure.add_shape(
        type="line",
        x0=dates[0] - half_day,
        x1=dates[-1] + half_day,
        y0=0,
        y1=0,
        # The strip's own axes (make_subplots' second row: x2 shares x).
        xref="x2",
        yref="y2",
        line=line,
        layer="above",
    )


def _labels(figure: Any, geometry: DriftGeometry, theme: Any) -> None:
    """Right-edge labels for ribbons reaching it; keys at the peaks of
    those ending earlier."""
    if not len(geometry.dates):
        return
    end = geometry.dates[-1]
    by_id = {shape.ribbon: shape for shape in geometry.ribbons}
    for identity, place in geometry.right_labels:
        shape = by_id[identity]
        figure.add_annotation(
            x=end,
            y=place,
            xref="x",
            yref="y",
            text=(
                f"<b>{shape.key_text} {wrap_label(shape.label)}</b>"
                if shape.emphasized
                else f"<b>{shape.key}</b> {wrap_label(shape.label)}"
            ),
            hovertext=shape.label,
            name=f"ribbon-{shape.key}",  # its ribbon's group, for emphasis
            showarrow=False,
            xanchor="left",
            xshift=8,
            align="left",
            font={"color": shape.color, "size": 11},
        )
    for shape in geometry.ribbons:
        if shape.at_end or shape.peak is None:
            continue
        figure.add_annotation(
            x=geometry.dates[shape.peak],
            y=float(shape.upper[shape.peak]),
            text=f"<b>{shape.key_text}</b>",
            hovertext=shape.label,
            name=f"ribbon-{shape.key}",
            showarrow=False,
            yanchor="bottom",
            yshift=2,
            font={"color": shape.color, "size": 11},
        )


def _events(figure: Any, events: Sequence[Mapping[str, Any]], theme: Any) -> None:
    """Each event: a dotted line, and its note at the top."""
    for event in events:
        when = pd.Timestamp(event["date"])
        figure.add_vline(
            x=when,
            line={"color": theme.app.muted_text, "width": 1, "dash": "dot"},
        )
        figure.add_annotation(
            x=when,
            y=1.04,
            xref="x",
            yref="y",
            text=str(event.get("text", "")),
            showarrow=False,
            yanchor="bottom",
            font={"color": theme.app.muted_text, "size": 11},
        )


def _short(text: str, limit: int = 48) -> str:
    """A label for the legend: at most `limit` characters."""
    text = str(text)
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"
