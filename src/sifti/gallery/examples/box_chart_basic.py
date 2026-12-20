"""Distributions side by side: each kind of outlet's regard scores."""

from sifti.basic import BoxChart
from sifti.dash import WebGraph
from sifti.gallery.samples import scores_by_kind


def example():
    figure = BoxChart(scores_by_kind(), x="kind", y="score")
    return WebGraph(figure)
