"""What frame cells hold (sifti.cells)."""

import pandas as pd
import pytest

from sifti.cells import holds_lists


def test_lists_and_single_values_are_told_apart_by_their_cells():
    assert holds_lists(pd.Series([["a"], None, ("b", "c")], dtype=object))
    assert not holds_lists(pd.Series(["a", None, "b"], dtype=object))
    with pytest.raises(ValueError, match="mixes lists"):
        holds_lists(pd.Series([["a"], "b"], dtype=object), "tags")


def test_types_that_cant_hold_lists_answer_without_reading_cells(monkeypatch):
    import sifti.cells as cells

    def never(value):
        raise AssertionError("a cell was read")

    monkeypatch.setattr(cells, "missing_cell", never)
    for column in (
        pd.Series(["a", "b"], dtype="string"),
        pd.Series([1, 2]),
        pd.Series([1.5, None]),
        pd.Series([True, False]),
        pd.Series(pd.to_datetime(["2026-01-01"])),
    ):
        assert not holds_lists(column)
