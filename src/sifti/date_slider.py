"""A range slider over dates, the same wherever an app uses one.

    from sifti.date_slider import DateRangeSlider, date_slider_id, released_id

    DateRangeSlider("drift", low, high)  # seconds since 1970, in UTC

    @callback(Output(...), Input(released_id("drift"), RELEASED))
    def redraw(released):
        low, high = released_value(released)  # set once it's let go
        ...

The slider moves, and its thumbs show their dates, as it's dragged
(Mantine's `updatemode="drag"`: dash-mantine-components' "mouseup" leaves
the thumbs where they were until the pointer is let go, so dragging showed
nothing at all). Its `value` follows the drag, for a callback that reads it
as State when something else is pressed. A callback that redraws something
slow listens to the released holder instead: written once a drag, a click
on the track, or the arrow keys are let go, and only when the range
changed (sifti.js; no Dash request while it's dragged).

Values are seconds since 1970 (a date slider's thumb label, sifti.js's
`siftiEpochDate`, shows the date, not the seconds), with `marks` dates
labeled evenly along it as m/d/y, in UTC, as an app reads the bounds.
"""

from __future__ import annotations

import datetime
import json
from typing import Any

from . import brand

DATE_SLIDER = "sifti-date-slider"  # the slider's id type
RELEASED_HOLDER = "sifti-date-slider-released"  # its released holder's
RELEASED = "title"  # the released holder's property: the range, as JSON
MARKS = 5  # dates labeled along it, evenly
LABEL_FUNCTION = "siftiEpochDate"  # sifti.js's, in window.dashMantineFunctions
# The attribute sifti.js finds a slider's box by, holding its released
# holder's id (JSON), so it knows where to write.
BOX_ATTRIBUTE = "data-sifti-date-slider"


def date_slider_id(name: str) -> dict[str, str]:
    """The slider's id (for its value, min, max, marks, disabled)."""
    return {"type": DATE_SLIDER, "name": name}


def released_id(name: str) -> dict[str, str]:
    """Its released holder's id: Input(released_id(name), RELEASED)."""
    return {"type": RELEASED_HOLDER, "name": name}


def released_text(value: Any) -> str:
    """A range as the released holder holds it ("" for none)."""
    if not value or len(value) != 2:
        return ""
    return json.dumps([int(value[0]), int(value[1])])


def released_value(text: Any) -> list[int] | None:
    """The released holder's range ([low, high] in seconds), or None."""
    if not text:
        return None
    try:
        low, high = json.loads(text)
        return [int(low), int(high)]
    except (TypeError, ValueError):
        return None


def date_marks(low: int, high: int, marks: int = MARKS) -> list[dict[str, Any]]:
    """`marks` dates labeled evenly from low to high (seconds since 1970), as
    m/d/y in UTC."""
    step = max(int((high - low) / max(marks - 1, 1)), 1)
    return [
        {
            "value": low + index * step,
            "label": datetime.datetime.fromtimestamp(
                low + index * step,
                tz=datetime.UTC,
            ).strftime("%m/%d/%y"),
        }
        for index in range(marks)
    ]


def DateRangeSlider(  # noqa: N802 - a component, named as one
    name: str,
    low: int,
    high: int,
    *,
    value: list[int] | None = None,
    marks: int = MARKS,
    color: str = brand.SIFT_TEAL,
    **slider_props: Any,
) -> Any:
    """A date range slider (see the module's notes) from low to high, in
    seconds since 1970, set to `value` (the whole range if None). Its id is
    date_slider_id(name); its released range is at released_id(name)'s
    RELEASED. Other keyword arguments go to dmc.RangeSlider (step,
    minRange, disabled, w, ...): not updatemode, which is always "drag"."""
    import dash_mantine_components as dmc
    from dash import html

    if "updatemode" in slider_props:
        raise TypeError(
            "a DateRangeSlider always drags (updatemode='drag'); listen to "
            "released_id(name) for the range once it's let go",
        )
    value = list(value) if value else [low, high]
    slider = dmc.RangeSlider(
        id=date_slider_id(name),
        value=value,
        min=low,
        max=high,
        marks=date_marks(low, high, marks),
        label={"function": LABEL_FUNCTION},  # the thumb's date, while dragged
        updatemode="drag",  # it moves as it's dragged
        name=name,  # Mantine's hidden input: sifti.js reads the range from it
        color=color,
        ms="md",
        me="md",
        mb="md",
        **slider_props,
    )
    return html.Div(
        [
            slider,
            html.Div(
                id=released_id(name),
                title=released_text(value),
                style={"display": "none"},
            ),
        ],
        **{BOX_ATTRIBUTE: json.dumps(released_id(name))},
    )
