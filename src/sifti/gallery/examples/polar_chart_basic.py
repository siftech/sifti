"""Shares around a circle, a series per group: each kind of outlet's
documents near each pole."""

from sifti.dash import WebGraph
from sifti.gallery.samples import pole_shares
from sifti.polar import PolarChart


def example():
    figure = PolarChart(pole_shares(), r="share", theta="pole", color="kind")
    return WebGraph(figure)
