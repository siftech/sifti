"""Pin controls: a small button that pins an item in the person's profile
(sifti.profile), to drop into lists, headers, and cards; and a grid column
of them.

    from sifti.pins import PinToggle, pin_column, pin_rows

    PinToggle("statement", "s-81", title="The rebate pays back in four years")

    Grid(
        pin_rows(rows, kind="statement", item_field="id"),
        [pin_column("statement", item_field="id", title_field="text"), ...],
    )

A click pins or unpins at once, in the browser (sifti.js sends it to the
server's pins route; no Dash callback), so it works the same in a grid's
cells. Outlined until pinned, filled once it is; in a grid, an unpinned
row's pin shows only while the row is hovered. With no profile to pin to
(nobody signed in, without session profiles), install_profile's
pins_without_profile says whether the controls are hidden or disabled.

What's on the page is drawn from the store when the page (or the part of it
holding the pins) is drawn: a list an app draws again after pins change
shows them as they are.

A click never reaches a Dash callback by itself. To act on one (redraw a
list of pins, say), put PinEvents() in the layout: once the server has
saved a pin, sifti.js writes it there, as {kind, item, title, on, time},
for the app's callbacks to take as an Input:

    PinEvents()  # once, in the layout

    @callback(Output("pinned-list", "children"), Input(PIN_EVENTS, "data"))
    def show_pins(event):
        ...  # event["on"]: pinned, else unpinned
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from . import profile as profiles
from ._optional import require
from .i18n import tr

PIN_CLASS = "sifti-pin"
# The grid renderer sifti.js registers with Dash AG Grid.
PIN_RENDERER = "SiftiPin"
# PinEvents' store's id, unless given another.
PIN_EVENTS = "sifti-pin-events"
# The attribute by which sifti.js finds each PinEvents store (its id, as
# JSON, so a pattern-matching id works too).
PIN_EVENTS_ATTRIBUTE = "data-sifti-pin-events"


def PinEvents(id: Any = PIN_EVENTS) -> Any:  # noqa: N802, A002  (Dash's names)
    """A store (dcc.Store, `id`) that sifti.js writes each pin change to,
    once the server has saved it, from a PinToggle or a grid's pin column:
    {"kind", "item", "title", "on", "time"} (time in milliseconds, so each
    change is new even when it repeats an earlier one). Put one in the
    layout (or one per page) and take its "data" as a callback's Input. A
    change the server refused (no profile, say) writes nothing."""
    import json

    dash = require("dash", extra="mantine")
    return dash.html.Div(
        dash.dcc.Store(id=id),
        hidden=True,
        className="sifti-pin-events",
        **{PIN_EVENTS_ATTRIBUTE: json.dumps(id, sort_keys=True)},
    )


def PinToggle(  # noqa: N802  (a component, named as Dash's are)
    kind: str,
    item: str,
    *,
    title: str | None = None,
    id: Any = None,  # Dash's own name for component ids
) -> Any:
    """A button pinning (or unpinning) `item` of `kind` (the app's own id,
    opaque to sifti) in the person's profile, its `title` kept with the pin
    (so their list of pins reads without a lookup). Build it in a layout
    function or a callback, so it shows each person's own. None with no
    profile to pin to when pins_without_profile is "hide".

    Arguments: kind: what kind of thing it pins (the app's own name for it); item: the
    item's id (the app's own, opaque to sifti); title: the item's title, kept with the
    pin.
    """
    html = require("dash", extra="mantine").html
    has_profile = profiles.current_owner() is not None
    if not has_profile and profiles.pins_without_profile() == "hide":
        return None
    on = has_profile and profiles.is_pinned(kind, item)
    properties: dict[str, Any] = {
        "type": "button",
        "className": PIN_CLASS,
        "disabled": not has_profile,
        "title": tr("Pinned") if on else tr("Pin"),
        "aria-label": tr("Pin"),
        "aria-pressed": "true" if on else "false",
        "data-sifti-pin-kind": str(kind),
        "data-sifti-pin-item": str(item),
        "data-sifti-pin-on": tr("Pinned"),
        "data-sifti-pin-off": tr("Pin"),
    }
    if title:
        properties["data-sifti-pin-title"] = title
    if id is not None:
        properties["id"] = id
    return html.Button(
        html.Span(className="sifti-pin-icon", **{"aria-hidden": "true"}),
        **properties,
    )


def pin_column(
    kind: str,
    *,
    item_field: str = "id",
    title_field: str | None = None,
    field: str = "pinned",
    header: str = "",
) -> dict[str, Any]:
    """A grid column (sifti.grid) of pin controls for each row's item of
    `kind`: its id in `item_field`, its title in `title_field` (kept with
    the pin), whether it's pinned in `field` (pin_rows sets it). Sorts
    pinned rows together; never filtered."""
    return {
        "field": field,
        "headerName": header,
        "cellRenderer": PIN_RENDERER,
        "cellRendererParams": {
            "kind": str(kind),
            "itemField": item_field,
            "titleField": title_field,
            "onWord": tr("Pinned"),
            "offWord": tr("Pin"),
        },
        "width": 52,
        "maxWidth": 52,
        "resizable": False,
        "filter": False,
        "suppressHeaderMenuButton": True,
        "cellStyle": {"display": "flex", "alignItems": "center"},
    }


def pin_rows(
    rows: Iterable[Any],
    *,
    kind: str,
    item_field: str = "id",
    field: str = "pinned",
) -> list[dict[str, Any]]:
    """Grid rows (dicts, or a DataFrame) with `field` saying whether the
    person has pinned each row's item, for pin_column."""
    from .grid import grid_rows

    pinned = profiles.pinned_items(kind)
    return [
        {**row, field: str(row.get(item_field)) in pinned} for row in grid_rows(rows)
    ]
