"""SIFT's brand colors, for interfaces that want them: a primary action in
SIFT_DARK, a highlight in SIFT_PURPLE, and so on.

    from sifti.brand import SIFT_DARK, SIFT_PURPLE
    ChatAction("send", "Send", color=SIFT_DARK, primary=True)

Hex values, since sifti's color functions (mix, text_fill) read hex; each
equals the RGB value beside it.
"""

SIFT_PURPLE = "#a000aa"  # rgb(160, 0, 170)
SIFT_LIGHT_PURPLE = "#c864d7"  # rgb(200, 100, 215)
SIFT_TEAL = "#46a0a0"  # rgb(70, 160, 160)
SIFT_DARK = "#123436"  # rgb(18, 52, 54)
SIFT_LIGHT = "#84c8da"  # rgb(132, 200, 218)

# By name, for loops and legends: {"purple": "#a000aa", ...}.
BRAND_COLORS = {
    "purple": SIFT_PURPLE,
    "light purple": SIFT_LIGHT_PURPLE,
    "teal": SIFT_TEAL,
    "dark": SIFT_DARK,
    "light": SIFT_LIGHT,
}
