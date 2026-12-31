"""sifti.date_slider: a date range slider that drags like any other and
says its range once it's let go."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from sifti import date_slider
from sifti.date_slider import (
    BOX_ATTRIBUTE,
    LABEL_FUNCTION,
    RELEASED,
    DateRangeSlider,
    date_marks,
    date_slider_id,
    released_id,
    released_text,
    released_value,
)

DAY = 86_400
LOW = 1_700_000_000  # 2023-11-14, in UTC


def test_the_slider_drags_shows_dates_and_holds_its_released_range():
    pytest.importorskip("dash_mantine_components")
    box = DateRangeSlider("drift", LOW, LOW + 4 * DAY, step=DAY)
    slider, holder = box.children
    assert slider.id == date_slider_id("drift")
    assert slider.updatemode == "drag"  # it moves as it's dragged
    assert slider.label == {"function": LABEL_FUNCTION}
    assert slider.name == "drift"  # Mantine's hidden input, read by sifti.js
    assert slider.value == [LOW, LOW + 4 * DAY] and slider.step == DAY
    assert [mark["label"] for mark in slider.marks][:2] == ["11/14/23", "11/15/23"]
    assert holder.id == released_id("drift")
    assert released_value(getattr(holder, RELEASED)) == [LOW, LOW + 4 * DAY]
    assert json.loads(getattr(box, BOX_ATTRIBUTE)) == released_id("drift")
    with pytest.raises(TypeError):
        DateRangeSlider("drift", LOW, LOW + DAY, updatemode="mouseup")


def test_a_released_range_reads_back_and_nothing_reads_as_none():
    assert released_value(released_text([LOW, LOW + DAY])) == [LOW, LOW + DAY]
    assert released_text(None) == "" and released_value("") is None
    assert released_value("not json") is None


def test_marks_are_evenly_spaced_utc_dates():
    marks = date_marks(LOW, LOW + 4 * DAY)
    assert [mark["value"] for mark in marks] == [LOW + day * DAY for day in range(5)]
    assert len(date_marks(LOW, LOW, 5)) == 5  # a single moment: still marks


def test_the_browser_side_writes_the_range_once_let_go():
    """sifti.js in a fake page (Node): the label function, and the released
    holder written on pointer or key up, only when the range changed."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node isn't installed")
    script = Path(__file__).parent / "js" / "date_slider.test.js"
    run = subprocess.run(
        [node, str(script)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert run.returncode == 0, run.stderr
    assert run.stdout.strip() == "ok"


def test_the_module_names_no_app():
    text = Path(date_slider.__file__).read_text()
    assert "psymon" not in text.lower()
