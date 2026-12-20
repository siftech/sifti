"""Horizontal bars, for long labels: the claims by how many documents make
them."""

import pandas as pd

from sifti.basic import BarChart
from sifti.dash import WebGraph
from sifti.gallery.samples import CLAIMS


def example():
    claims = pd.DataFrame(CLAIMS)
    figure = BarChart(claims, x="documents", y="claim", orientation="h")
    return WebGraph(figure)
