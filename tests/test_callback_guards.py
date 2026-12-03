"""Callback guards: prevent_update and ensure_action_trigger."""

import types

import pytest

dash = pytest.importorskip("dash")

from sifti.dash import ensure_action_trigger, prevent_update


def triggered_by(trigger, value):
    return guarded(trigger, value)


def guarded(trigger, value, **options):
    """Run ensure_action_trigger as if Dash had called a callback, triggered
    by `trigger` with `value`; returns its result, or "prevented"."""
    real = dash.ctx
    dash.ctx = types.SimpleNamespace(
        triggered_id=trigger,
        triggered=[{"prop_id": "x.value", "value": value}],
    )
    try:
        return ensure_action_trigger(**options)
    except dash.exceptions.PreventUpdate:
        return "prevented"
    finally:
        dash.ctx = real


GRID = {"type": "grid", "index": 4}


def test_real_actions_return_their_trigger():
    assert triggered_by(GRID, 1) == GRID  # a click
    assert triggered_by(GRID, {"value": 2}) == GRID  # a menu choice
    assert triggered_by(GRID, False) == GRID  # a switch turned off: an action


def test_drawing_and_untouched_controls_are_stopped():
    assert triggered_by(None, 1) == "prevented"  # nothing triggered it
    assert triggered_by(GRID, None) == "prevented"  # drawn, never touched
    assert triggered_by(GRID, 0) == "prevented"  # a button never clicked
    assert triggered_by(GRID, []) == "prevented"  # nothing selected yet


def test_zero_and_empty_can_be_real_choices():
    assert guarded(GRID, 0, allow_zero=True) == GRID  # a slider moved to 0
    assert guarded(GRID, [], allow_empty=True) == GRID  # a selection cleared


def test_prevent_update_raises_dashs_own_exception():
    with pytest.raises(dash.exceptions.PreventUpdate):
        prevent_update()
