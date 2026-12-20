"""Bars grouped by a column: each site's visits, month by month."""

from sifti.basic import BarChart
from sifti.dash import WebGraph
from sifti.gallery.samples import VISITS


def example():
    figure = BarChart(VISITS, x="month", y="visits", color="site")
    return WebGraph(figure)
