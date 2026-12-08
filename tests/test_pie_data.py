"""Slice selection behind TallyPie (plain pandas; no drawing)."""

import pandas as pd
import pytest

pytest.importorskip("plotly")  # sifti's charts need plotly

from sifti.tally import tally_counts, tally_slices
from sifti.theme import STANDARD_DATA, Theme

OUTLETS = pd.Series({"rt": 50, "tass": 20, "bbc": 15, "cnn": 10, "dw": 4, "nyt": 1})


def test_counts_come_from_a_tally_or_from_data_largest_first():
    from_mapping = tally_counts({"b": 1, "a": 3})
    assert from_mapping.index.tolist() == ["a", "b"]
    data = pd.DataFrame({"outlet": ["rt", "bbc", "rt"]})
    # The data path: value_counts gives a Series, which the old code broke on.
    from_data = tally_counts(data=data, value="outlet")
    assert from_data.to_dict() == {"rt": 2, "bbc": 1}


def test_beyond_top_and_under_min_share_fold_into_others():
    slices = tally_slices(OUTLETS, top=3, min_share=0.05)
    assert slices["name"].tolist() == ["rt", "tass", "bbc", "Others (3)"]
    assert slices.iloc[-1]["count"] == 15
    assert slices.iloc[-1]["color"] == STANDARD_DATA.others
    assert len(set(slices["color"][:3])) == 3  # distinct concept colors


def test_explicit_colors_are_never_folded():
    stances = pd.Series({"Agree": 90, "Neutral": 1, "Disagree": 9})
    polarity = Theme().polarity_colors("Disagree", "Neutral", "Agree")
    slices = tally_slices(stances, top=0, min_share=0.5, explicit=polarity)
    assert set(slices["name"]) == {"Agree", "Neutral", "Disagree"}
    assert dict(zip(slices["name"], slices["color"], strict=True)) == polarity


def test_a_single_leftover_keeps_its_own_name():
    slices = tally_slices(OUTLETS.head(4), top=3)
    assert slices["name"].tolist() == ["rt", "tass", "bbc", "cnn"]  # no "Others (1)"
    assert slices.iloc[-1]["color"] == STANDARD_DATA.others
