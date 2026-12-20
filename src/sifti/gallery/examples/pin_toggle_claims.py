"""Pins: a button keeping an item in the person's profile, its title kept
with it (their pins read without a lookup). Pin one, and open the menu's
profile to see it."""

import dash_mantine_components as dmc

from sifti.gallery.samples import CLAIMS
from sifti.pins import PinToggle


def example():
    return dmc.Stack(
        [
            dmc.Group(
                [
                    dmc.Text(claim["claim"]),
                    PinToggle("claim", claim["claim"], title=claim["claim"]),
                ],
                justify="space-between",
            )
            for claim in CLAIMS[:3]
        ],
        maw=520,
    )
