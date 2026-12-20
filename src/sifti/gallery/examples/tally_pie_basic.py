"""Counts per category as a donut, from a tally."""

from sifti.dash import WebGraph
from sifti.tally import TallyPie


def example():
    figure = TallyPie({"Wire": 312, "State": 188, "Independent": 97})
    return WebGraph(figure)
