"""A ranking with signs: each claim's change in share, the larger first,
colored by which way it moved."""

from sifti.dash import WebGraph
from sifti.gallery.samples import SHARES
from sifti.rank import RankChart


def example():
    changes = SHARES.assign(value=SHARES["value"] - SHARES["ref_value"])
    return WebGraph(RankChart(changes[["name", "value"]], mode="both"))
