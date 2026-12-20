"""A table people can sort, with numbers right-aligned and formatted."""

from sifti.gallery.samples import claim_rows
from sifti.grid import Grid, number_column, text_column


def example():
    return Grid(
        claim_rows(),
        [
            text_column("claim", "Claim"),
            text_column("source", "Source", flex=0.5),
            number_column("documents", "Documents"),
            number_column("confidence", "Confidence", format=".0%"),
        ],
        id="gallery-grid-basic",
    )
