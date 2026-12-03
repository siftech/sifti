"""The plotly template generated from a Theme.

Returned as a plain dict (plotly accepts dict templates), which keeps this module
free of plotly imports and easy to inspect or test.

Backgrounds are transparent so the host page shows through: a chart drops into a
light or dark app without a mismatched rectangle around it, and only text,
gridline, and neutral colors have to follow the app style.
"""

from __future__ import annotations

from typing import Any

from .theme import Theme, current_theme

_TRANSPARENT = "rgba(0,0,0,0)"


def plotly_template(theme: Theme | None = None) -> dict[str, Any]:
    active = current_theme(theme)
    app, data = active.app, active.data
    axis = {
        "gridcolor": app.grid,
        "linecolor": app.border,
        "zerolinecolor": app.border,
        "tickcolor": app.border,
        "title": {"font": {"color": app.muted_text}},
        "automargin": True,  # long concept labels push the margin, not overflow
    }
    return {
        "layout": {
            "paper_bgcolor": _TRANSPARENT,
            "plot_bgcolor": _TRANSPARENT,
            "font": {"family": app.font_family, "color": app.text, "size": 13},
            "title": {
                "font": {"color": app.heading, "size": app.heading_size + 1},
                "x": 0,
                "xanchor": "left",
            },
            "colorway": list(data.categorical),
            "colorscale": {
                "diverging": active.diverging_scale(),
                "sequential": data.sequential,
            },
            "xaxis": axis,
            "yaxis": axis,
            # Above the plot, left-aligned and horizontal: the data keeps the
            # full width, and a long legend wraps rather than squeezing it.
            # Charts that show a legend reserve top margin for it
            # (see style.with_legend_space).
            "legend": {
                "bgcolor": _TRANSPARENT,
                "font": {"color": app.text, "size": 12},
                "orientation": "h",
                "x": 0,
                "xanchor": "left",
                # Directly on the plot's top edge, with no extra space between
                # entry groups (plotly adds some by default).
                "y": 1.0,
                "yanchor": "bottom",
                "tracegroupgap": 0,
            },
            "hoverlabel": {
                "bgcolor": app.surface,
                "bordercolor": app.border,
                "font": {"color": app.text, "family": app.font_family},
            },
            "coloraxis": {"colorbar": {"outlinewidth": 0}},
            # Polar charts have their own background and axes, separate from the
            # cartesian ones above.
            "polar": {
                "bgcolor": _TRANSPARENT,
                "angularaxis": {"gridcolor": app.grid, "linecolor": app.border},
                "radialaxis": {
                    "gridcolor": app.grid,
                    "linecolor": app.border,
                    "tickfont": {"color": app.muted_text, "size": 9},
                },
            },
        },
    }
