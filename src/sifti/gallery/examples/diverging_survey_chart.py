"""The same, from raw answers: analysts' agreement (0 to 1) with each
statement, split into disagree, neutral, and agree."""

from sifti.dash import WebGraph
from sifti.diverging import DivergingSurveyChart
from sifti.gallery.samples import survey


def example():
    figure = DivergingSurveyChart(survey(), category="statement", value="answer")
    return WebGraph(figure)
