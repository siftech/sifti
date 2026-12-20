"""Regions colored by a value: mentions per country, on sifti's own
boundaries (Natural Earth's), in the page's theme."""

from sifti.gallery.samples import MENTIONS
from sifti.geo import ChoroplethMap, MapLayer


def example():
    return ChoroplethMap(
        [MapLayer(MENTIONS, locations="iso3", color="mentions", hover_name="country")],
        title="Mentions by country",
    )
