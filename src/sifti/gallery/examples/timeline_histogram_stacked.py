"""Documents over time, stacked by outlet kind, with a stripe of their
totals beneath."""

from sifti.dash import WebGraph
from sifti.gallery.samples import published
from sifti.timeline import TimelineHistogram


def example():
    return WebGraph(TimelineHistogram(published(), color="kind", stripe=True))
