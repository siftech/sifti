"""Reading chart clicks in callbacks.

sifti's plotly charts put a list in each point's customdata, the category
first and the chart's other fields after it (each chart's docstring lists them
under "Click data"), so unpacking names them:

    @callback(Output(...), Input("regard-polar", "clickData"))
    def show(click_data):
        category, pole = click_values(click_data) or prevent_update()

Charts also take click_payload=, data of the app's own per category (any
JSON: dicts, lists, strings, numbers), handed back by click_payload:

    RegardPolar(summary, by="subset", click_payload={"RT": {"corpus": "rt-24"}})
    payload = click_payload(click_data)  # {"corpus": "rt-24"} for an RT bar

A flow canvas's clicks (sifti.flows: clickedNode, clickedEdge, clickedPort)
read the same way: click_payload gives the clicked item's `data`, the app's
own, as given to the graph's builder.

Plain Python: no Dash needed to read what Dash sends.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

# The payload rides at the end of customdata, wrapped in a dict with this key,
# so readers can tell it from the chart's own fields.
PAYLOAD_KEY = "sifti_payload"

ClickPayload = Mapping[Any, Any] | Callable[[Any], Any]


def payload_for(click_payload: ClickPayload | None, category: Any) -> Any:
    """A category's payload, computed by a function, or looked up in a
    mapping: by the category as given, then by its text, then by its text in
    any case. Terms and concepts are lowercase in many domains' data ("russia"),
    while keys are naturally written as they read ("Russia"). Keys that
    differ only by case need an exact match: no guessing between them. None
    when there's none."""
    if click_payload is None:
        return None
    if callable(click_payload):
        return click_payload(category)
    if category in click_payload:
        return click_payload[category]
    text = str(category)
    if text in click_payload:
        return click_payload[text]
    folded = [key for key in click_payload if str(key).casefold() == text.casefold()]
    return click_payload[folded[0]] if len(folded) == 1 else None


def with_payloads(
    rows: Iterable[Iterable[Any]],
    categories: Iterable[Any],
    click_payload: ClickPayload | None,
) -> list[list[Any]]:
    """customdata rows, each with its category's payload appended (wrapped,
    so click_values can leave it out). Unchanged without a click_payload."""
    rows = [list(row) for row in rows]
    if click_payload is None:
        return rows
    return [
        [*row, {PAYLOAD_KEY: payload_for(click_payload, category)}]
        for row, category in zip(rows, categories, strict=True)
    ]


def side_payloads(
    side_payload: Mapping[str, Any] | None,
    sides: Sequence[str],
) -> tuple[Any, ...] | None:
    """A two-sided chart's payloads in its sides' order, from a mapping keyed
    by the sides' names (the names given to the chart). None without one. A
    key naming no side raises, so a misspelling can't silently attach
    nothing."""
    if side_payload is None:
        return None
    unknown = sorted(str(key) for key in side_payload if key not in sides)
    if unknown:
        raise ValueError(
            f"side_payload names no side: {', '.join(unknown)}; "
            f"the sides are {', '.join(repr(side) for side in sides)}",
        )
    return tuple(side_payload.get(side) for side in sides)


def same_payload(payload: Any) -> Callable[[Any], Any]:
    """A click_payload giving every point the same payload: e.g. one side's,
    for all of that side's points."""

    def payload_for_any(category: Any) -> Any:
        return payload

    return payload_for_any


def single_payload(
    click_payload: ClickPayload | None,
    side_payload: Mapping[str, Any] | None,
) -> None:
    """A chart carries one kind of payload, so a click returns one."""
    if click_payload is not None and side_payload is not None:
        raise ValueError("give click_payload (per category) or side_payload, not both")


def clicked_point(click_data: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """The first clicked point in a graph's clickData (or hoverData,
    selectedData), or None: before any click, Dash sends None."""
    points = (click_data or {}).get("points") or []
    return dict(points[0]) if points else None


def click_values(click_data: Mapping[str, Any] | None) -> list[Any] | None:
    """The clicked point's customdata, as a list (a lone value becomes a
    one-item list), or None when there's no click or nothing to read. A
    click_payload is left out (click_payload reads it), so unpacking the
    chart's fields works with or without one.

    For sifti's charts, the category comes first, then the fields the
    chart's docstring lists under "Click data": e.g. [category, pole] for
    polar charts, [category, segment label, count, percent] for diverging.
    """
    values = _customdata(click_data)
    if values is None:
        return None
    if values and _is_payload(values[-1]):
        values = values[:-1]
    return values


def click_payload(click_data: Mapping[str, Any] | None) -> Any:
    """The clicked category's click_payload, as given to the chart; None if
    there's no click, or the chart was given none for that category.

    For a flow canvas's click (a node's, an edge's, or a port's: siftflo's
    events carry a `time` and no `points`), the clicked item's `data`, the
    app's own (a port's, its node's), or None.
    """
    if _is_flow_event(click_data):
        return click_data.get("data")
    values = _customdata(click_data)
    if values and _is_payload(values[-1]):
        return values[-1][PAYLOAD_KEY]
    return None


def _customdata(click_data: Mapping[str, Any] | None) -> list[Any] | None:
    point = clicked_point(click_data)
    if point is None or point.get("customdata") is None:
        return None
    values = point["customdata"]
    return list(values) if isinstance(values, (list, tuple)) else [values]


def _is_flow_event(value: Any) -> bool:
    """A flow canvas's click event (siftflo's), not a chart's clickData."""
    return isinstance(value, Mapping) and "time" in value and "points" not in value


def _is_payload(value: Any) -> bool:
    return isinstance(value, Mapping) and set(value) == {PAYLOAD_KEY}
