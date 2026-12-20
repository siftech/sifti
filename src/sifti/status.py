"""Status lists: rows each marked (✓ passed, ✗ failed, · neutral, or a status
of the app's own), the mark colored and standing as the row's marker, with
`names` in the text shown as code.

A check's results, what an agent claimed against what was found, a run's
summary: each row says one thing and how it stands.

    StatusList([
        StatusItem("certified: the payback is computed", "passed"),
        StatusItem("`production_kwh`: its unit isn't kWh", "failed",
                   detail="found MWh"),
        StatusItem("value: 9,100 kWh/year"),  # neutral: what it is
    ])

    Panel(StatusList(items, empty="Nothing to check."), title="Checks")

Rows can also be written as marked lines, as a log or record keeps them:

    StatusList.from_lines(["✓ certified: ...", "✗ `x`: failed", "· value: 3"])

register_status adds a status, or changes one, for the whole app:

    register_status("warning", mark="!", color="orange")

The mark is apart from the text, so the text wraps under itself rather than
under the mark, and rows align on the text's first line. Built-in statuses
take their colors from sifti.css (following Mantine's light and dark themes);
a registered status's color is applied directly. Each mark is labeled with its
status, for screen readers. Needs only Dash.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Status:
    """How a status shows: its mark, its color (None: sifti.css colors it,
    for the built-in statuses), and its label, for screen readers."""

    mark: str
    color: str | None = None
    label: str | None = None


_STATUSES: dict[str, Status] = {
    "passed": Status("✓", label="passed"),
    "failed": Status("✗", label="failed"),
    "neutral": Status("·", label="note"),
}
ROW_CLASS = "sifti-status-row"


def register_status(
    name: str,
    *,
    mark: str | None = None,
    color: str | None = None,
    label: str | None = None,
) -> Status:
    """Add a status, or change one, for the whole app: its mark (a new status
    needs one), its color (any CSS color, or a Mantine variable such as
    "var(--mantine-color-orange-6)"), and its label for screen readers
    (default: its name). Only what's given changes. Returns the status."""
    current = _STATUSES.get(name)
    if current is None:
        if mark is None:
            raise ValueError(f"a new status ({name!r}) needs a mark")
        current = Status(mark, label=name)
    changed = Status(
        mark if mark is not None else current.mark,
        color if color is not None else current.color,
        label if label is not None else current.label,
    )
    _STATUSES[name] = changed
    return changed


def statuses() -> dict[str, Status]:
    """The statuses, by name."""
    return dict(_STATUSES)


@dataclass(frozen=True)
class StatusItem:
    """One row: what it says (text, with `names` as code, or a component),
    how it stands (a status's name: "passed", "failed", "neutral" for what
    something is rather than how it went, or one registered), and an
    optional detail, shown dimmed after it."""

    text: Any
    status: str = "neutral"
    detail: Any = None

    def __post_init__(self) -> None:
        if self.status not in _STATUSES:
            allowed = ", ".join(_STATUSES)
            raise ValueError(f"status must be one of {allowed}, not {self.status!r}")

    @classmethod
    def from_line(cls, line: str) -> StatusItem:
        """A marked line ("✗ what failed"); unmarked, a neutral row."""
        mark, _, rest = line.partition(" ")
        for name, status in _STATUSES.items():
            if mark == status.mark:
                return cls(rest, name)
        return cls(line, "neutral")


def with_code(text: str) -> list[Any]:
    """Text whose `names` are code elements, without their backticks: a
    backtick opens a name, the next closes it (an unclosed one stays text)."""
    from dash import html

    pieces = text.split("`")
    if len(pieces) % 2 == 0:  # an odd number of backticks: the last unpaired
        pieces[-2:] = [pieces[-2] + "`" + pieces[-1]]
    parts: list[Any] = []
    for index, piece in enumerate(pieces):
        if piece:
            parts.append(html.Code(piece) if index % 2 else piece)
    return parts


def StatusList(  # noqa: N802  (a component, named as Dash components are)
    items: Sequence[StatusItem],
    *,
    empty: Any = None,
    className: str = "",  # noqa: N803  (Dash's own name)
    **props: Any,
) -> Any:
    """A list of status rows. With no rows: `empty` if given (text, or a
    component), else None, so nothing is drawn (inside a Panel too). Other
    keyword arguments (id, style, ...) reach the list's outer Div.

    Arguments: items: the rows, StatusItems; empty: what to show with no rows (default:
    nothing).
    """
    from dash import html

    classes = " ".join(part for part in ("sifti-status-list", className) if part)
    if not items:
        if empty is None:
            return None
        return html.Div(empty, className=f"{classes} sifti-status-empty", **props)
    return html.Div([_row(item) for item in items], className=classes, **props)


def _row(item: StatusItem) -> Any:
    from dash import html

    status = _STATUSES[item.status]
    mark_style = {"color": status.color} if status.color else None
    text = with_code(item.text) if isinstance(item.text, str) else item.text
    parts = [
        html.Span(
            status.mark,
            className="sifti-status-mark",
            title=status.label or item.status,
            **{"aria-label": status.label or item.status},
            **({"style": mark_style} if mark_style else {}),
        ),
        html.Span(text, className="sifti-status-text"),
    ]
    if item.detail is not None:
        detail = with_code(item.detail) if isinstance(item.detail, str) else item.detail
        parts.append(html.Span(detail, className="sifti-status-detail"))
    return html.Div(parts, className=f"{ROW_CLASS} sifti-status-{item.status}")


def _from_lines(lines: Iterable[str], **keywords: Any) -> Any:
    """A status list from marked lines ("✓ ...", "✗ ...", "· ...")."""
    return StatusList([StatusItem.from_line(line) for line in lines], **keywords)


StatusList.from_lines = _from_lines  # type: ignore[attr-defined]
