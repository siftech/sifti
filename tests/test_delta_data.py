"""Data handling behind DeltaChart (plain pandas; no drawing)."""

import pandas as pd
import pytest

pytest.importorskip("plotly")  # sifti's charts need plotly

from sifti.delta import delta_rows

CHANGES = pd.DataFrame(
    {
        "concept": ["russia", "ukraine", "nato", "eu"],
        "mean_score": [-0.50, 0.30, 0.10, 0.20],
        "before": [-0.30, 0.25, 0.10, 0.60],
    },
)


def test_custom_column_names_work_and_input_is_untouched():
    before = CHANGES.copy()
    rows = delta_rows(
        CHANGES,
        category="concept",
        value="mean_score",
        baseline="before",
    )
    pd.testing.assert_frame_equal(CHANGES, before)
    assert rows["category"].tolist() == ["eu", "ukraine", "russia"]  # nato: no change
    assert rows["delta"].tolist() == pytest.approx([-0.40, 0.05, -0.20])


def test_top_keeps_the_largest_changes_in_either_direction():
    rows = delta_rows(
        CHANGES,
        category="concept",
        value="mean_score",
        baseline="before",
        top=2,
    )
    assert sorted(rows["category"]) == ["eu", "russia"]


def test_padded_range_leaves_room_on_both_sides():
    import pandas as pd

    from sifti.delta import padded_range

    assert padded_range(pd.Series([0.1, 0.5]), 0.25) == pytest.approx([0.0, 0.6])
    assert padded_range(pd.Series([0.3, 0.3]), 0.5) == pytest.approx([0.15, 0.45])
    assert padded_range(pd.Series([0.0]), 0.1) == pytest.approx([-0.1, 0.1])


def test_top_keeps_the_highest_ranked_rows_ties_to_the_larger_change():
    from sifti.delta import delta_rows

    data = pd.DataFrame(
        {
            "name": ["big swing", "solid shift", "small", "unranked"],
            "value": [0.45, 0.15, 0.05, 0.9],
            "ref_value": [0.0, 0.0, 0.0, 0.0],
        },
    )
    by_size = delta_rows(
        data,
        category="name",
        value="value",
        baseline="ref_value",
        top=2,
    )
    assert set(by_size["category"]) == {"unranked", "big swing"}
    ranked = delta_rows(
        data,
        category="name",
        value="value",
        baseline="ref_value",
        top=2,
        ranking={"solid shift": 0.12, "big swing": 0.0, "small": 0.0},
    )
    # Highest score first; tied at 0, the larger change; unranked goes last.
    assert set(ranked["category"]) == {"solid shift", "big swing"}
