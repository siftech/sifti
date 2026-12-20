"""The same counts as one stripe: lengths, easier to compare than a
donut's angles."""

from sifti.dash import WebGraph
from sifti.tally import TallyBar


def example():
    figure = TallyBar({"Wire": 312, "State": 188, "Independent": 97})
    return WebGraph(figure)
