"""For and against, from a middle line: how coverage regards each concept
(neutral split across the middle)."""

from sifti.dash import WebGraph
from sifti.diverging import DivergingChart
from sifti.gallery.samples import REGARD


def example():
    return WebGraph(DivergingChart(REGARD, category="concept"))
