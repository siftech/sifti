"""Two effects at once: each topic in each country, by its lean and its
reach against the rest, sized by engagement; significant ones outlined."""

from sifti.dash import WebGraph
from sifti.effects import EffectPlane
from sifti.gallery.samples import TOPIC_EFFECTS


def example():
    figure = EffectPlane(
        TOPIC_EFFECTS,
        x="lean",
        y="reach",
        item="country",
        series="topic",
        size="engaged",
        x_significant="lean_significant",
        y_significant="reach_significant",
    )
    return WebGraph(figure)
