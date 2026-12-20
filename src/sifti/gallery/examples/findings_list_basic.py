"""What the charts' significance tests found, as sentences, each linking to
the chart it came from (here, made up; charts record their own)."""

from sifti.dash import FindingsList
from sifti.findings import Finding


def example():
    findings = [
        Finding(
            kind="box",
            category="State TV",
            statement="State TV's regard for Europe is lower than the rest's.",
            direction="lower",
            measure="regard",
            comparison="the rest",
            test="Mann-Whitney U",
            difference=-0.41,
            n=212,
            p_value=0.0004,
            q_value=0.002,
            level=3,
        ),
        Finding(
            kind="log-odds",
            category="provocation",
            statement="State TV says 'provocation' more than Wire A does.",
            direction="higher",
            measure="log odds",
            comparison="Wire A",
            test="Fisher's exact",
            p_value=0.003,
            q_value=0.01,
            level=2,
        ),
    ]
    return FindingsList(findings, collapsed=False)
