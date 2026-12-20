"""An alert, in an accent color for how much it matters."""

import dash_mantine_components as dmc

from sifti.mantine import Alert


def example():
    return dmc.Stack(
        [
            Alert("Translation is running; results will update.", title="Working"),
            Alert("41 documents have no language.", title="Check", c="yellow"),
            Alert("The agreement service didn't answer.", title="Failed", c="red"),
        ],
    )
