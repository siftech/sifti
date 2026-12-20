"""Change from a baseline: each claim's share of this month's coverage,
from last month's (the dot) to this month's (the arrowhead)."""

from sifti.dash import WebGraph
from sifti.delta import DeltaChart
from sifti.gallery.samples import SHARES


def example():
    return WebGraph(DeltaChart(SHARES))
