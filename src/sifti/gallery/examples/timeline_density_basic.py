"""Where scores fall over time, as a density: regard turning negative in
March, then recovering."""

from sifti.dash import WebGraph
from sifti.gallery.samples import published
from sifti.timeline import TimelineDensity


def example():
    return WebGraph(TimelineDensity(published(rows=4000), value="score"))
