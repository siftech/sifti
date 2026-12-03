"""Value formatting for property listings (plain Python; no drawing)."""

import datetime

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("plotly")  # sifti's charts need plotly

from sifti.values import format_value, split_inline, value_items


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (12345, "12,345"),
        (np.int64(7), "7"),
        (3.0, "3"),
        (0.123456, "0.123"),
        (4.5678, "4.57"),
        (12345.678, "12,346"),
        (True, "yes"),
        (None, "—"),
        (float("nan"), "—"),
        (pd.NaT, "—"),
        (pd.Timestamp("2026-10-01", tz="UTC"), "2026-10-01"),
        (pd.Timestamp("2026-10-01 14:05", tz="UTC"), "2026-10-01 14:05 UTC"),
        (datetime.date(2014, 12, 13), "2014-12-13"),
        ("RT", "RT"),
    ],
)
def test_values_read_compactly(value, text):
    assert format_value(value) == text


def test_values_split_into_items_and_the_hover_marker_collapses_everything():
    assert value_items(["a", "b"]) == (["a", "b"], False)
    assert value_items(pd.Series([1, 2])) == ([1, 2], False)
    assert value_items("solo") == (["solo"], False)
    assert value_items({"hover": ["a", "b", "c"]}) == (["a", "b", "c"], True)


def test_long_lists_show_a_few_then_the_rest_behind_a_dropdown():
    letters = list("abcdefg")
    assert split_inline(letters, 3) == (["a", "b", "c"], ["d", "e", "f", "g"])
    # One more than max_inline shows in full: a dropdown of one is silly.
    assert split_inline(letters[:4], 3) == (["a", "b", "c", "d"], [])
    assert split_inline(letters[:2], 3, collapse_all=True) == ([], ["a", "b"])
