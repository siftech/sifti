"""Status lists (sifti.status): marked rows, colored by status, with names
shown as code; statuses of the app's own; details; and use in panels."""

import pytest

pytest.importorskip("dash")

from sifti import status as status_module  # noqa: E402
from sifti.status import (  # noqa: E402
    StatusItem,
    StatusList,
    register_status,
    with_code,
)


def classes(component):
    return str(getattr(component, "className", "") or "")


@pytest.fixture
def saved_statuses():
    """Each test changing statuses leaves them as they were."""
    saved = status_module.statuses()
    yield
    status_module._STATUSES.clear()
    status_module._STATUSES.update(saved)


def test_each_row_is_marked_and_classed_by_its_status():
    shown = StatusList(
        [
            StatusItem("certified: the payback is computed", "passed"),
            StatusItem("its unit isn't kWh", "failed"),
            StatusItem("value: 9,100 kWh/year"),
        ],
    )
    rows = shown.children
    assert [row.children[0].children for row in rows] == ["✓", "✗", "·"]
    assert [classes(row).split()[-1] for row in rows] == [
        "sifti-status-passed",
        "sifti-status-failed",
        "sifti-status-neutral",
    ]
    assert "sifti-status-list" in classes(shown)


def test_marks_say_their_status_to_screen_readers():
    (row,) = StatusList([StatusItem("x", "failed")]).children
    mark = row.children[0]
    assert getattr(mark, "aria-label") == "failed" and mark.title == "failed"


def test_marked_lines_read_as_rows_and_unmarked_ones_as_neutral():
    shown = StatusList.from_lines(["✓ done", "✗ `x`: failed", "plain note"])
    statuses = [classes(row).split()[-1] for row in shown.children]
    assert statuses == [
        "sifti-status-passed",
        "sifti-status-failed",
        "sifti-status-neutral",
    ]
    assert StatusItem.from_line("plain note").text == "plain note"


def test_names_are_code_without_their_backticks():
    from dash import html

    parts = with_code("`yearly_savings` doesn't follow its method")
    assert isinstance(parts[0], html.Code) and parts[0].children == "yearly_savings"
    assert parts[1] == " doesn't follow its method"
    assert with_code("no names") == ["no names"]
    unclosed = with_code("a `b c")
    assert unclosed == ["a `b c"], "an unpaired backtick stays text"


def test_nothing_to_list_draws_nothing_unless_told_what_to_say():
    assert StatusList([]) is None
    said = StatusList([], empty="Nothing to check.", id="checks")
    assert said.children == "Nothing to check." and said.id == "checks"
    assert "sifti-status-empty" in classes(said)
    with pytest.raises(ValueError, match="status must be one of"):
        StatusItem("x", "warning")


def test_apps_add_statuses_of_their_own(saved_statuses):
    register_status("warning", mark="!", color="var(--mantine-color-orange-6)")
    (row,) = StatusList([StatusItem("disk nearly full", "warning")]).children
    mark = row.children[0]
    assert mark.children == "!" and mark.style == {
        "color": "var(--mantine-color-orange-6)",
    }
    assert "sifti-status-warning" in classes(row)
    assert StatusItem.from_line("! low disk").status == "warning"  # its mark reads
    register_status("passed", mark="✔")  # change a built-in: only what's given
    assert status_module.statuses()["passed"].label == "passed"
    with pytest.raises(ValueError, match="needs a mark"):
        register_status("pending")


def test_rows_carry_details_and_components():
    from dash import html

    item = StatusItem(
        "`production_kwh`: its unit",
        "failed",
        detail="found `MWh`",
    )
    (row,) = StatusList([item]).children
    detail = row.children[2]
    assert "sifti-status-detail" in classes(detail)
    assert detail.children[1].children == "MWh"  # names as code here too
    link = html.A("the method", href="#method")
    (linked,) = StatusList([StatusItem(link, "passed")]).children
    assert linked.children[1].children is link  # a component, as given


def test_status_lists_sit_in_panels():
    from sifti.dash import Panel

    checks = StatusList([StatusItem("done", "passed")], style={"maxWidth": "40em"})
    assert checks.style == {"maxWidth": "40em"}
    assert Panel(checks, title="Checks") is not None
    assert Panel(StatusList([]), title="Checks") is not None  # nothing inside


def test_a_status_takes_a_named_color(saved_statuses, monkeypatch):
    # An app's palette, registered once (sifti.named_colors), marks its
    # statuses too, switching with the page's light or dark scheme.
    from sifti import named_colors

    monkeypatch.setattr(named_colors, "_COLORS", {})
    named_colors.register_colors({"running": ("#1c7ed6", "#74c0fc")})
    register_status("running", mark="●", color=named_colors.color_variable("running"))
    (row,) = StatusList([StatusItem("planning the next step", "running")]).children
    assert row.children[0].style == {"color": "var(--sifti-color-running)"}
