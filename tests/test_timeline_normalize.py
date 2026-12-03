"""Density timelines normalized per time bin, and their collection counts."""

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("plotly")

from sifti.timeline import collected_counts, normalized_grid  # noqa: E402

GRID = np.array(  # value bins down, time bins across
    [
        [2, 0, 1],
        [6, 0, 3],
    ],
)


def test_each_bin_becomes_its_mix_of_values():
    shares = normalized_grid(GRID, "bin")
    assert shares[:, 0].tolist() == [0.25, 0.75]
    assert shares[:, 2].tolist() == [0.25, 0.75]
    assert shares[:, 1].tolist() == [0.0, 0.0]  # nothing in the bin: still nothing


def test_each_bin_becomes_counts_per_item_collected():
    rates = normalized_grid(GRID, "documents", np.array([16, 0, 4]))
    assert rates[:, 0].tolist() == [0.125, 0.375]  # 8 mentions over 16 documents
    assert rates[:, 1].tolist() == [0.0, 0.0]  # no documents: no division
    assert rates[:, 2].tolist() == [0.25, 0.75]
    with pytest.raises(ValueError, match="normalize must be"):
        normalized_grid(GRID, "weeks")


def test_collected_items_are_counted_per_time_bin():
    edges = pd.date_range("2023-10-02", periods=4, freq="7D", tz="UTC")  # 3 weeks
    times = pd.Series(
        [
            "2023-10-02T08:00:00Z",
            "2023-10-05T12:00:00Z",
            "2023-10-20T09:00:00Z",
            "2023-11-30T00:00:00Z",  # after the last bin: left out
            "not a date",  # left out
        ],
    )
    assert collected_counts(times, edges).tolist() == [2, 0, 1]


def test_the_volume_curve_reads_as_items_per_bin():
    from sifti.timeline import volume_curve

    edges = pd.date_range("2023-10-01", periods=11, freq="D", tz="UTC")  # 10 days
    hours = pd.date_range("2023-10-01", "2023-10-10 23:00", freq="h", tz="UTC")
    moments, per_bin = volume_curve(pd.Series(hours), edges)  # 240 evenly
    assert moments[0] >= edges[0] and moments[-1] <= edges[-1]
    assert np.allclose(per_bin, 24, rtol=0.1)  # about 24 a day, ends included
    assert volume_curve(pd.Series(["2023-10-02"]), edges) is None  # one: no curve
