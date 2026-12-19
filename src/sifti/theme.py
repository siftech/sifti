"""Themes: the collaborator's app style plus the standard data style.

* AppStyle belongs to the host app: background, text and heading colors, fonts,
  borders, gridlines. Presets: LIGHT (white/black) and DARK (charcoal).
* DataStyle (STANDARD_DATA) stays the same in every app: red for negative regard
  poles, blue for positive ones, a categorical palette for comparing concepts that
  avoids those hues (and the dark app's orange/yellow), and an "others" gray.

A Theme pairs one of each, so the data looks the same whichever app it sits in.
The one adaptive piece is "neutral" (the midpoint of diverging scales), which is
derived from the app's background so near-zero scores recede on light and dark
pages alike.

No plotly or Dash imports here: this module is plain data and color arithmetic.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

from .poles import pole_axes

_HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")

# How far "neutral" sits from the background toward mid-gray: enough to stay
# faintly visible, little enough to read as "nothing here".
_NEUTRAL_BLEND = 0.15
# Neutral *bar segments* need to stay visible beside red and blue ones, so they
# sit further from the background than the scale midpoint does.
_NEUTRAL_FILL_BLEND = 0.4


# --------------------------------------------------------------- color math


def mix(first: str, second: str, amount: float) -> str:
    """Blend two hex colors: amount 0 gives `first`, 1 gives `second`."""
    first_rgb, second_rgb = _rgb(first), _rgb(second)
    blended = (
        round(channel + (other - channel) * amount)
        for channel, other in zip(first_rgb, second_rgb, strict=True)
    )
    return "#{:02x}{:02x}{:02x}".format(*blended)


def with_alpha(color: str, alpha: float) -> str:
    """A hex color as an rgba() string, e.g. for translucent area fills."""
    red, green, blue = _rgb(color)
    return f"rgba({red},{green},{blue},{alpha})"


def contrast_ratio(first: str, second: str) -> float:
    """WCAG contrast ratio (1 to 21). Graphics need >= 3 to be reliably seen."""
    lighter, darker = sorted(
        (_relative_luminance(first), _relative_luminance(second)),
        reverse=True,
    )
    return (lighter + 0.05) / (darker + 0.05)


_RGB_FUNCTION = re.compile(
    r"rgba?\(\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)",
)


def parse_color(color: str) -> tuple[int, int, int]:
    """A color's red, green, and blue (0-255), from any common form: "#4bb294",
    the short "#4b9", or "rgb(75, 178, 148)" / "rgba(75, 178, 148, 0.5)" (as
    plotly's own palettes write them; alpha is ignored). Color names like
    "teal" aren't supported: they'd need a table of every CSS name."""
    text = color.strip()
    if text.startswith("#") and len(text) in (4, 7):
        digits = text[1:]
        if len(digits) == 3:
            digits = "".join(digit * 2 for digit in digits)  # "#4b9" -> "#44bb99"
        try:
            return (int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16))
        except ValueError:
            pass  # not hex after all: fall through to the error below
    match = _RGB_FUNCTION.match(text)
    if match:
        red, green, blue = (round(float(part)) for part in match.groups())
        return (red, green, blue)
    raise ValueError(
        f'can\'t read color {color!r}: use hex ("#4bb294") or rgb ("rgb(75, 178, '
        f"148)\"); color names aren't supported",
    )


def as_hex(color: str) -> str:
    """Any color parse_color reads, as "#rrggbb"."""
    red, green, blue = parse_color(color)
    return f"#{red:02x}{green:02x}{blue:02x}"


# ------------------------------------------------------------ color scales

# A color scale: (position, color) stops, positions rising from 0 to 1.
ColorScale = Sequence[tuple[float, str]]

# Low to high confidence: crimson, staying red until 0.25, then through
# orange to amber, then a clear green by 0.65, deepening to pine. (Straight
# from crimson to amber turns orange at once; from amber to green, olive.)
CONFIDENCE_SCALE: ColorScale = (
    (0.0, "#b0182c"),
    (0.25, "#d63a33"),
    (0.5, "#e8b923"),
    (0.65, "#43a062"),
    (1.0, "#1e6b45"),
)
# Orange, then sand, then blue: readable with the common color blindnesses,
# where red and green look alike.
COLORBLIND_SAFE_SCALE: ColorScale = (
    (0.0, "#e66101"),
    (0.5, "#d9c38c"),
    (1.0, "#2166ac"),
)
# Light to deep blue: a neutral scale, for scores with no good or bad end.
DEFAULT_SCALE: ColorScale = ((0.0, "#a5d8ff"), (1.0, "#1864ab"))


def color_at(value: float, scale: ColorScale = DEFAULT_SCALE) -> str:
    """The color at `value` (clipped to the scale's ends) on a scale of
    (position, color) stops, as hex, blended in OKLab: perceptually even
    steps, and midway between red and green a clean yellow-orange rather
    than RGB's muddy brown."""
    stops = sorted((float(position), color) for position, color in scale)
    if not stops:
        raise ValueError("a color scale needs at least one stop")
    if value <= stops[0][0]:
        return as_hex(stops[0][1])
    if value >= stops[-1][0]:
        return as_hex(stops[-1][1])
    for (low, low_color), (high, high_color) in zip(stops, stops[1:], strict=False):
        if low <= value <= high:
            share = 0.0 if high == low else (value - low) / (high - low)
            start, end = _oklab(low_color), _oklab(high_color)
            blended = tuple(
                a + (b - a) * share for a, b in zip(start, end, strict=True)
            )
            return _from_oklab(blended)
    return as_hex(stops[-1][1])  # unreachable: the stops cover the value


def _oklab(color: str) -> tuple[float, float, float]:
    """A color in OKLab (Björn Ottosson's perceptual color space)."""
    red, green, blue = (_linear(channel / 255) for channel in parse_color(color))
    l_ = (0.4122214708 * red + 0.5363325363 * green + 0.0514459929 * blue) ** (1 / 3)
    m_ = (0.2119034982 * red + 0.6806995451 * green + 0.1073969566 * blue) ** (1 / 3)
    s_ = (0.0883024619 * red + 0.2817188376 * green + 0.6299787005 * blue) ** (1 / 3)
    return (
        0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
        1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
        0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_,
    )


def _from_oklab(lab: Sequence[float]) -> str:
    lightness, a, b = lab
    l_ = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (lightness - 0.0894841775 * a - 1.2914855480 * b) ** 3
    channels = (
        4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
        -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
        -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_,
    )
    clipped = (min(max(_gamma(channel), 0.0), 1.0) for channel in channels)
    return "#" + "".join(f"{round(channel * 255):02x}" for channel in clipped)


def _linear(channel: float) -> float:
    """sRGB to linear light."""
    if channel <= 0.04045:
        return channel / 12.92
    return ((channel + 0.055) / 1.055) ** 2.4


def _gamma(channel: float) -> float:
    """Linear light to sRGB."""
    if channel <= 0.0031308:
        return 12.92 * channel
    return 1.055 * max(channel, 0.0) ** (1 / 2.4) - 0.055


def _rgb(color: str) -> tuple[int, int, int]:
    return parse_color(color)


def _relative_luminance(color: str) -> float:
    def linear(channel: int) -> float:
        value = channel / 255
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    red, green, blue = (linear(channel) for channel in _rgb(color))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _check_colors(style_name: str, colors: Mapping[str, str]) -> None:
    malformed = [
        f"{role}={color!r}"
        for role, color in colors.items()
        if not isinstance(color, str) or not _HEX_COLOR.match(color)
    ]
    if malformed:
        raise ValueError(f"{style_name}: colors must be '#rrggbb'; got {malformed}")


# Who's looking at what (a flow canvas's attention: rings, and faces with
# initials), beside the person's own highlight. The assistant: SIFT's teal.
# Teammates: six colors, each person keeping theirs (teammate_color, from
# their id), chosen by measure (round 16 on the canvas, “farthest”): each
# at least 16 (CIEDE2000) from every pole, concept, confidence, brand, and
# theme color, with white initials at 4.6:1 or more. Dark pages take lighter
# versions of the same hues (as purple lightens), at 4.5:1 or more against
# the dark panels (charcoal's, since 0.33.0: three lightened a step, each
# within 4.2 of its earlier self), with dark initials.
ASSISTANT_LIGHT = "#46a0a0"  # SIFT teal
ASSISTANT_DARK = "#6db8b8"  # its lighter step, for dark pages
TEAMMATES_LIGHT = (
    "#0a46a2",  # deep blue
    "#753b07",  # brown
    "#505114",  # olive
    "#7c2b50",  # wine
    "#037ac0",  # sky
    "#da1d69",  # raspberry
)
TEAMMATES_DARK = (
    "#24a1fe",  # azure
    "#cd6c18",  # copper
    "#988519",  # mustard
    "#fe1e7d",  # hot pink
    "#9ebee0",  # pale blue
    "#dfacad",  # pale pink
)


@dataclass(frozen=True)
class AppStyle:
    """The host app's look. Collaborators can define their own."""

    name: str
    background: str  # the page charts sit on
    surface: str  # panel and card backgrounds
    text: str
    heading: str
    muted_text: str  # descriptions, axis titles
    border: str
    grid: str  # chart gridlines
    # Single-series marks (a box plot with no color column): a color with no
    # data meaning, so it can't be mistaken for a concept or for "others".
    marks: str
    font_family: str = (
        '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, '
        "sans-serif"
    )
    panel_radius: str = "8px"
    panel_padding: str = "12px 16px"
    # Titles: panel titles at heading_size pixels (chart titles one larger),
    # in heading_weight (CSS: 400 normal, 600 semibold, 700 bold). Chart
    # titles turn bold at 700 and up, since plotly before 5.22 has no
    # in-between weights.
    heading_size: int = 15
    heading_weight: int = 600
    # How strongly the app's own text must stand out on colored fills it sits
    # on, such as label badges (see Theme.text_fill): lower is more vivid.
    fill_contrast: float = 7.0
    # What the app points at from elsewhere on the screen (a flow canvas's
    # highlighted nodes, while a list entry naming them is hovered): SIFT's
    # purple by default (sifti.brand's highlight). Vivid where the concept
    # colors are muted, and neither pole's red or blue, so it reads as
    # "this one, now", never as a data color.
    highlight: str = "#a000aa"
    # The assistant's attention (an AI pointing at nodes), and teammates':
    # see ASSISTANT_LIGHT and TEAMMATES_LIGHT above. Dark themes take the
    # lighter versions.
    assistant: str = ASSISTANT_LIGHT
    teammates: tuple[str, ...] = TEAMMATES_LIGHT

    def __post_init__(self) -> None:
        if self.fill_contrast < 1:
            raise ValueError(
                f"{self.name}: fill_contrast is a contrast ratio, at least 1; "
                f"got {self.fill_contrast}",
            )
        if not 100 <= self.heading_weight <= 900:
            raise ValueError(
                f"{self.name}: heading_weight must be 100-900; "
                f"got {self.heading_weight}",
            )
        if self.heading_size <= 0:
            raise ValueError(
                f"{self.name}: heading_size must be positive; got {self.heading_size}",
            )
        _check_colors(
            self.name,
            {
                "background": self.background,
                "surface": self.surface,
                "text": self.text,
                "heading": self.heading,
                "muted_text": self.muted_text,
                "border": self.border,
                "grid": self.grid,
                "marks": self.marks,
                "highlight": self.highlight,
                "assistant": self.assistant,
                **{
                    f"teammates[{index}]": color
                    for index, color in enumerate(self.teammates)
                },
            },
        )
        if not self.teammates:
            raise ValueError(f"{self.name}: teammates needs at least one color")


LIGHT = AppStyle(
    name="light",
    background="#ffffff",
    surface="#ffffff",
    text="#1f1f1f",
    heading="#111111",
    muted_text="#5f6368",
    border="#d0d4d9",
    grid="#e8eaed",
    marks="#64707d",  # slate
)

# Charcoal, neutral: a near-black page (softer than pure black over long
# sessions), panels a step lighter, near-white text, gray secondary text,
# and slate single-series marks, so color is left to the data. (The amber
# look this replaced lives on as the "amber on black" preset.)
DARK = AppStyle(
    name="dark",
    background="#121212",
    surface="#1c1c1e",  # panels: a step lighter than the page
    text="#e4e4e4",
    heading="#fafafa",
    muted_text="#a1a1a6",  # descriptions, axis titles
    border="#3a3a3c",
    grid="#2a2a2c",
    marks="#8f9baa",  # slate, as the light theme's, a step lighter
    highlight="#c864d7",  # SIFT's light purple: SIFT's purple is too dark here
    assistant=ASSISTANT_DARK,
    teammates=TEAMMATES_DARK,
)


@dataclass(frozen=True)
class DataStyle:
    """The data colors: the same in every app.

    Pole colors read at >= 3:1 against both light and dark pages. Categorical
    colors (and "others") are lighter, so black text on them reads at >= 8:1;
    against a white page they still stand out at about 2.6:1, plenty for
    filled marks like bars, slices, and stripes.
    """

    name: str
    negative: str  # opposed, harmful, victimized
    positive: str  # advocated, helpful, aided
    categorical: tuple[str, ...]  # one per compared concept, in assignment order
    others: str  # overflow concepts and the combined "Others" category
    pinned: Mapping[str, str] = field(default_factory=dict)  # concept -> color
    # Continuous, single-direction quantities such as density. Any plotly
    # colorscale name or list; never used for signed scores (those diverge).
    sequential: str = "Plasma"

    def __post_init__(self) -> None:
        named_colors = {
            "negative": self.negative,
            "positive": self.positive,
            "others": self.others,
        }
        for index, color in enumerate(self.categorical):
            named_colors[f"categorical[{index}]"] = color
        for concept, color in self.pinned.items():
            named_colors[f"pinned[{concept!r}]"] = color
        _check_colors(self.name, named_colors)

        reserved = {self.negative.lower(), self.positive.lower(), self.others.lower()}
        palette = [color.lower() for color in self.categorical]
        if len(set(palette)) != len(palette):
            raise ValueError(f"{self.name}: categorical palette repeats a color")
        # A concept drawn in a pole's color would read as that pole.
        if reserved & set(palette):
            raise ValueError(
                f"{self.name}: categorical palette reuses a pole or 'others' color",
            )
        if reserved & {color.lower() for color in self.pinned.values()}:
            raise ValueError(
                f"{self.name}: a pinned color reuses a pole or 'others' color",
            )


STANDARD_DATA = DataStyle(
    name="standard",
    # Lively and balanced: the same perceived lightness (about 59 of 100), so
    # neither pole looks more emphatic on a diverging scale; over 3:1 against
    # both white and black; and highlights take the theme's own text color at
    # the same 5:1 either way. Vivid enough to stay clearly apart from the
    # muted concept colors.
    negative="#ff4a4a",  # coral red
    positive="#7e7eff",  # periwinkle blue
    # No reds, blues, oranges, or yellows: those carry meaning (poles, dark-app
    # headings). Two tiers, assigned in order: eight light colors, each its hue
    # lightened just enough for black labels to read at >= 8:1 (labels sit on
    # these colors in stripes and donuts); then six deep shades of the same
    # hues, darker and a little grayer, with white labels at >= 4.5:1.
    # Lightness separates the tiers, as hue alone can't fit fourteen distinct
    # colors into the light band. (Deep olive and chartreuse are left out:
    # darkened, they matched deep green and brown.)
    categorical=(
        "#4bb294",  # teal
        "#a09ccb",  # purple
        "#df82b8",  # magenta
        "#7bae5b",  # green
        "#bd9c73",  # brown
        "#a5a567",  # olive
        "#28b9d2",  # cyan
        "#a5b154",  # chartreuse
        "#458170",  # deep teal
        "#75738e",  # deep purple
        "#9b6585",  # deep magenta
        "#617e4e",  # deep green
        "#86735b",  # deep brown
        "#2e808e",  # deep cyan
    ),
    others="#a0a0a0",
)


@dataclass(frozen=True)
class Theme:
    app: AppStyle = LIGHT
    data: DataStyle = STANDARD_DATA

    @property
    def neutral(self) -> str:
        """The diverging midpoint: the app background nudged toward mid-gray."""
        return mix(self.app.background, "#808080", _NEUTRAL_BLEND)

    @property
    def neutral_fill(self) -> str:
        """A visible neutral for filled marks, e.g. neutral segments of a bar."""
        return mix(self.app.background, "#808080", _NEUTRAL_FILL_BLEND)

    def diverging_scale(self) -> list[list[float | str]]:
        """A plotly colorscale for scores from -1 (red) through neutral to +1 (blue)."""
        return [
            [0.0, self.data.negative],
            [0.5, self.neutral],
            [1.0, self.data.positive],
        ]

    def diverging_color(self, value: float) -> str:
        """The color for a score: -1 red, 0 neutral, +1 blue, blended between.

        Values beyond +/-1 are clamped, so amplified scores stay on the scale.
        """
        clamped = max(-1.0, min(1.0, float(value)))
        pole = self.data.negative if clamped < 0 else self.data.positive
        return mix(self.neutral, pole, abs(clamped))

    def text_fill(self, color: str, *, contrast: float | None = None) -> str:
        """`color` as a fill the app's own text reads well on, so text inside
        it (a badge, say) matches the text around it.

        Mixed toward the page background just until the app's text color
        reaches `contrast` against it (default: the app style's
        fill_contrast): lighter tints on light pages, deeper shades on dark
        ones, from the same rule. Chart colors sit at middle lightness so
        they stand out on any page, which makes them poor fills for text.
        """
        target = self.app.fill_contrast if contrast is None else contrast
        for step in range(101):
            candidate = mix(color, self.app.background, step / 100)
            if contrast_ratio(self.app.text, candidate) >= target:
                return candidate
        return self.app.background

    def readable_text_on(self, background: str) -> str:
        """A text color that reads well on `background` (e.g. inside a highlight).

        Prefers the app's own text or background color, falling back to pure
        black or white only when neither reaches 4.5:1, the usual minimum for
        body text.
        """

        def contrast_with_background(color: str) -> float:
            return contrast_ratio(color, background)

        app_choice = max(
            (self.app.text, self.app.background),
            key=contrast_with_background,
        )
        if contrast_with_background(app_choice) >= 4.5:
            return app_choice
        return max(("#000000", "#ffffff"), key=contrast_with_background)

    def polarity_colors(
        self,
        negative: str = "Negative",
        neutral: str = "Neutral",
        positive: str = "Positive",
    ) -> dict[str, str]:
        """Colors for categories that *are* polarities, e.g. survey answers:
        `c=theme.polarity_colors("Disagree", "Neutral", "Agree")`."""
        return {
            negative: self.data.negative,
            neutral: self.neutral_fill,
            positive: self.data.positive,
        }

    def pole_color(self, pole: str) -> str:
        """The negative color for any registered negative pole, the positive
        for any positive (sifti.poles: domains register theirs)."""
        for negative, positive in pole_axes().values():
            if pole == negative:
                return self.data.negative
            if pole == positive:
                return self.data.positive
        raise KeyError(f"unknown pole {pole!r}: register it with sifti.poles")


# ------------------------------------------------------------ the active theme

_default_theme = Theme()
# Per request/thread override, the same pattern as data_validation().
_active_theme: ContextVar[Theme | None] = ContextVar("sifti_theme", default=None)


def set_default_theme(theme: Theme) -> None:
    """Set the app-wide theme, typically once at startup."""
    global _default_theme
    _default_theme = theme


@contextmanager
def use_theme(theme: Theme) -> Iterator[None]:
    """Use `theme` for everything drawn inside the `with` block (this request only)."""
    token = _active_theme.set(theme)
    try:
        yield
    finally:
        _active_theme.reset(token)


def current_theme(theme: Theme | None = None) -> Theme:
    """An explicit `theme` wins, then use_theme() (or the request's user's
    choice, which install_theme sets the same way), then, in a background
    callback, the choice of the user who started it, then the app-wide
    default."""
    if theme is not None:
        return theme
    active = _active_theme.get()
    if active is not None:
        return active
    if _theme_cookie is not None:  # users choose themes in this app
        chosen = _named_themes.get(
            _profile_theme() or _name_from_callback_cookie() or ""
        )
        if chosen is not None:
            return chosen
    return _default_theme


def teammate_color(person_id: str, theme: Theme | None = None) -> str:
    """A teammate's color in `theme` (the current one by default): one of its
    teammates' colors, chosen by their id, so a person keeps the same color
    in every session (and its lighter version on dark pages)."""
    import hashlib

    colors = current_theme(theme).app.teammates
    digest = hashlib.sha256(str(person_id).encode("utf-8")).hexdigest()
    return colors[int(digest[:8], 16) % len(colors)]


# ----------------------------------------------------- themes by name

# Themes a picker can offer, by name: the two presets to start with.
_named_themes: dict[str, Theme] = {"light": Theme(app=LIGHT), "dark": Theme(app=DARK)}


def register_theme(name: str, theme: Theme) -> None:
    """Offer `theme` under `name`, e.g. in a theme dropdown; replaces any theme
    already registered under that name (including the built-in ones)."""
    _named_themes[name] = theme


def theme_names() -> list[str]:
    """Registered theme names, in registration order ("light", "dark" first)."""
    return list(_named_themes)


def theme_named(name: str | None, default: str = "light") -> Theme:
    """The theme registered as `name`, or the `default` one when name is None
    (e.g. a dropdown nobody has touched yet). Unknown names raise KeyError
    naming the ones that exist."""
    chosen = default if name is None else name
    try:
        return _named_themes[chosen]
    except KeyError:
        raise KeyError(
            f"no theme named {chosen!r}; registered: {', '.join(_named_themes)}",
        ) from None


# ----------------------------------------------------- each user's theme
#
# A user's choice of theme is kept as languages are (sifti.i18n): a cookie,
# read at the start of each request (install_theme), written from a callback
# (set_user_theme). sifti's components take their colors from the current
# theme as they're drawn, so a page shows a new choice once it's drawn
# again: ThemeChooser reloads the page.

THEME_COOKIE = "sifti_theme"
# The cookie users' choices are kept in, once install_theme has run (None:
# this app doesn't offer a choice, so nothing looks for one).
_theme_cookie: str | None = None
# The name of the theme the request's user chose (None: they haven't).
_chosen_name: ContextVar[str | None] = ContextVar("sifti_theme_name", default=None)


def theme_from_request(cookie_value: str | None) -> Theme | None:
    """The registered theme a request's cookie names; None without a cookie,
    or for a name no longer registered (the app's default then applies)."""
    if not cookie_value:
        return None
    return _named_themes.get(cookie_value)


def user_theme_name() -> str | None:
    """The name of the theme this request's user chose (in a background
    callback, the user who started it); None if they haven't chosen."""
    name = _chosen_name.get()
    if name is not None:
        return name
    if _theme_cookie is not None:
        name = _profile_theme() or _name_from_callback_cookie()
        if name in _named_themes:
            return name
    return None


def default_theme_name() -> str | None:
    """The name the app-wide default theme is registered under, if it is."""
    for name, theme in _named_themes.items():
        if theme == _default_theme:
            return name
    return None


def install_theme(server: Any, *, cookie: str = THEME_COOKIE) -> None:
    """Give every request to a Dash app's server (app.server) its user's
    theme: the one the cookie set_user_theme writes names, else the app's
    default. Set before each request (layouts and callbacks alike) and
    cleared after it, so one user's theme never reaches another's request on
    the same worker. sifti.server.mount_dash does this itself."""
    import flask

    global _theme_cookie
    _theme_cookie = cookie

    @server.before_request
    def _set_theme() -> None:
        # The person's profile first (sifti.profile: a signed-in user's, or
        # this browser's), then the cookie: a first visit, or no profiles.
        name = _profile_theme(in_requests=True) or flask.request.cookies.get(cookie)
        chosen = theme_from_request(name)
        # Set even when there's no choice: the request's end resets these,
        # undoing anything set_user_theme set in between.
        flask.g.sifti_theme_tokens = (
            _active_theme.set(chosen),
            _chosen_name.set(name if chosen is not None else None),
        )

    @server.teardown_request
    def _clear_theme(_error: BaseException | None) -> None:
        tokens = flask.g.pop("sifti_theme_tokens", None)
        if tokens is not None:
            theme_token, name_token = tokens
            _chosen_name.reset(name_token)
            _active_theme.reset(theme_token)


def set_user_theme(
    name: str,
    *,
    cookie: str | None = None,
    max_age: int = 365 * 24 * 3600,
) -> Theme:
    """In a callback: remember the user's theme (in their profile, when
    there is one, sifti.profile; and a cookie on this callback's response,
    read by install_theme on later requests) and use it for the rest of
    this request too. Returns the theme. Unknown names raise KeyError naming
    the registered ones. What's already on the page keeps its colors until
    drawn again (ThemeChooser reloads the page)."""
    import dash

    from .profile import THEME_PREFERENCE, set_preference

    chosen = theme_named(name)
    set_preference(THEME_PREFERENCE, name)  # no profile: the cookie alone
    dash.callback_context.response.set_cookie(
        cookie or _theme_cookie or THEME_COOKIE,
        name,
        max_age=max_age,
        samesite="Lax",
    )
    # For the rest of this request: install_theme's tokens undo it after.
    _active_theme.set(chosen)
    _chosen_name.set(name)
    return chosen


def _profile_theme(*, in_requests: bool = False) -> str | None:
    """The theme the person's profile names (sifti.profile), if it's
    registered; None without one. Inside a request only when asked
    (install_theme's hook, which reads it once per request); elsewhere,
    for a background callback, which has no request of its own."""
    if not in_requests:
        try:
            import flask

            if flask.has_request_context():
                return None  # install_theme has set this request's theme
        except ImportError:
            pass
    from .profile import THEME_PREFERENCE, saved_preference

    return saved_preference(THEME_PREFERENCE)


def _name_from_callback_cookie() -> str | None:
    """The theme cookie of the request that started this callback, from the
    headers Dash copies onto a background callback's context (it runs in
    another process, with no request of its own). None inside a request
    (install_theme has set the theme already) and outside callbacks."""
    from http.cookies import CookieError, SimpleCookie

    from .users import _callback_headers

    headers = _callback_headers()
    if not headers:
        return None
    raw = next(
        (value for key, value in headers.items() if key.lower() == "cookie"),
        None,
    )
    if not raw:
        return None
    try:
        cookies = SimpleCookie(raw)
    except CookieError:  # a malformed header: as if no choice
        return None
    morsel = cookies.get(_theme_cookie or THEME_COOKIE)
    return morsel.value if morsel is not None else None
