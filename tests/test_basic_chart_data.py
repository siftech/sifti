"""Data handling behind BarChart and BoxChart (plain pandas; no drawing)."""

import pandas as pd
import pytest

pytest.importorskip("plotly")  # sifti's charts need plotly

from sifti.basic import (
    category_order,
    fitted_size,
    pool_small_categories,
    truncate_label,
)

SCORES = pd.DataFrame(
    {
        "outlet": ["a", "a", "a", "b", "b", "c", "d"],
        "score": [0.9, 0.7, 0.8, -0.5, -0.3, 0.1, 0.2],
    },
)


def test_small_categories_pool_only_when_two_or_more_are_small():
    pooled = pool_small_categories(SCORES, "outlet", min_rows=2)
    assert sorted(pooled["outlet"].unique()) == ["Others", "a", "b"]
    unchanged = pool_small_categories(SCORES, "outlet", min_rows=1)
    assert unchanged is SCORES


def test_order_by_mean_ascending_with_others_last():
    pooled = pool_small_categories(SCORES, "outlet", min_rows=2)
    # Others (mean 0.15) would sort between b and a, but always goes last.
    assert category_order(pooled, "outlet", "score", "mean") == ["b", "a", "Others"]
    assert category_order(SCORES, "outlet", "score", None) == ["a", "b", "c", "d"]


def test_labels_shorten_for_display_only():
    long_names = [
        "Ministry of Foreign Affairs (Russia)",
        "Ministry of Foreign Affairs (Ukraine)",
    ]
    shortened = [truncate_label(name, 20) for name in long_names]
    assert shortened[0] == shortened[1]  # why categories must stay untouched
    assert truncate_label("short", 20) == "short"


def test_width_grows_with_the_number_of_boxes():
    assert fitted_size(10, per_category=20, base=45) == 245
    assert fitted_size(0, per_category=20, base=0) == 50


def test_shortened_ticks_change_only_the_drawn_labels():
    from sifti.basic import shortened_ticks

    names = ["Ministry of Foreign Affairs", "Ministry of Defense", "NATO"]
    ticks = shortened_ticks(names, 12)
    assert ticks["tickvals"] == names  # the categories themselves, untouched
    assert ticks["ticktext"] == ["Ministry of…", "Ministry of…", "NATO"]
    assert shortened_ticks(names, None) == {}  # off
    assert shortened_ticks(["RT", "BBC"], 12) == {}  # nothing to shorten


def test_ols_lines_fit_numbers_and_dates():
    import pandas as pd
    import pytest

    from sifti.basic import ols_line

    ends, heights = ols_line([1, 2, 3, 4], [2, 4, 6, 8])  # y = 2x
    assert ends == [1.0, 4.0] and heights == pytest.approx([2.0, 8.0])
    days = pd.to_datetime(["2024-01-01", "2024-01-03"], utc=True)
    dated_ends, dated_heights = ols_line(days, [0, 10])
    assert dated_ends[0] == days[0] and dated_ends[1] == days[1]
    assert dated_heights == pytest.approx([0.0, 10.0])
    assert ols_line([5, 5, 5], [1, 2, 3]) is None  # one x: no line to fit
    assert ols_line(["a", "b"], [1, 2]) is None  # not numbers or dates
    gappy = ols_line([1, None, 3], [1, 99, 3])  # missing x dropped
    assert gappy[1] == pytest.approx([1.0, 3.0])
