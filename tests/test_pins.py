"""Pin controls (sifti.pins): a button and a grid column pinning items in
the person's profile, drawn as the store says; hidden or disabled with no
profile to pin to."""

import json

import pytest

pytest.importorskip("dash")

from sifti import profile as profiles  # noqa: E402
from sifti.pins import (  # noqa: E402
    PIN_EVENTS,
    PIN_EVENTS_ATTRIBUTE,
    PIN_RENDERER,
    PinEvents,
    PinToggle,
    pin_column,
    pin_rows,
)
from sifti.profile import (  # noqa: E402
    MemoryProfileStore,
    Owner,
    install_profile,
    use_owner,
)

ROSA = Owner("user", "rosa-siftie")


@pytest.fixture(autouse=True)
def installed():
    profiles._reset()
    install_profile(
        _StandInServer(), store=MemoryProfileStore(), session_profiles=False
    )
    yield
    profiles._reset()


def drawn(component):
    return component.to_plotly_json()["props"]


def test_a_pin_toggle_says_whether_its_item_is_pinned():
    with use_owner(ROSA):
        off = drawn(PinToggle("statement", "s-1", title="The rebate pays"))
        profiles.pin("statement", "s-1")
        on = drawn(PinToggle("statement", "s-1"))
    assert off["aria-pressed"] == "false" and on["aria-pressed"] == "true"
    assert off["title"] == "Pin" and on["title"] == "Pinned"
    assert off["data-sifti-pin-kind"] == "statement"
    assert off["data-sifti-pin-item"] == "s-1"
    assert off["data-sifti-pin-title"] == "The rebate pays"
    assert "data-sifti-pin-title" not in on
    assert off["className"] == "sifti-pin" and off["disabled"] is False


def test_with_no_profile_a_pin_toggle_is_hidden_or_disabled():
    with use_owner(None):
        assert PinToggle("statement", "s-1") is None
        profiles._pins_without_profile = "disable"
        disabled = drawn(PinToggle("statement", "s-1"))
    assert disabled["disabled"] is True and disabled["aria-pressed"] == "false"


def test_a_pin_column_and_its_rows():
    pytest.importorskip("dash_ag_grid")
    column = pin_column("statement", item_field="sid", title_field="text")
    assert column["cellRenderer"] == PIN_RENDERER
    assert column["field"] == "pinned" and column["filter"] is False
    params = column["cellRendererParams"]
    assert (params["kind"], params["itemField"], params["titleField"]) == (
        "statement",
        "sid",
        "text",
    )
    rows = [{"sid": "s-1", "text": "One"}, {"sid": "s-2", "text": "Two"}]
    with use_owner(ROSA):
        profiles.pin("statement", "s-2")
        marked = pin_rows(rows, kind="statement", item_field="sid")
    assert [row["pinned"] for row in marked] == [False, True]
    assert rows[0] == {"sid": "s-1", "text": "One"}  # the caller's untouched
    json.dumps(marked)


class _StandInServer:
    def before_request(self, function):
        return function

    def after_request(self, function):
        return function


def test_pin_events_is_a_store_sifti_js_can_find():
    # sifti.js finds each by its attribute, which holds the store's id as
    # JSON, so a pattern-matching id is written to as Dash knows it.
    holder = PinEvents().to_plotly_json()
    assert holder["props"]["hidden"] is True
    assert json.loads(holder["props"][PIN_EVENTS_ATTRIBUTE]) == PIN_EVENTS
    store = holder["props"]["children"].to_plotly_json()
    assert store["type"] == "Store" and store["props"]["id"] == PIN_EVENTS
    matched = {"type": "pins", "name": "side"}
    other = PinEvents(id=matched).to_plotly_json()["props"]
    assert json.loads(other[PIN_EVENTS_ATTRIBUTE]) == matched
    assert other["children"].to_plotly_json()["props"]["id"] == matched
