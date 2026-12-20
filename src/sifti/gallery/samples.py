"""Made-up data the gallery's examples draw: small, seeded (the same every
time, so screenshots compare), and shaped as each component takes it."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

VISITS = pd.DataFrame(
    {
        "month": ["Jan", "Feb", "Mar", "Apr"] * 2,
        "visits": [120, 135, 160, 150, 80, 95, 90, 110],
        "site": ["North"] * 4 + ["South"] * 4,
    },
)

CLAIMS = [
    {
        "claim": "Sanctions hurt Europe more than Russia",
        "source": "State media",
        "documents": 412,
        "confidence": 0.82,
    },
    {
        "claim": "Ceasefire talks are serious",
        "source": "Wire services",
        "documents": 198,
        "confidence": 0.64,
    },
    {
        "claim": "The grain corridor will reopen",
        "source": "Trade press",
        "documents": 87,
        "confidence": 0.41,
    },
    {
        "claim": "Shelling near Easthaven was staged",
        "source": "Social media",
        "documents": 1530,
        "confidence": 0.12,
    },
]


def drift_frames(seed: int = 7, days: int = 120) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Four months of collection, as DriftChart takes it: a top pole (state
    media, about a sixth of what's collected) and the rest; three ribbons,
    one leaning top, one leaning bottom, one bursting late on the top side
    and spreading to the bottom a week after."""
    generator = np.random.default_rng(seed)
    dates = pd.date_range("2026-01-01", periods=days, freq="D")
    collected = generator.poisson(120, days).astype(float)
    top_total = np.round(collected / 6)
    bottom_total = collected - top_total
    shapes = {
        "rebate": ("Sanctions hurt Europe more than Russia", 0.10, 0.02, None),
        "talks": ("Ceasefire talks are serious", 0.01, 0.05, None),
        "shelling": ("Shelling near Easthaven was staged", 0.0, 0.0, 85),
    }
    ribbons: list[pd.DataFrame] = []
    every_day = np.arange(days)
    for ribbon, (label, top_rate, bottom_rate, burst) in shapes.items():
        top_rates = np.full(days, top_rate)
        bottom_rates = np.full(days, bottom_rate)
        if burst is not None:
            top_rates = 0.25 * np.exp(-0.5 * ((every_day - burst) / 6) ** 2)
            bottom_rates = 0.08 * np.exp(-0.5 * ((every_day - burst - 7) / 9) ** 2)
        top_hits = generator.binomial(top_total.astype(int), top_rates)
        bottom_hits = generator.binomial(bottom_total.astype(int), bottom_rates)
        ribbons.append(
            pd.DataFrame(
                {
                    "date": dates,
                    "ribbon": ribbon,
                    "label": label,
                    "top_hits": top_hits,
                    "top_total": top_total,
                    "bottom_hits": bottom_hits,
                    "bottom_total": bottom_total,
                    "hits": top_hits + bottom_hits,
                    "total": collected,
                },
            ),
        )
    engaged_top = sum(frame["top_hits"] for frame in ribbons)
    engaged_bottom = sum(frame["bottom_hits"] for frame in ribbons)
    collection = pd.DataFrame(
        {
            "date": dates,
            "collected": collected,
            "top_total": top_total,
            "top_engaged": np.minimum(engaged_top, top_total),
            "bottom_total": bottom_total,
            "bottom_engaged": np.minimum(engaged_bottom, bottom_total),
        },
    )
    return collection, pd.concat(ribbons, ignore_index=True)


def claim_rows() -> list[dict[str, Any]]:
    """The claims, as rows (a copy: an example may change its own)."""
    return [dict(row) for row in CLAIMS]


# Outlets, by how far they reach and which way they lean.
OUTLETS = pd.DataFrame(
    {
        "outlet": ["Wire A", "Wire B", "State TV", "State Daily", "Blog X", "Forum Y"],
        "reach": [0.92, 0.85, 0.70, 0.55, 0.20, 0.35],
        "lean": [-0.05, 0.10, 0.80, 0.65, -0.40, 0.30],
        "kind": ["wire", "wire", "state", "state", "independent", "independent"],
    },
)

# Each claim's share of the month's coverage, and last month's.
SHARES = pd.DataFrame(
    {
        "name": [
            "Sanctions hurt Europe more",
            "Ceasefire talks are serious",
            "Grain corridor will reopen",
            "Shelling was staged",
        ],
        "value": [0.31, 0.12, 0.08, 0.24],
        "ref_value": [0.22, 0.18, 0.09, 0.05],
    },
)

# How outlets regard each concept: mentions against, neutral, and for.
REGARD = pd.DataFrame(
    {
        "concept": ["Russia", "Europe", "Sanctions", "Ceasefire"],
        "n_negative": [42, 18, 30, 9],
        "n_neutral": [20, 25, 14, 30],
        "n_positive": [12, 30, 8, 26],
    },
)

# Words used more by one outlet's articles than another's: mentions in the
# target (pos of pos + neg) and in the reference.
WORD_COUNTS = pd.DataFrame(
    {
        "label": ["sanctions", "ceasefire", "grain", "provocation", "talks"],
        "pos": [80, 5, 22, 41, 12],
        "neg": [920, 995, 978, 959, 988],
        "ref_pos": [10, 60, 25, 4, 48],
        "ref_neg": [990, 940, 975, 996, 952],
    },
)

# Topics' effects in each country, against the rest: lean (which outlets
# carry them) and reach (how much they're engaged with).
TOPIC_EFFECTS = pd.DataFrame(
    {
        "topic": ["Energy", "Energy", "Energy", "Grain", "Grain", "Grain"],
        "country": ["RU", "GB", "US", "RU", "GB", "US"],
        "lean": [1.4, -0.2, -0.3, 0.1, 0.0, -0.1],
        "reach": [0.9, -0.1, -0.4, 0.5, -0.2, 0.1],
        "engaged": [40, 10, 5, 20, 8, 2],
        "lean_significant": [True, False, False, False, False, False],
        "reach_significant": [True, False, False, True, False, False],
    },
)

# Mentions per country (ISO 3166-1 alpha-3, as sifti's boundaries are keyed).
MENTIONS = pd.DataFrame(
    {
        "iso3": ["RUS", "UKR", "DEU", "FRA", "POL", "GBR", "USA", "CHN", "TUR"],
        "country": [
            "Russia",
            "Ukraine",
            "Germany",
            "France",
            "Poland",
            "United Kingdom",
            "United States",
            "China",
            "Türkiye",
        ],
        "mentions": [1530, 1210, 412, 298, 377, 260, 540, 190, 120],
    },
)


def published(seed: int = 3, rows: int = 600) -> pd.DataFrame:
    """Documents over four months: when each was published, its outlet's
    kind, and its regard score (-1 to 1), drifting negative in March."""
    generator = np.random.default_rng(seed)
    days = generator.integers(0, 120, rows)
    when = pd.Timestamp("2026-01-01", tz="UTC") + pd.to_timedelta(days, unit="D")
    score = np.clip(
        generator.normal(0.2 - 0.5 * ((days > 60) & (days < 90)), 0.35),
        -1,
        1,
    )
    kinds = generator.choice(["wire", "state", "independent"], rows, p=[0.5, 0.3, 0.2])
    return pd.DataFrame({"published_date": when, "kind": kinds, "score": score})


def survey(seed: int = 5) -> pd.DataFrame:
    """Analysts' answers (0: disagree, 1: agree) to three statements."""
    generator = np.random.default_rng(seed)
    leanings = {
        "The source is reliable": 0.7,
        "The claim is new": 0.45,
        "The claim is spreading": 0.25,
    }
    rows = [
        {
            "statement": statement,
            "answer": float(np.clip(generator.normal(mean, 0.25), 0, 1)),
        }
        for statement, mean in leanings.items()
        for _ in range(40)
    ]
    return pd.DataFrame(rows)


def scores_by_kind(seed: int = 9) -> pd.DataFrame:
    """Regard scores by outlet kind, for distributions."""
    frame = published(seed)
    return frame[["kind", "score"]]


def pole_shares() -> pd.DataFrame:
    """Each outlet kind's share of documents near each pole."""
    poles = ["Russia", "Europe", "United States", "China", "Ukraine"]
    shares = {
        "state": [0.42, 0.18, 0.20, 0.12, 0.08],
        "wire": [0.20, 0.25, 0.22, 0.08, 0.25],
    }
    return pd.DataFrame(
        [
            {"kind": kind, "pole": pole, "share": share}
            for kind, values in shares.items()
            for pole, share in zip(poles, values, strict=True)
        ],
    )


def claim_points(seed: int = 11) -> pd.DataFrame:
    """Claims laid out by similarity (x, y), in clusters, each with how
    often it's been heard."""
    generator = np.random.default_rng(seed)
    centers = [(-2.0, 1.0), (1.5, 1.5), (0.0, -1.8)]
    rows = []
    for cluster, (center_x, center_y) in enumerate(centers):
        for index in range(25):
            rows.append(
                {
                    "text_id": cluster * 100 + index,
                    "x": center_x + generator.normal(0, 0.6),
                    "y": center_y + generator.normal(0, 0.6),
                    "cluster": cluster,
                    "occurrences": int(generator.gamma(1.5, 6)),
                    "claim": f"Claim {cluster + 1}.{index + 1}",
                },
            )
    return pd.DataFrame(rows)
