"""Confidence in bands: the band's word in the middle (high, medium, low),
in the confidence scale's colors."""

import dash_mantine_components as dmc

from sifti.rings import ConfidenceRing


def example():
    return dmc.Group([ConfidenceRing(score) for score in (0.9, 0.6, 0.25)])
