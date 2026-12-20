"""Points of one measure against another, a series per group: outlets by
how far they reach and which way they lean."""

from sifti.basic import ScatterChart
from sifti.dash import WebGraph
from sifti.gallery.samples import OUTLETS


def example():
    figure = ScatterChart(OUTLETS, x="reach", y="lean", color="kind")
    return WebGraph(figure)
