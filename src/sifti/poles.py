"""Poles: the opposite ends of the axes a domain measures along, registered by
the domain (psymon registers regard's: opposed and advocated, harmful and
helpful, victimized and aided; a financial domain might register bearish and
bullish). The theme colors registered poles, and pole tests default to them.

    register_poles({"stance": ("opposed", "advocated")})
"""

from __future__ import annotations

from collections.abc import Mapping

_axes: dict[str, tuple[str, str]] = {}


def register_poles(axes: Mapping[str, tuple[str, str]]) -> None:
    """A domain's axes, {axis: (negative pole, positive pole)}, added to
    (or replacing) those registered."""
    for axis, ends in axes.items():
        if not (isinstance(ends, (tuple, list)) and len(ends) == 2):
            raise TypeError(
                f"poles are {{axis: (negative, positive)}}; got {axis!r}: {ends!r}",
            )
        _axes[axis] = (str(ends[0]), str(ends[1]))


def pole_axes() -> dict[str, tuple[str, str]]:
    """Every registered axis, {axis: (negative, positive)}."""
    return dict(_axes)


def all_poles() -> list[str]:
    """Every registered pole, axis by axis: negative, then positive."""
    return [pole for ends in _axes.values() for pole in ends]


def count_column(pole: str) -> str:
    """The column counting rows with a pole, e.g. n_opposed: the n_ prefix
    keeps a count from sharing a name with the flag it counts."""
    return f"n_{pole}"
