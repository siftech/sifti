"""Score rings: a ring filled to a 0-to-1 value, colored from a scale, with
its number and band in the middle (ScoreRing), for confidence in ICD 203's
levels (ConfidenceRing) and likelihood in its seven bands (LikelihoodRing).
Re-exported by sifti.mantine; needs the mantine extra.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from ._optional import require
from .theme import Theme, current_theme

dmc = require("dash_mantine_components", extra="mantine")

# ------------------------------------------------------------------- rings

# Bands of a 0-to-1 value: (upper bound, name), rising. A value belongs to the
# first band whose upper bound is above it (so bands include their lower
# bound), and 1 to the last.
Bands = Sequence[tuple[float, str]]

# Confidence, in ICD 203's levels (low, moderate, high: the IC's practice for
# confidence in a judgment's basis, which the directive expresses without
# percentages). Confidence itself stays continuous; the cutoffs between the
# levels, equal thirds, are sifti's choice, not doctrine's.
CONFIDENCE_BANDS: Bands = (
    (1 / 3, "Low"),
    (2 / 3, "Moderate"),
    (1.0, "High"),
)
ICD203_CONFIDENCE_BANDS = CONFIDENCE_BANDS
# Finer steps, sifti's own: confidence in fifths.
CONFIDENCE_QUINTILES: Bands = (
    (0.2, "Low"),
    (0.4, "Moderately low"),
    (0.6, "Moderate"),
    (0.8, "Moderately high"),
    (1.0, "High"),
)

# Likelihood, in ICD 203's seven bands at its fixed cutoffs (section
# D.6.e.(2)), in either row of its terms, which a product mustn't mix.
LIKELIHOOD_TERMS: dict[str, Bands] = {
    "chance": (
        (0.05, "Almost no chance"),
        (0.20, "Very unlikely"),
        (0.45, "Unlikely"),
        (0.55, "Roughly even chance"),
        (0.80, "Likely"),
        (0.95, "Very likely"),
        (1.0, "Almost certain"),
    ),
    "probability": (
        (0.05, "Remote"),
        (0.20, "Highly improbable"),
        (0.45, "Improbable"),
        (0.55, "Roughly even odds"),
        (0.80, "Probable"),
        (0.95, "Highly probable"),
        (1.0, "Nearly certain"),
    ),
}
ICD203_LIKELIHOOD_BANDS = LIKELIHOOD_TERMS["chance"]

# Every band name sifti defines (all reach tr() through band_of, as variables),
# for checks of translation catalogs, which can't find them in the code.
BAND_NAMES = frozenset(
    name
    for bands in (CONFIDENCE_BANDS, CONFIDENCE_QUINTILES, *LIKELIHOOD_TERMS.values())
    for _, name in bands
)
# The least of a ring drawn for a value above 0, so a tiny value is still a
# visible sliver, unlike exactly 0 (its label says the true value).
SMALLEST_VISIBLE = 0.02


def band_of(value: float | None, bands: Bands = CONFIDENCE_BANDS) -> str | None:
    """The name of the band a 0-to-1 value falls in, translated (None for
    a missing value)."""
    from .i18n import tr

    if value is None or value != value:  # None, or NaN
        return None
    for upper, name in bands:
        if value < upper:
            return tr(name)
    return tr(bands[-1][1])


def ScoreRing(  # noqa: N802  (a component, named like one)
    value: float | None,
    *,
    scale: Any = None,
    label: Any = "number",
    number: str = "percent",
    bands: Bands | None = None,
    decimals: int | None = None,
    size: int = 80,
    thickness: int | None = None,
    round_caps: bool = True,
    empty_color: str | None = None,
    tooltip: Any = None,
    name: str | None = None,
    theme: Theme | None = None,
    **props: Any,
) -> Any:
    """A ring filled to a 0-to-1 value, colored from a scale at that value,
    the rest in a quiet gray: 0.1 a sliver, 0.5 half, 1 a full circle.

    value: clipped to 0..1; None shows an empty ring. scale: (position,
    color) stops (sifti.theme: DEFAULT_SCALE, CONFIDENCE_SCALE,
    COLORBLIND_SAFE_SCALE, or your own).
    label, in the middle, from least to most: "number" (just the number, in
    bold: for small rings), "band" (its band's name, from bands), "both" (the
    number, with the band beneath it), "full" (the name, the band, and the
    number: for large rings); or None, text, a component, or a function of
    the value. ("percent" and "value" are "number" with that number form.)
    number: how the number reads: "percent" (73%), "plain" (73), or "value"
    (0.73). decimals: its decimal places (default 0, or 2 for "value").
    empty_color: the unfilled part (default: the theme's grid gray).
    tooltip: text on hover, or True for the name and value ("Score: 73%").
    name: what the value is, for that tooltip. Other keyword arguments (id,
    ...) reach Mantine's RingProgress.

    Arguments: label: what's in the middle: "number", "band" (its band's name), "both",
    or "full" (the name too); bands: the score's bands, (upper bound, name) in order
    (default: sifti's); size: the ring's diameter, in pixels; thickness: the ring's
    thickness, in pixels (default: a tenth of size); round_caps: rounds the filled arc's
    ends.
    """
    from .i18n import tr
    from .theme import DEFAULT_SCALE, color_at

    app = current_theme(theme).app
    missing = value is None or value != value  # None, or NaN
    clipped = None if missing else min(max(float(value), 0.0), 1.0)
    color = color_at(clipped, scale or DEFAULT_SCALE) if clipped is not None else None
    drawn = 0.0 if not clipped else max(clipped, SMALLEST_VISIBLE)
    sections = [{"value": drawn * 100, "color": color}] if drawn else []
    if label in ("percent", "value"):  # the older names: a number form
        label, number = "number", label
    if number not in ("percent", "plain", "value"):
        raise ValueError(f"number is percent, plain, or value; got {number!r}")
    words = _ring_words(clipped, bands, decimals, number)
    words["name"] = name or ""
    if thickness is None:
        thickness = max(3, round(size / 10))  # 8 for the default 80
    # Mantine keeps the label clear of the ring: two thicknesses each side.
    room = max(size - 4 * thickness, size * 0.4)
    center = _ring_center(label, clipped, words, size, room, app)
    ring = dmc.RingProgress(
        sections=sections,
        label=center,
        size=size,
        thickness=thickness,
        roundCaps=round_caps,
        rootColor=empty_color or app.grid,
        className="sifti-score-ring",
        **props,
    )
    if tooltip is True:
        what = name or tr("Score")
        tooltip = (
            tr("{name}: {percent} ({band})", name=what, **_tooltip_words(words))
            if words["band"]
            else tr("{name}: {percent}", name=what, percent=words["percent"])
        )
    if tooltip:
        return dmc.Tooltip(ring, label=tooltip, withArrow=True)
    return ring


def ConfidenceRing(  # noqa: N802
    value: float | None,
    *,
    scale: Any = None,
    bands: Bands = CONFIDENCE_BANDS,
    label: Any = "band",
    tooltip: Any = True,
    name: str | None = None,
    **options: Any,
) -> Any:
    """A ScoreRing for confidence: red, through yellow, to green
    (CONFIDENCE_SCALE), labeled with ICD 203's levels (Low, Moderate, High:
    CONFIDENCE_BANDS), with the exact figure on hover ("Confidence: 73%
    (High)"). bands=CONFIDENCE_QUINTILES gives finer steps. For other sizes:
    label="number" (small; number="plain" for a 0-100 readout), "both" (the
    number with its level), or "full" (large: "Confidence", the number, the
    level). scale=COLORBLIND_SAFE_SCALE reads for everyone. Other options as
    for ScoreRing."""
    from .i18n import tr
    from .theme import CONFIDENCE_SCALE

    return ScoreRing(
        value,
        scale=scale or CONFIDENCE_SCALE,
        bands=bands,
        label=label,
        tooltip=tooltip,
        name=name or tr("Confidence"),
        **options,
    )


def LikelihoodRing(  # noqa: N802
    value: float | None,
    *,
    terms: str = "chance",
    scale: Any = None,
    label: Any = "band",
    tooltip: Any = True,
    name: str | None = None,
    **options: Any,
) -> Any:
    """A ScoreRing for likelihood (of an event, or of a hypothesis being
    true), labeled with ICD 203's seven bands: terms="chance" ("Almost no
    chance" ... "Almost certain") or "probability" ("Remote" ... "Nearly
    certain"), never mixed. Colored on the same scale as confidence: refuted
    in red, roughly even at the amber middle, supported in green. The exact
    figure on hover ("Likelihood: 85% (Very likely)"). Other options as for
    ScoreRing."""
    from .i18n import tr
    from .theme import CONFIDENCE_SCALE

    if terms not in LIKELIHOOD_TERMS:
        raise ValueError(f"terms is chance or probability; got {terms!r}")
    return ScoreRing(
        value,
        scale=scale or CONFIDENCE_SCALE,
        bands=LIKELIHOOD_TERMS[terms],
        label=label,
        tooltip=tooltip,
        name=name or tr("Likelihood"),
        **options,
    )


def _ring_words(
    value: float | None,
    bands: Bands | None,
    decimals: int | None,
    number: str = "percent",
) -> dict[str, str]:
    """A ring's value in words: its number (in the form asked for), its
    percent (for tooltips), and its band."""
    from .i18n import format_number

    if value is None:
        return {"number": "–", "percent": "–", "band": ""}
    places = (2 if number == "value" else 0) if decimals is None else decimals
    percent = format_number(round(value * 100, 0 if decimals is None else decimals))
    shown = {
        "percent": f"{format_number(round(value * 100, places))}%",
        "plain": format_number(round(value * 100, places)),
        "value": format_number(round(value, places)),
    }[number]
    return {
        "number": shown,
        "percent": f"{percent}%",
        "band": (band_of(value, bands) or "") if bands else "",
    }


def _tooltip_words(words: Mapping[str, str]) -> dict[str, str]:
    return {"percent": words["percent"], "band": words["band"]}


def _ring_center(
    label: Any,
    value: float | None,
    words: Mapping[str, str],
    size: int,
    room: float,
    app: Any,
) -> Any:
    """What goes in a ring's middle: lines sized to the ring and fitted to
    the room inside it, the number in bold and never broken, the band and
    name lighter."""
    if label is None:
        return None
    if callable(label) and not hasattr(label, "to_plotly_json"):
        label = label(value)
    if label not in ("number", "band", "both", "full"):
        if isinstance(label, str):
            return _ring_line(label, size * 0.2, 600, app.text, room)
        return label  # a component, as given

    lines = []
    band = words["band"]
    if label == "full" and words["name"]:
        name = words["name"]
        lines.append(_ring_line(name, size * 0.09, 400, app.muted_text, room, 7))
    if label in ("band", "both", "full") and band:
        weight = 700 if label == "band" else 500
        share = 0.14 if label == "band" else 0.11
        lines.append(_ring_line(band, size * share, weight, app.text, room))
    if label in ("number", "both", "full") or not band:
        share = 0.24 if label == "number" else 0.18
        number = words["number"]
        lines.append(
            _ring_line(number, size * share, 700, app.text, room, whole=True),
        )
    if label in ("both", "full") and band:
        lines.append(lines.pop(-2))  # the band beneath the number
    if len(lines) == 1:
        return lines[0]
    return dmc.Stack(lines, gap=0, align="center")


# A character's width, as a share of the font size: generous, for digits
# and bold text, so fitted lines don't spill.
CHARACTER_WIDTH = 0.62


def _ring_line(
    text: str,
    font_size: float,
    weight: int,
    color: str,
    room: float,
    smallest: float = 9,
    *,
    whole: bool = False,
) -> Any:
    """One line of a ring's label: shrunk until its longest word fits in
    `room` pixels (whole=True: the whole line, never broken, for numbers),
    but never smaller than `smallest` pixels."""
    words = [text] if whole else text.split()
    longest = max((len(word) for word in words), default=1)
    fitted = min(font_size, room / (CHARACTER_WIDTH * max(longest, 1)))
    style: dict[str, Any] = {"fontSize": f"{max(fitted, smallest):.0f}px"}
    if whole:
        style["whiteSpace"] = "nowrap"
    return dmc.Text(text, ta="center", fw=weight, c=color, lh=1.1, style=style)
