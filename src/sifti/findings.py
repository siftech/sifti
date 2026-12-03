"""Findings: the significant results behind a chart, as a listing for a page.

Charts that test their categories (box, diverging, log-odds) record their
significant results inside the figure they return. When the figure is put on a
page with WebGraph, each finding is stamped with the chart's Dash id, title,
and a plain-text anchor, and added to any active `collect_findings()` list:

    with collect_findings() as findings:
        layout = [WebGraph(...), BoxChart(..., significance="rest", graph={...})]
    page = [FindingsList(findings), *layout]  # a listing linking to each chart

Each Finding is a structured record (category, direction, difference, n, p, q,
test, ...) with a `statement`: a sentence from a fixed template, so its numbers
are exactly the chart's. `findings_of(chart)` reads them back from a figure or
a wrapped chart, e.g. in a notebook.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass, replace
from typing import TYPE_CHECKING, Any

from .i18n import format_number, tr
from .significance import LEVEL_THRESHOLDS, Mark
from .stats import significance_stars

if TYPE_CHECKING:  # for annotations: charts import plotly when drawn
    import plotly.graph_objects as go


@dataclass(frozen=True)
class Finding:
    """One significant result from one chart."""

    kind: str  # "box", "diverging", "log-odds"
    category: str
    statement: str  # a full sentence, ready to display
    direction: str  # "higher" or "lower"
    measure: str
    comparison: str  # "the rest", "zero", a baseline category, a corpus
    test: str
    difference: float | None = None
    n: int | None = None
    p_value: float | None = None
    q_value: float | None = None
    level: int = 0  # 1 to 3, as in the chart's marks
    # Stamped when the chart goes on a page (see stamp_findings).
    chart_id: Any = None  # a Dash id: a string, or a dict like {"type", "index"}
    chart_title: str | None = None
    anchor: str | None = None  # a plain-text element id to link to
    chart_order: int | None = None  # the chart's place on the page, when collected

    def to_dict(self) -> dict[str, Any]:
        """Plain data, e.g. for JSON or a prompt."""
        return asdict(self)

    @property
    def sort_key(self) -> tuple[float, float]:
        """Strongest evidence first, then the largest effect."""
        q_value = self.q_value if self.q_value is not None else 1.0
        return (q_value, -abs(self.difference or 0.0))


# ------------------------------------------------------- building findings

FISHER = "Fisher's exact test"

_TESTS = {
    ("zero", "t"): "one-sample t-test",
    ("zero", "rank"): "Wilcoxon signed-rank test",
    ("rest", "t"): "Welch t-test",
    ("rest", "rank"): "Mann-Whitney test",
    ("baseline", "t"): "Welch t-test",
    ("baseline", "rank"): "Mann-Whitney test",
}


def evidence_text(mark: Mark) -> str:
    """'q < 0.001' style evidence for a significant mark."""
    value_name = mark.basis
    threshold = LEVEL_THRESHOLDS.get(mark.level)
    return f"{value_name} < {threshold}" if threshold else f"{value_name} n/a"


def box_findings(
    marks: Mapping[str, Mark],
    *,
    measure: str,
    comparison: str,
    compare: str,
    test: str,
) -> list[Finding]:
    """Findings for a box chart's significant categories."""
    test_name = _TESTS.get((compare, test), "test")
    findings = []
    for category, mark in marks.items():
        if not mark.level or mark.direction not in ("higher", "lower"):
            continue
        # Paired (two categories vs. "the rest"), it's compared with the other.
        other = mark.compared_with
        # Sentences in the user's language: a template per direction, since
        # languages place it differently (sifti.i18n).
        evidence = f"{tr(test_name)}, n = {mark.n}, {evidence_text(mark)}"
        if test == "t":
            mean = (mark.details or {}).get("mean")
            numbers = (
                tr("mean {value}", value=_plain(mean)) + ", "
                if mean is not None
                else ""
            )
            than = _possessive(other) if other else tr(comparison)
            details = (
                f"{numbers}{tr('difference {value}', value=_signed(mark.difference))}"
                f"; {evidence}"
            )
            template = {
                "higher": "{owner} mean {measure} is higher than {than} ({details}).",
                "lower": "{owner} mean {measure} is lower than {than} ({details}).",
            }[mark.direction]
        else:
            # Rank tests compare whole distributions, not means.
            if other:
                than = _possessive(other)
            elif compare == "zero":
                than = tr(comparison)
            else:
                than = _possessive(tr(comparison))
            details = evidence
            template = {
                # Adjacent literals join: one template, one catalog key.
                "higher": (
                    "{owner} {measure} values tend higher than {than} ({details})."
                ),
                "lower": "{owner} {measure} values tend lower than {than} ({details}).",
            }[mark.direction]
        statement = tr(
            template,
            owner=_possessive(category),
            measure=tr(measure),
            than=than,
            details=details,
        )
        findings.append(
            _finding(
                "box",
                category,
                statement,
                mark,
                measure,
                comparison,
                test_name,
            ),
        )
    return sorted(findings, key=lambda finding: finding.sort_key)


def diverging_findings(
    marks: Mapping[str, Mark],
    *,
    negative_label: str,
    positive_label: str,
    comparison: str,
    compare: str,
) -> list[Finding]:
    """Findings for a diverging chart's significant categories: which lean
    further toward the positive or negative side than the comparison, with
    neutrals counted (see sifti.stats.category_lean_tests)."""
    test_name = (
        "Wilcoxon signed-rank test" if compare == "zero" else "Mann-Whitney test"
    )
    findings = []
    for category, mark in marks.items():
        if not mark.level or mark.direction not in ("higher", "lower"):
            continue
        side_label = positive_label if mark.direction == "higher" else negative_label
        side = tr(side_label).lower()
        details = mark.details or {}
        mean = details.get("mean")
        reference = details.get("reference_mean")
        evidence = f"{tr(test_name)}, n = {mark.n}, {evidence_text(mark)}"
        if compare == "zero":
            scores = (
                tr("mean score {value} from -1 to +1", value=_signed(mean)) + "; "
                if mean is not None
                else ""
            )
            statement = tr(
                "{category} leans {side} ({details}).",
                category=category,
                side=side,
                details=scores + evidence,
            )
        else:
            scores = (
                tr(
                    "mean score {value} vs. {reference}",
                    value=_signed(mean),
                    reference=_signed(reference),
                )
                + "; "
                if mean is not None and reference is not None
                else ""
            )
            statement = tr(
                "{category} leans more {side} than {other} ({details}).",
                category=category,
                side=side,
                other=mark.compared_with or tr(comparison),
                details=scores + evidence,
            )
        findings.append(
            _finding(
                "diverging",
                category,
                statement,
                mark,
                "lean",
                comparison,
                test_name,
            ),
        )
    return sorted(findings, key=lambda finding: finding.sort_key)


def delta_findings(
    frame: Any,
    marks: Mapping[str, Mark],
    *,
    category: str,
    negative_label: str,
    positive_label: str,
    measure: str,
    baseline_name: str,
) -> list[Finding]:
    """Findings for a delta chart's significant changes: which way each
    category's mean moved from the baseline. `frame` is the chart's
    regard_delta_frame (value, baseline, and both counts per category)."""
    findings = []
    for row in frame.to_dict("records"):
        name = str(row[category])
        mark = marks.get(name)
        if mark is None or not mark.level:
            continue
        if mark.direction not in ("higher", "lower"):
            continue
        toward = positive_label if mark.direction == "higher" else negative_label
        pole = tr(toward).lower()
        movement = tr(
            "{start} to {end}",
            start=_signed(row["baseline"]),
            end=_signed(row["value"]),
        )
        sizes = tr(
            "n = {count} vs. {other}",
            count=int(row["n_mentions"]),
            other=int(row["baseline_n_mentions"]),
        )
        statement = tr(
            "{owner} mean regard moved toward {pole} ({details}).",
            owner=_possessive(name),
            pole=pole,
            details=f"{movement}; {tr('Welch t-test')}, {sizes}, {evidence_text(mark)}",
        )
        findings.append(
            _finding(
                "delta",
                name,
                statement,
                replace(mark, n=int(row["n_mentions"])),
                measure,
                baseline_name,
                "Welch t-test",
            ),
        )
    return sorted(findings, key=lambda finding: finding.sort_key)


def log_odds_findings(
    rows: Any,
    *,
    category: str,
    name: str,
    reference_name: str,
) -> list[Finding]:
    """Findings for a log-odds chart: each significant term, and which corpus
    it leans toward. `rows` are the chart's kept rows from log_odds_ratios."""
    findings = []
    for row in rows.to_dict("records"):
        log_odds = float(row["log_odds"])
        toward, away = (
            (name, reference_name) if log_odds > 0 else (reference_name, name)
        )
        odds_ratio = math.exp(abs(log_odds))
        q_value = float(row["q_value"])
        level = len(significance_stars(q_value))
        evidence = f"q < {LEVEL_THRESHOLDS[level]}" if level else f"q = {q_value:.2g}"
        details = (
            f"{tr('odds ratio {value}', value=format_number(odds_ratio, decimals=1))}"
            f"; {tr(FISHER)}, {evidence}"
        )
        statement = tr(
            "'{term}' is more frequent in {toward} than in {away} ({details}).",
            term=row[category],
            toward=toward,
            away=away,
            details=details,
        )
        findings.append(
            Finding(
                kind="log-odds",
                category=str(row[category]),
                statement=statement,
                direction="higher" if log_odds > 0 else "lower",
                measure=f"frequency in {name} vs. {reference_name}",
                comparison=reference_name,
                test="Fisher's exact test",
                difference=log_odds,
                p_value=float(row["p_value"]),
                q_value=q_value,
                level=level,
            ),
        )
    return sorted(findings, key=lambda finding: finding.sort_key)


def _finding(
    kind: str,
    category: str,
    statement: str,
    mark: Mark,
    measure: str,
    comparison: str,
    test_name: str,
) -> Finding:
    return Finding(
        kind=kind,
        category=category,
        statement=statement,
        direction=mark.direction,
        measure=measure,
        comparison=comparison,
        test=test_name,
        difference=mark.difference,
        n=mark.n,
        p_value=mark.p_value,
        q_value=mark.q_value,
        level=mark.level,
    )


# ------------------------------------------- carrying findings on a figure


def _is_figure(value: Any) -> bool:
    """Whether a value is a plotly figure (never, without plotly installed)."""
    try:
        import plotly.graph_objects as plotly_go
    except ImportError:
        return False
    return isinstance(value, plotly_go.Figure)


def attach_findings(figure: go.Figure, findings: list[Finding]) -> go.Figure:
    """Record findings inside the figure (its layout.meta), in place."""
    existing = figure.layout.meta if isinstance(figure.layout.meta, dict) else {}
    psymon_meta = {
        **existing.get("psymon", {}),
        "findings": [finding.to_dict() for finding in findings],
    }
    figure.update_layout(meta={**existing, "psymon": psymon_meta})
    return figure


def omnibus_sentence(
    result: Mapping[str, Any],
    *,
    differ: str,
    same: str,
    poles: Sequence[str] = (),
    unit: str = "groups",
) -> str:
    """One sentence for an omnibus result, whichever way it came out: `differ`
    ("The groups differ overall in score") or `same` ("No overall difference
    in score between the groups"), then the test, its evidence, and how many
    groups were compared (counted in `unit`, e.g. "series"). With `poles`
    (regard polar charts), names the poles that differ."""
    p_value = result.get("q_value", result["p_value"])
    basis = "q" if "q_value" in result else "p"
    evidence = f"{basis} < 0.001" if p_value < 0.001 else f"{basis} = {p_value:.2g}"
    excluded = len(result.get("excluded", ()))
    left_out = (
        "; " + tr("{count} left out with too few values", count=excluded)
        if excluded
        else ""
    )
    compared = tr("{count} {unit}", count=result["groups"], unit=tr(unit))
    details = f"({tr(result['test'])}, {evidence}; {compared}{left_out})"
    if poles:
        return tr(
            "{statement} on {poles} {details}.",
            statement=differ,
            poles=_joined([tr(pole) for pole in poles]),
            details=details,
        )
    return f"{differ if p_value < 0.05 else same} {details}."


def attach_omnibus(
    figure: go.Figure,
    result: Mapping[str, Any],
    *,
    statement: str,
    measure: str = "",
) -> go.Figure:
    """Record a chart's omnibus result and its sentence in the figure's meta
    (WebGraph shows the sentence under the description), and, when it's
    significant, add it to the chart's findings. In place."""
    existing = figure.layout.meta if isinstance(figure.layout.meta, dict) else {}
    psymon_meta = dict(existing.get("psymon", {}))
    psymon_meta["omnibus"] = {**result, "statement": statement}
    p_value = result.get("q_value", result["p_value"])
    if p_value < 0.05:
        overall = Mark(
            significance_stars(p_value),
            p_value=result["p_value"],
            q_value=result.get("q_value"),
            basis="q" if "q_value" in result else "p",
            n=result.get("n"),
        )
        finding = _finding(
            "omnibus",
            "(overall)",
            statement,
            overall,
            measure,
            "each other",
            result["test"],
        )
        psymon_meta["findings"] = [*psymon_meta.get("findings", []), finding.to_dict()]
    figure.update_layout(meta={**existing, "psymon": psymon_meta})
    return figure


def omnibus_of(chart: Any) -> dict[str, Any] | None:
    """The omnibus result recorded in a figure (or the first figure inside a
    Dash component tree), or None."""
    figures = [chart] if _is_figure(chart) else _figures_in(chart)
    for figure in figures:
        layout = figure.get("layout", {}) if isinstance(figure, dict) else figure.layout
        meta = layout.get("meta") if isinstance(layout, dict) else layout.meta
        if isinstance(meta, dict) and "omnibus" in meta.get("psymon", {}):
            return dict(meta["psymon"]["omnibus"])
    return None


def _joined(names: Sequence[str]) -> str:
    """ "a", "a and b", "a, b, and c"."""
    names = list(names)
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return tr("{first} and {second}", first=names[0], second=names[1])
    return tr(
        "{rest}, and {last}",
        rest=tr(", ").join(names[:-1]),
        last=names[-1],
    )


def _possessive(name: str) -> str:
    """ "alice's" in English; "alice的", "aliceの" in other catalogs."""
    return tr("{name}'s", name=name)


def _plain(value: float) -> str:
    """A number to two places, in the user's language: 0.40."""
    return format_number(value, decimals=2)


def _signed(value: float) -> str:
    """A number to two places with its sign: +0.13, -0.40."""
    return ("-" if value < 0 else "+") + format_number(abs(value), decimals=2)


def findings_of(chart: Any) -> list[Finding]:
    """The findings recorded in a figure, or in every figure inside a Dash
    component tree (e.g. a WebGraph)."""
    figures = [chart] if _is_figure(chart) else _figures_in(chart)
    findings = []
    for figure in figures:
        layout = figure.get("layout", {}) if isinstance(figure, dict) else figure.layout
        meta = layout.get("meta") if isinstance(layout, dict) else layout.meta
        if isinstance(meta, dict):
            recorded = meta.get("psymon", {}).get("findings", [])
            findings += [Finding(**data) for data in recorded]
    return findings


def _figures_in(component: Any) -> list[Any]:
    found = []
    figure = getattr(component, "figure", None)
    if figure is not None:
        found.append(figure)
    children = getattr(component, "children", None)
    if children is not None and not isinstance(children, str):
        for child in children if isinstance(children, (list, tuple)) else [children]:
            found += _figures_in(child)
    return found


# ---------------------------------------- stamping, anchors, and collecting


def chart_anchor(chart_id: Any, title: str | None) -> str | None:
    """A plain-text element id for linking to a chart: from its Dash id (a
    string, or a pattern-matching dict like {"type": "graph", "index": 3}),
    else its title. None if it has neither."""
    if isinstance(chart_id, Mapping):
        # Sorted keys, so {"type": "graph", "index": 3} always gives the same
        # anchor: sifti-graph-3 ("type" first reads most naturally).
        keys = sorted(chart_id, key=lambda key: (key != "type", str(key)))
        source = "-".join(str(chart_id[key]) for key in keys)
    elif chart_id is not None:
        source = str(chart_id)
    elif title:
        source = title
    else:
        return None
    slug = re.sub(r"[^a-z0-9]+", "-", source.lower()).strip("-")
    return f"sifti-{slug}" if slug else None


def stamp_findings(
    findings: list[Finding],
    *,
    chart_id: Any,
    chart_title: str | None,
    anchor: str | None = None,
    chart_order: int | None = None,
) -> list[Finding]:
    """Findings with the chart's id, title, anchor, and page order filled in."""
    return [
        replace(
            finding,
            chart_id=chart_id,
            chart_title=chart_title,
            anchor=anchor,
            chart_order=chart_order,
        )
        for finding in findings
    ]


_collected: ContextVar[list[Finding] | None] = ContextVar(
    "psymon_findings",
    default=None,
)
_claimed_anchors: ContextVar[set[str] | None] = ContextVar(
    "psymon_claimed_anchors",
    default=None,
)
_charts_placed: ContextVar[list[int] | None] = ContextVar(
    "psymon_charts_placed",
    default=None,
)


def claim_chart_order() -> int | None:
    """The next chart's place on the page (0, 1, 2, ...) while collecting
    findings, so a grouped listing can follow the page; None otherwise."""
    placed = _charts_placed.get()
    if placed is None:
        return None
    placed[0] += 1
    return placed[0] - 1


def claim_anchor(chart_id: Any, title: str | None) -> str | None:
    """An element id to put on a chart's panel so listings can link to it.

    From the chart's Dash id when it has one (your ids are already unique).
    Otherwise from its title, but only while collecting findings, where
    repeats get a numeric suffix: two panels sharing an id would make Dash
    refuse the layout. Outside collect_findings(), untitled or id-less
    charts get no anchor at all.
    """
    if chart_id is not None:
        return chart_anchor(chart_id, None)
    claimed = _claimed_anchors.get()
    if claimed is None:
        return None
    base = chart_anchor(None, title) or "sifti-chart"
    anchor, suffix = base, 2
    while anchor in claimed:
        anchor, suffix = f"{base}-{suffix}", suffix + 1
    claimed.add(anchor)
    return anchor


@contextmanager
def collect_findings() -> Iterator[list[Finding]]:
    """Gather the findings of every chart put on a page (via WebGraph) inside
    the `with` block, per request like use_theme(). Sorted strongest first
    when the block ends."""
    findings: list[Finding] = []
    token = _collected.set(findings)
    anchors_token = _claimed_anchors.set(set())
    order_token = _charts_placed.set([0])
    try:
        yield findings
    finally:
        _collected.reset(token)
        _claimed_anchors.reset(anchors_token)
        _charts_placed.reset(order_token)
        findings.sort(key=lambda finding: finding.sort_key)


def record_findings(findings: list[Finding]) -> None:
    """Add findings to the active collect_findings() list, if any."""
    collected = _collected.get()
    if collected is not None:
        collected.extend(findings)
