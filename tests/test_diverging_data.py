"""Data handling behind the diverging charts (plain pandas; no drawing)."""

import pandas as pd
import pytest

pytest.importorskip("plotly")  # sifti's charts need plotly

from sifti.diverging import balance_order, diverging_counts, diverging_extent
from sifti.theme import DARK, LIGHT, Theme, contrast_ratio

RESPONSES = pd.DataFrame(
    {
        "question": ["q1"] * 4 + ["q2"] * 4,
        "agreement": [0.0, 1 / 3, 0.5, 1.0, 2 / 3, 1.0, 1.0, 0.9],
    },
)


def test_survey_thresholds_are_inclusive_at_the_edges():
    counts = diverging_counts(
        RESPONSES,
        category="question",
        value="agreement",
        low=1 / 3,
        high=2 / 3,
    ).set_index("question")
    # q1: 0.0 and 1/3 negative, 0.5 neutral, 1.0 positive.
    assert counts.loc["q1"].tolist() == [2, 1, 1]
    assert counts.loc["q2"].tolist() == [0, 0, 4]


def test_balance_puts_most_negative_first():
    counts = pd.DataFrame(
        {
            "concept": ["mixed", "against", "for"],
            "n_negative": [2, 5, 0],
            "n_neutral": [1, 0, 1],
            "n_positive": [2, 0, 4],
        },
    )
    assert balance_order(counts, category="concept") == ["against", "mixed", "for"]


def test_extent_is_each_bars_own_reach():
    counts = pd.DataFrame(
        {
            "concept": ["a", "b"],
            "n_negative": [6, 0],
            "n_neutral": [0, 8],
            "n_positive": [4, 2],
        },
    )
    # a reaches 60% left; b reaches 40% neutral-half + 20% positive = 60% right.
    # Combining maxima across bars would give 60 + 40 = 100.
    assert diverging_extent(counts, as_percent=True) == pytest.approx(60)


@pytest.mark.parametrize("app", [LIGHT, DARK], ids=["light", "dark"])
def test_neutral_fill_is_visible_yet_quieter_than_data(app):
    fill = Theme(app=app).neutral_fill
    assert 1.4 < contrast_ratio(fill, app.background) < 3
