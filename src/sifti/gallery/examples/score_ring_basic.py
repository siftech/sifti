"""Scores as rings: the number in the middle, the ring filled to match, and
a tooltip naming what it scores."""

import dash_mantine_components as dmc

from sifti.rings import ScoreRing


def example():
    return dmc.Group(
        [
            ScoreRing(0.82, name="Agreement", tooltip=True),
            ScoreRing(0.41, name="Coverage", tooltip=True),
            ScoreRing(None, name="Not scored yet", tooltip=True),
        ],
    )
