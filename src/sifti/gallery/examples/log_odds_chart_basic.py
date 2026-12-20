"""Words one outlet uses more than another: the log odds of each in its
articles against the reference's, dots marking the significant ones."""

from sifti.dash import WebGraph
from sifti.gallery.samples import WORD_COUNTS
from sifti.rank import LogOddsChart


def example():
    figure = LogOddsChart(WORD_COUNTS, name="State TV", reference_name="Wire A")
    return WebGraph(figure)
