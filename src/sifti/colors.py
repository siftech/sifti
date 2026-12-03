"""Concept colors: the same concept in the same color across every chart on a screen.

Which concepts are shown is only known at request time, so colors are assigned
then, in one deterministic step, and every chart in the request uses the result:

    colors = assign_concept_colors(["russia", "ukraine", "nato"])
    with use_concept_colors(colors):
        ...build every chart for this screen...

Assignment rules: concepts pinned in the theme keep their pinned color; the rest
take unused palette colors in the order given; concepts beyond the palette go to
"others" (a neutral gray), so no two visible concepts ever share a color.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

import pandas as pd

from .i18n import tr
from .theme import Theme, current_theme


class ConceptColors(Mapping[str, str]):
    """The colors assigned for one request.

    As a Mapping it holds only the concepts that got their own color. Use
    `color_of` for any concept (unassigned ones get the "others" color), and
    `for_plotly` to build a complete `color_discrete_map` for a chart.
    """

    def __init__(
        self,
        assigned: Mapping[str, str],
        overflow: tuple[str, ...],
        others_color: str,
    ) -> None:
        self._assigned = dict(assigned)
        self.overflow = overflow  # concepts that didn't fit the palette, in order
        self.others_color = others_color

    def __getitem__(self, concept: str) -> str:
        return self._assigned[concept]

    def __iter__(self) -> Iterator[str]:
        return iter(self._assigned)

    def __len__(self) -> int:
        return len(self._assigned)

    def __repr__(self) -> str:
        return f"ConceptColors({self._assigned!r}, overflow={self.overflow!r})"

    def color_of(self, concept: str) -> str:
        return self._assigned.get(concept, self.others_color)

    def for_plotly(self, categories: Iterable[str]) -> dict[str, str]:
        """A color for every category a chart will draw, "others" included."""
        return {category: self.color_of(category) for category in categories}


def assign_concept_colors(
    concepts: Iterable[str],
    *,
    theme: Theme | None = None,
) -> ConceptColors:
    """Give each concept a distinct color, deterministically, for one request.

    Duplicates and missing values are ignored, so a raw column such as
    `summary["concept"]` can be passed directly.
    """
    data_style = current_theme(theme).data
    ordered = list(
        dict.fromkeys(str(concept) for concept in concepts if not pd.isna(concept)),
    )

    assigned = {
        concept: data_style.pinned[concept]
        for concept in ordered
        if concept in data_style.pinned
    }
    taken = {color.lower() for color in assigned.values()}
    free_colors = iter(
        color for color in data_style.categorical if color.lower() not in taken
    )
    overflow = []
    for concept in ordered:
        if concept in assigned:
            continue
        color = next(free_colors, None)
        if color is None:
            overflow.append(concept)
        else:
            assigned[concept] = color
    return ConceptColors(assigned, tuple(overflow), data_style.others)


# Per request/thread, the same pattern as use_theme() and data_validation().
_active_colors: ContextVar[ConceptColors | None] = ContextVar(
    "sifti_concept_colors",
    default=None,
)


@contextmanager
def use_concept_colors(colors: ConceptColors) -> Iterator[None]:
    """Use `colors` for every chart drawn inside the `with` block."""
    token = _active_colors.set(colors)
    try:
        yield
    finally:
        _active_colors.reset(token)


def current_concept_colors(
    colors: ConceptColors | None = None,
) -> ConceptColors | None:
    """Explicit `colors` win, then use_concept_colors(); None if neither is set.

    Charts given None should call assign_concept_colors on the concepts they're
    about to draw, so a lone chart still gets distinct, deterministic colors.
    """
    # `is not None`, not truthiness: an empty ConceptColors (every concept in
    # overflow) is falsy as a Mapping but is still an explicit choice.
    return colors if colors is not None else _active_colors.get()


OTHERS_LABEL = "Others"  # English: the pooled category's key


def others_label() -> str:
    """The pooled category's label in the user's language. Pooled values are
    written with it and compared against it within one request, so they always
    agree; OTHERS_LABEL stays the English key."""
    return tr(OTHERS_LABEL)


def combine_others(
    frame: pd.DataFrame,
    category_column: str,
    colors: ConceptColors,
    count_columns: list[str],
    *,
    label: str | None = None,
) -> pd.DataFrame:
    """Merge rows for categories without their own color into one "Others" row
    (labeled others_label() unless `label` is given).

    That covers palette overflow and any category the request's colors don't
    mention, so everything drawn in the "others" gray is a single series.

    Counts can simply be added. Averages can't: an averaged column would need
    weighting by its row counts, so only count columns are accepted here.
    """
    label = label or others_label()
    is_overflow = ~frame[category_column].astype(str).isin(list(colors))
    if not is_overflow.any():
        return frame
    others = frame.loc[is_overflow, count_columns].sum().to_frame().T
    others.insert(0, category_column, label)
    kept = frame.loc[~is_overflow, [category_column, *count_columns]]
    combined = pd.concat([kept.astype({category_column: str}), others])
    return combined.reset_index(drop=True)


def explicit_colors(style: Mapping[str, Any]) -> dict[str, str]:
    """The colors a caller assigned by name with `c` (sifti's counterpart to
    plotly's color_discrete_map), or {} if `c` is absent or a single color.

    Charts give these precedence over concept colors, and assign concept
    colors only to the remaining names, so explicit choices don't use up the
    palette.
    """
    chosen = style.get("c")
    if not isinstance(chosen, Mapping):
        return {}
    return {str(name): color for name, color in chosen.items()}
