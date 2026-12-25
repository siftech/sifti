"""Delta charts: how a value changed from a baseline, per category.

Each category gets a dot at its baseline value, an arrowhead at its new value,
and a line between them, colored by direction. RegardDelta applies this to
regard: how each concept's mean regard in a subset (one outlet, one period)
differs from a baseline.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Literal, Unpack

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from .basic import SIGNIFICANCE_COLUMN_SPACE, draw_significance, shortened_ticks
from .clicks import (
    ClickPayload,
    same_payload,
    side_payloads,
    single_payload,
    with_payloads,
)
from .findings import Finding, attach_findings
from .glyphs import gathered
from .i18n import tr
from .significance import Mark
from .style import StyleKwargs, apply_style, fit_rows
from .theme import current_theme

# --------------------------------------------------------------- data helpers


def delta_rows(
    data: pd.DataFrame,
    *,
    category: str,
    value: str,
    baseline: str,
    top: int | None = None,
    nonzero: bool = True,
    ranking: Mapping[str, float] | None = None,
) -> pd.DataFrame:
    """Rows to draw, in display order (top of the chart first).

    Returns columns: category, baseline, value, delta. With `top`, keeps the
    largest changes in either direction, or, given `ranking` (a score per
    category, higher kept first; categories without one go last), the
    highest-scoring, ties going to the larger change. Rows are then ordered by
    baseline, highest first. The input is never modified.
    """
    rows = pd.DataFrame(
        {
            "category": data[category].astype(str).to_numpy(),
            "baseline": data[baseline].astype(float).to_numpy(),
            "value": data[value].astype(float).to_numpy(),
        },
    )
    rows = rows.dropna(subset=["baseline", "value"])
    rows["delta"] = rows["value"] - rows["baseline"]
    if nonzero:
        rows = rows[rows["delta"] != 0]
    if top is not None:
        size = rows["delta"].abs()
        score = (
            size
            if ranking is None
            else rows["category"].map(ranking).astype(float).fillna(-np.inf)
        )
        keep = (
            pd.DataFrame({"score": score, "size": size})
            .sort_values(["score", "size"], ascending=False, kind="stable")
            .index[:top]
        )
        rows = rows.loc[keep]
    return rows.sort_values("baseline", ascending=False, kind="stable").reset_index(
        drop=True,
    )


# --------------------------------------------------------------------- charts


def DeltaChart(
    data: pd.DataFrame,
    *,
    category: str = "name",
    value: str = "value",
    baseline: str = "ref_value",
    top: int | None = None,
    nonzero: bool = True,
    percent: bool = False,
    label: Literal["delta", "value"] | None = "delta",
    direction_colors: tuple[str, str] | None = None,
    name: str = "Value",
    baseline_name: str = "Baseline",
    value_range: tuple[float, float] | None = None,
    row_height: int = 17,
    base_height: int = 0,
    max_label_chars: int | None = None,
    pole_labels: tuple[str, str] | None = None,
    marks: Mapping[str, Mark] | None = None,
    findings: list[Finding] | None = None,
    ranking: Mapping[str, float] | None = None,
    click_payload: ClickPayload | None = None,
    side_payload: Mapping[str, Any] | None = None,
    **style: Unpack[StyleKwargs],
) -> go.Figure:
    """Per category, a line from its baseline (dot) to its value (arrowhead).

    * top keeps the largest changes; rows are ordered by baseline, highest
      first.
    * label="delta" writes the change beside each arrow (+0.05), "value" the
      new value, None nothing; labels use the axis's number format.
    * direction_colors is (decrease, increase). The default, red and blue, suits
      measures where higher means more positive, like a regard axis; pass
      other colors for measures where "up" isn't good news.
    * name / baseline_name appear in the hover text.

    max_label_chars shortens the drawn category labels; hover keeps the full
    text. pole_labels=(negative, positive) names the axis's ends on a line
    above the rows: "◀ negative" at the left, "positive ▶" at the right, in
    the decrease and increase colors (a domain's preset fills these in).
    marks={category: Mark} draws sifti's significance dots in a column beside
    the labels (undirected: the arrow shows the direction), and findings are
    recorded on the figure; a domain's preset can fill in both.
    ranking={category: score} decides which rows `top` keeps (higher first),
    instead of the largest changes; RegardDelta's rank_by fills it in.

    Click data: [category, baseline, value, delta], from the arrow or the
    baseline dot alike; click_payload: the app's own data per category, handed
    back by click_payload(click_data). side_payload={name: ..., baseline_name:
    ...} instead gives the arrowheads one payload and the baseline dots the
    other, keyed by the names given here.

    Arguments: value: the column of each category's value now (the arrowhead); nonzero:
    leaves out categories that didn't change; label: "delta" writes the change beside
    each arrow, "value" the new value, None nothing; direction_colors: the colors of
    decreases and increases, (decrease, increase); ranking: a score per category
    deciding which rows `top` keeps (higher first), instead of the largest changes;
    category: the column naming each row's category; name: the value's name, in the
    hover text and as its side's key in side_payload; baseline_name: the baseline's
    name, in the hover text and as its side's key in side_payload.
    """
    # Each point's payload: per category, or per side (arrows / dots).
    single_payload(click_payload, side_payload)
    sides = side_payloads(side_payload, (name, baseline_name))
    arrow_payload = click_payload if sides is None else same_payload(sides[0])
    dot_payload = click_payload if sides is None else same_payload(sides[1])
    theme = current_theme(style.get("theme"))
    rows = delta_rows(
        data,
        category=category,
        value=value,
        baseline=baseline,
        top=top,
        nonzero=nonzero,
        ranking=ranking,
    )
    if rows.empty:
        return apply_style(go.Figure(), style)  # WebGraph shows an empty state

    decrease_color, increase_color = direction_colors or (
        theme.data.negative,
        theme.data.positive,
    )
    number_format = ".1%" if percent else ".2f"
    figure = go.Figure()
    for direction, rising, color, side, pointing in (
        ("decrease", False, decrease_color, "middle left", -90),
        ("increase", True, increase_color, "middle right", 90),
    ):
        moved = rows[(rows["delta"] > 0) == rising]
        if moved.empty:
            continue
        # All of one direction's shafts as a single trace (points paired up,
        # separated by None), and its arrowheads as another: two traces however
        # many rows, which stays fast. (One annotation per arrow brought large
        # charts to a crawl.)
        line_x, line_y = [], []
        for row in moved.itertuples():
            line_x += [row.baseline, row.value, None]
            line_y += [row.category, row.category, None]
        figure.add_trace(
            go.Scatter(
                x=line_x,
                y=line_y,
                mode="lines",
                line={"color": color, "width": 2},
                hoverinfo="skip",
                showlegend=False,
            ),
        )
        if label == "delta":
            texts = [f"{delta:+{number_format}}" for delta in moved["delta"]]
        elif label == "value":
            texts = [f"{number:{number_format}}" for number in moved["value"]]
        else:
            texts = None
        figure.add_trace(
            go.Scatter(
                x=moved["value"],
                y=moved["category"],
                mode="markers+text" if texts else "markers",
                # Plotly's "arrow" symbol is drawn from its tip, so placed at
                # the value it ends exactly there; the older arrow symbols are
                # centered (overshooting the value) or capped with a bar.
                marker={
                    "symbol": "arrow",
                    "angle": pointing,
                    "size": 11,
                    "color": color,
                },
                text=texts,
                textposition=side,
                textfont={"color": color},
                name=direction,
                showlegend=False,
                customdata=with_payloads(
                    moved[["category", "baseline", "value", "delta"]].to_numpy(),
                    moved["category"],
                    arrow_payload,
                ),
                hovertemplate=(
                    "%{customdata[0]}<br>"
                    f"{baseline_name}: %{{customdata[1]:{number_format}}}<br>"
                    f"{name}: %{{customdata[2]:{number_format}}}<br>"
                    f"{tr('change')}: %{{customdata[3]:+{number_format}}}"
                    "<extra></extra>"
                ),
                cliponaxis=False,
            ),
        )
    figure.add_trace(
        go.Scatter(
            x=rows["baseline"],
            y=rows["category"],
            mode="markers",
            marker={"symbol": "circle", "size": 7, "color": theme.app.muted_text},
            name=baseline_name,
            showlegend=False,
            # The same row data as the row's arrow: a click on either end
            # reads the same (it used to have none here).
            customdata=with_payloads(
                rows[["category", "baseline", "value", "delta"]].to_numpy(),
                rows["category"],
                dot_payload,
            ),
            hovertemplate=(
                f"%{{y}}<br>{baseline_name}: %{{x:{number_format}}}<extra></extra>"
            ),
        ),
    )

    # Every row gets its own label and gridline: left to itself, plotly labels
    # only every other category when rows are tight, leaving arrows between
    # gridlines unlabeled.
    categories = rows["category"].astype(str).tolist()
    ticks = shortened_ticks(categories, max_label_chars) or {
        "tickmode": "array",
        "tickvals": categories,
        "ticktext": categories,
    }
    figure.update_layout(
        dragmode=False,
        xaxis={
            # Padded, so number labels beside the outermost arrows aren't cut off.
            "range": (
                list(value_range)
                if value_range
                else padded_range(
                    pd.concat([rows["baseline"], rows["value"]]),
                    LABEL_ROOM if label else ARROW_ROOM,
                )
            ),
            "tickformat": ".0%" if percent else None,
            "zeroline": True,
            "zerolinecolor": theme.app.border,
            "title": None,
        },
        yaxis={
            "categoryorder": "array",
            "categoryarray": rows["category"].tolist()[::-1],  # first row on top
            # Exactly one row-height per row. Left to autorange, plotly pads a
            # scatter axis by 5% of its *length* at each end, so the taller the
            # chart (the more rows), the more dead space above and below.
            "range": [-0.5, len(rows) - 0.5],
            "title": None,
            **ticks,
        },
    )
    drawn = False
    with gathered(figure):
        for name in rows["category"].astype(str):
            mark = (marks or {}).get(name)
            if mark is not None:
                # In a column just left of the plot, beside each row's label.
                drawn |= draw_significance(
                    figure,
                    mark,
                    x=0,
                    y=name,
                    xref="paper",
                    yref="y",
                    dx=-SIGNIFICANCE_COLUMN_SPACE / 2,
                    show_direction=False,
                    show_untested=False,
                    theme=theme,
                )
    if drawn:
        # Invisible ticks push the labels left, opening the column for them.
        figure.update_yaxes(
            ticks="outside",
            ticklen=SIGNIFICANCE_COLUMN_SPACE,
            tickcolor="rgba(0,0,0,0)",
        )
    if findings:
        attach_findings(figure, findings)
    if pole_labels:
        _add_pole_labels(figure, pole_labels, decrease_color, increase_color)
    # A line above the rows for the pole labels (the delta chart has no legend
    # to share it with), added to the height so the rows keep their size.
    style = fit_rows(
        style,
        len(rows),
        row_height,
        extra=base_height,
        legend_on_top=bool(pole_labels),
    )
    return apply_style(figure, style)


def _add_pole_labels(
    figure: go.Figure,
    pole_labels: tuple[str, str],
    negative_color: str,
    positive_color: str,
) -> None:
    """Name the value axis's ends above the rows: "◀ negative" at the left,
    "positive ▶" at the right, each in the color of arrows heading its way."""
    negative, positive = pole_labels
    for text, left, color in (
        (f"◀ {negative}", True, negative_color),
        (f"{positive} ▶", False, positive_color),
    ):
        figure.add_annotation(
            text=text,
            x=0 if left else 1,
            xref="paper",
            xanchor="left" if left else "right",
            y=1,
            yref="paper",
            yanchor="bottom",
            yshift=2,
            showarrow=False,
            font={"size": 11, "color": color},
        )


# How much of the arrows' span to add on each side of the x-axis: room for a
# number label beside the outermost arrows, or just for the arrowheads.
LABEL_ROOM = 0.2
ARROW_ROOM = 0.06


def padded_range(values: pd.Series, room: float) -> list[float]:
    """The values' extent plus `room` (a share of that extent) on each side.
    A zero extent (one value) gets room relative to the value's own size."""
    low, high = float(values.min()), float(values.max())
    span = high - low or abs(high) or 1.0
    return [low - span * room, high + span * room]
