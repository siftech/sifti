"""Preset themes beyond sifti's own LIGHT and DARK, ready to use or adapt.

    from sifti.presets import AMBER_ON_BLACK
    from sifti.theme import set_default_theme

    set_default_theme(AMBER_ON_BLACK)

Each is also registered by name, so a theme picker offers it with no setup:
theme_named("amber on black"), theme_names(). To make one of your own, copy
the closest preset and change what differs, e.g.
`Theme(app=replace(NARROW_LIGHT.app, heading_size=18))`.

All of them keep the standard data colors (STANDARD_DATA), so charts mean the same thing
in every theme; only the surroundings change.
"""

from dataclasses import replace

from .theme import (
    ASSISTANT_DARK,
    LIGHT,
    TEAMMATES_DARK,
    AppStyle,
    Theme,
    register_theme,
)

# A black page with yellow text and orange headings. Text is 14.5:1 against
# the black (headings 10.2:1, secondary text about 6:1), comfortably above the
# 4.5:1 readability guideline. Borders and gridlines are deliberately faint.
AMBER_ON_BLACK = Theme(
    app=AppStyle(
        name="amber on black",
        background="#000000",
        surface="#0a0a0a",  # panels: a hair lighter than the page
        text="#ffd23f",  # yellow
        heading="#ff9f1c",  # orange
        muted_text="#a3884b",  # dim gold: descriptions, axis titles
        border="#3d3422",
        grid="#1f1a11",
        marks="#e0a84a",  # single-series marks: amber, no data meaning
        highlight="#c864d7",  # SIFT's light purple, as the dark theme's
        assistant=ASSISTANT_DARK,  # the lighter teal and teammates, as dark's
        teammates=TEAMMATES_DARK,
        font_family='"Inter", "Segoe UI", Roboto, Helvetica, Arial, sans-serif',
        heading_size=16,
        heading_weight=600,
    ),
)

# The light look, in Arial Narrow with bold titles. Arial Narrow comes
# with Microsoft Office and is common on Windows and macOS but not universal,
# so the stack falls back to other condensed faces before plain Arial.
NARROW_LIGHT = Theme(
    app=replace(
        LIGHT,
        name="narrow light",
        font_family=(
            '"Arial Narrow", "Roboto Condensed", "Helvetica Neue Condensed", '
            "Arial, sans-serif"
        ),
        heading_size=16,
        heading_weight=700,  # bold: panel titles, and chart titles too
    ),
)


# Offered by name to theme pickers, after the built-in "light" and "dark".
PRESETS = {"amber on black": AMBER_ON_BLACK, "narrow light": NARROW_LIGHT}
for _name, _theme in PRESETS.items():
    register_theme(_name, _theme)
