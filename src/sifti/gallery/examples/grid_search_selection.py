"""A table with a search box (filtering every column as people type) and
rows to pick, one at a time."""

from sifti.gallery.samples import claim_rows
from sifti.grid import Grid, number_column, text_column


def example():
    return Grid(
        claim_rows(),
        [
            text_column("claim", "Claim"),
            number_column("documents", "Documents"),
        ],
        id="gallery-grid-search",
        row_id="claim",
        search=True,
        search_placeholder="Search the claims",
        selection="single",
    )
