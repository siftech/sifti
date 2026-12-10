"""Named colors: an app's or a domain's own palette, registered once by name,
with a value for light pages and one for dark, and shared by its CSS, its
components, and its charts.

    from sifti.named_colors import color_named, color_variable, register_colors

    register_colors(
        {
            "running": ("#1c7ed6", "#74c0fc"),  # (light, dark)
            "failed": ("#e03131", "#ff8787"),
            "done": "#2f9e44",  # one value for both
        },
    )

Then:

* **CSS** uses `var(--sifti-color-running)`. sifti serves the variables as a
  stylesheet (mount_dash adds it; an app making its own Dash app calls
  add_named_colors(app)), switching with Mantine's color scheme, so an app's
  CSS carries names rather than a palette of its own.
* **Components** take `color_variable("running")` wherever they take a CSS
  color: a status's mark (register_status), a badge's style.
* **Python** that needs the value itself (a Plotly trace, a Cytoscape style)
  asks `color_named("running")`: the light or dark value, by the current
  theme (or the one given).

sifti registers no names of its own: the mechanism is sifti's, the palette
belongs to whoever registers it, as with register_poles. Registering a name
again replaces its values. Standard library only.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

# A name becomes part of a CSS custom property, so it's kept to the letters a
# property name can hold: lowercase, digits, and hyphens.
_NAME = re.compile(r"^[a-z][a-z0-9-]*$")
# Characters that could end a CSS declaration or rule early, or open markup.
_UNSAFE = re.compile(r"[;{}<>\\\n\r]")
PREFIX = "--sifti-color-"
ROUTE = "/_sifti/colors.css"


@dataclass(frozen=True)
class NamedColor:
    """A registered color: its value on light pages and on dark ones."""

    light: str
    dark: str


_COLORS: dict[str, NamedColor] = {}


def normal_name(name: str) -> str:
    """A name as registered: lowercase, with spaces and underscores as
    hyphens ("Needs review" and "needs_review" are both "needs-review")."""
    normal = re.sub(r"[\s_]+", "-", str(name).strip().lower())
    if not _NAME.match(normal):
        raise ValueError(
            f"a color's name is letters, digits, and hyphens, starting with a "
            f"letter; got {name!r}",
        )
    return normal


def _checked_value(name: str, value: Any) -> str:
    if not isinstance(value, str) or not value.strip() or _UNSAFE.search(value):
        raise ValueError(
            f'{name}: a color is a CSS color ("#1c7ed6", "rgb(...)", '
            f'"teal"); got {value!r}',
        )
    return value.strip()


def register_colors(colors: Mapping[str, str | tuple[str, str] | NamedColor]) -> None:
    """Register named colors for the whole app: {name: color} for one value
    on light and dark pages alike, {name: (light, dark)} for one each.
    A name registered before is replaced. Raises ValueError for a name that
    can't be a CSS property's, or a value that isn't plausibly a CSS color."""
    checked = {}
    for name, value in colors.items():
        normal = normal_name(name)
        if isinstance(value, NamedColor):
            light, dark = value.light, value.dark
        elif isinstance(value, tuple):
            if len(value) != 2:
                raise ValueError(
                    f"{normal}: a pair is (light, dark); got {len(value)} values",
                )
            light, dark = value
        else:
            light = dark = value
        checked[normal] = NamedColor(
            _checked_value(normal, light),
            _checked_value(normal, dark),
        )
    _COLORS.update(checked)  # all or nothing: one bad entry changes none


def named_colors() -> dict[str, NamedColor]:
    """Every registered color, by name."""
    return dict(_COLORS)


def _registered(name: str) -> tuple[str, NamedColor]:
    normal = normal_name(name)
    if normal not in _COLORS:
        known = ", ".join(sorted(_COLORS)) or "none yet"
        raise KeyError(f"no color named {normal!r} (registered: {known})")
    return normal, _COLORS[normal]


def color_variable(name: str) -> str:
    """A registered color as a CSS value, `var(--sifti-color-<name>)`: for
    CSS and for any component taking a CSS color. It follows the page's
    light or dark scheme by itself. KeyError for a name not registered."""
    normal, _ = _registered(name)
    return f"var({PREFIX}{normal})"


def color_named(name: str, theme: Any = None) -> str:
    """A registered color's value for a theme (the current one by default):
    its dark value on a dark theme, its light value otherwise, for Python
    that needs the color itself (a chart, a graph style)."""
    from .theme import current_theme

    _, color = _registered(name)
    return color.dark if is_dark(current_theme(theme)) else color.light


def is_dark(theme: Any) -> bool:
    """Whether a theme's page is dark: white text reads better on its
    background than black does."""
    from .theme import contrast_ratio

    background = theme.app.background
    return contrast_ratio(background, "#ffffff") > contrast_ratio(
        background,
        "#000000",
    )


def named_colors_css() -> str:
    """The registered colors as CSS variables: light values on the page's
    root, dark ones when Mantine's color scheme is dark (it marks the root
    with data-mantine-color-scheme)."""
    if not _COLORS:
        return "/* no named colors registered */\n"
    light = "".join(
        f"  {PREFIX}{name}: {color.light};\n" for name, color in sorted(_COLORS.items())
    )
    dark = "".join(
        f"  {PREFIX}{name}: {color.dark};\n" for name, color in sorted(_COLORS.items())
    )
    return (
        "/* sifti's named colors (sifti.named_colors.register_colors) */\n"
        f":root {{\n{light}}}\n"
        f':root[data-mantine-color-scheme="dark"] {{\n{dark}}}\n'
    )


def add_named_colors(app: Any) -> str:
    """Serve the named colors' stylesheet from a Dash app and link it on its
    pages; returns its address. mount_dash does this itself; an app making
    its own Dash app calls it once. The stylesheet is made when asked for, so
    colors registered after this call are served too, and never cached by
    the browser, so a restart's changes show on the next load."""
    server = app.server
    if "sifti_named_colors" not in server.view_functions:

        def stylesheet() -> Any:
            response = server.response_class(
                named_colors_css(),
                mimetype="text/css",
            )
            response.headers["Cache-Control"] = "no-cache"
            return response

        server.add_url_rule(ROUTE, "sifti_named_colors", stylesheet)
    prefix = app.config.get("requests_pathname_prefix") or "/"
    address = prefix.rstrip("/") + ROUTE
    sheets = list(app.config.external_stylesheets or [])
    if address not in sheets:
        app.config.external_stylesheets = [*sheets, address]
    return address
