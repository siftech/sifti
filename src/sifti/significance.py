"""Per-category significance marks for category charts.

Charts accept `significance=`:

* "zero", "rest", or "baseline" (with `baseline=`): run the matching test from
  sifti.stats for every category;
* a frame with category and p_value columns (optionally q_value and direction),
  e.g. from sifti.stats.category_mean_tests run your own way;
* a mapping of category to p-value: your own tests, used as given (stars only,
  since a bare p-value has no direction);
* None: no marks.

Significance levels follow q-values (false-discovery-rate adjusted across
categories) by default, or raw p-values with stars_by="p": three marks for
< 0.001, two for < 0.01, one for < 0.05.

With significance_display="plot" (the default), each significant category
gets sifti's significance glyph (see sifti.glyphs): a triangle pointing
up or down for higher or lower, with one to three dots for the level, drawn
the same way on every chart. Hovering it shows the exact values. With
"labels", stars follow each label instead.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Literal

import pandas as pd

from .i18n import tr
from .stats import pair_up, significance_stars

Significance = (
    Literal["zero", "rest", "baseline"] | pd.DataFrame | Mapping[str, float] | None
)
COMPARISONS = ("zero", "rest", "baseline")
ARROWS = {"higher": "▲", "lower": "▼"}
LEVEL_THRESHOLDS = {3: "0.001", 2: "0.01", 1: "0.05"}  # dot count -> cutoff
COMPARISON_WORDS = {"zero": "zero", "rest": "the rest", "baseline": "the baseline"}


@dataclass(frozen=True)
class Mark:
    """One category's significance: stars ("" if not significant), direction
    ("higher", "lower", or "" if unknown), and the p- and q-values behind it."""

    stars: str
    direction: str = ""
    p_value: float | None = None
    q_value: float | None = None
    basis: str = "q"  # which value the level follows: "q" or "p"
    note: str = ""  # why it wasn't tested, if it wasn't
    # For findings: the effect estimate, sample size, and any other numbers the
    # test reported (e.g. a balance test's n_positive and n_negative).
    difference: float | None = None
    n: int | None = None
    details: Mapping[str, float] | None = None
    # What this one was compared with, when that's a specific other category
    # (two categories vs. "the rest": each other), and this one's own name.
    compared_with: str | None = None
    name: str | None = None

    @property
    def tested(self) -> bool:
        return self.p_value is not None

    @property
    def is_baseline(self) -> bool:
        return self.note == "baseline"

    def placeholder(self) -> str:
        """What an untested category shows instead of a mark: "ref" for the
        baseline (what everything was compared with), else a dash."""
        if self.tested:
            return ""
        return "ref" if self.is_baseline else "–"

    def placeholder_hover(self) -> str:
        if self.is_baseline:
            return tr("the reference category: the others are compared with it")
        if self.note:
            return tr("not tested: {reason}", reason=tr(self.note))
        return tr("not tested")

    @property
    def level(self) -> int:
        """0 (not significant) to 3 (below 0.001)."""
        return len(self.stars)

    def hover(self, compared_with: str | None) -> str:
        """The exact numbers, and what the mark's dots mean, one per line."""
        lines = []
        if self.direction and self.compared_with and self.name:
            # One comparison between two: say which one is higher (or lower).
            # A template per direction: languages place it differently.
            template = {"higher": "{name} is higher", "lower": "{name} is lower"}
            lines.append(
                tr(
                    template.get(self.direction, "{name} is {direction}"),
                    name=self.name,
                    direction=self.direction,
                ),
            )
        elif self.direction and (self.compared_with or compared_with):
            template = {"higher": "higher than {other}", "lower": "lower than {other}"}
            lines.append(
                tr(
                    template.get(self.direction, "{direction} than {other}"),
                    other=self.compared_with or compared_with,
                    direction=self.direction,
                ),
            )
        if self.p_value is not None:
            lines.append(f"p = {self.p_value:.2g}")
        if self.q_value is not None:
            lines.append(f"q = {self.q_value:.2g}")
        if self.level:
            dots = "•" * self.level
            lines.append(f"{dots} = {self.basis} < {LEVEL_THRESHOLDS[self.level]}")
        return "<br>".join(lines)


def significance_marks(
    significance: Significance,
    *,
    run_tests: Callable[[str, str | None], pd.DataFrame],
    baseline: str | None = None,
    stars_by: Literal["q", "p"] = "q",
    untested: Mapping[str, str] | None = None,
) -> dict[str, Mark]:
    """A Mark per category; {} when significance is None.

    run_tests(compare, baseline) returns a sifti.stats per-category frame.
    `untested` maps categories that must not be marked as tested (e.g. a
    pooled "Others") to the reason, shown when hovering their placeholder.
    """
    untested = dict(untested or {})
    if significance is None:
        return {}
    if isinstance(significance, Mapping):
        marks = {
            str(name): Mark(significance_stars(float(p)), p_value=float(p), basis="p")
            for name, p in significance.items()
        }
        marks.update({name: Mark("", note=note) for name, note in untested.items()})
        return marks
    if isinstance(significance, pd.DataFrame):
        results = significance
    elif significance in COMPARISONS:
        results = run_tests(significance, baseline)
        if significance == "rest":
            # Two categories vs. "the rest" is one comparison, seen from both
            # sides: keep it once, on the higher side, naming the other.
            results = pair_up(results, category="category")
    else:
        raise ValueError(
            f"significance must be one of {COMPARISONS}, a frame, a mapping of "
            f"category to p-value, or None; got {significance!r}",
        )
    star_column = "q_value" if stars_by == "q" and "q_value" in results else "p_value"
    marks = {}
    for row in results.to_dict("records"):
        name = str(row["category"])
        if name in untested:
            marks[name] = Mark("", note=untested[name])
            continue
        counts = {
            key: float(row[key])
            for key in ("n_positive", "n_negative", "mean", "reference_mean")
            if key in row and row[key] == row[key]  # present and not NaN
        }
        size = row.get("n")
        if size is None and {"n_positive", "n_negative"} <= set(counts):
            size = counts["n_positive"] + counts["n_negative"]
        marks[name] = Mark(
            stars=significance_stars(row[star_column]),
            direction=str(row.get("direction") or ""),
            p_value=_number(row.get("p_value")),
            q_value=_number(row.get("q_value")),
            basis=star_column[0],
            note=str(row.get("note") or ""),
            difference=_number(row.get("difference")),
            n=None if _number(size) is None else int(size),
            details=counts or None,
            compared_with=row.get("compared_with") or None,
            name=name,
        )
    return marks


def comparison_words(significance: Significance, baseline: str | None) -> str | None:
    """How hover text names what a category was compared with."""
    if significance == "baseline" and baseline:
        return baseline
    return COMPARISON_WORDS.get(significance) if isinstance(significance, str) else None


def with_stars(label: str, stars: str) -> str:
    """A label with its stars appended, or unchanged when there are none."""
    return f"{label} {stars}" if stars else label


def _number(value: object) -> float | None:
    if value is None or value != value:  # missing or NaN
        return None
    return float(value)
