"""Claims drifting between two poles over four months: state media on top,
everyone else below, each claim a ribbon whose height is how much it's
heard. The late burst starts on top and spreads below a week later."""

from sifti.dash import WebGraph
from sifti.drift import DriftChart
from sifti.gallery.samples import drift_frames


def example():
    collection, ribbons = drift_frames()
    figure = DriftChart(
        collection,
        ribbons,
        top_label="State media",
        bottom_label="Everyone else",
    )
    return WebGraph(figure)
