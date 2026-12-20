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
