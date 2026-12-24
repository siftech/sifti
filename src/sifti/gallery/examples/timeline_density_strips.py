"""The same scores with everything around the map: how many were collected
over time in a strip above it (volume), their spread over the whole span in
a column at its right (marginal), and a title inside its corner. The strips
meet the map by default."""

from sifti.dash import WebGraph
from sifti.gallery.samples import published
from sifti.timeline import TimelineDensity


def example():
    figure = TimelineDensity(
        published(rows=4000),
        value="score",
        trend="mean",
        volume=True,
        marginal=True,
        inner_title="Regard",
    )
    return WebGraph(figure)
