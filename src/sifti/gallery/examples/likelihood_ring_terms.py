"""Likelihood in words an analyst would use: ICD 203's bands ("Roughly even
chance", "Very likely"), never a made-up percentage."""

import dash_mantine_components as dmc

from sifti.rings import LikelihoodRing


def example():
    return dmc.Group(
        [
            LikelihoodRing(0.15, name="Ceasefire by spring"),
            LikelihoodRing(0.5, name="Corridor reopens"),
            LikelihoodRing(0.88, name="Sanctions renewed"),
        ],
    )
