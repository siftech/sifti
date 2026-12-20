"""Claims laid out by similarity, as a terrain: each one's height and color
how often it's been heard."""

from sifti.dash import WebGraph
from sifti.gallery.samples import claim_points
from sifti.point_cloud import PointCloudChart


def example():
    figure = PointCloudChart(
        claim_points(),
        height="occurrences",
        color="occurrences",
        label="claim",
        point_id="text_id",
    )
    return WebGraph(figure)
