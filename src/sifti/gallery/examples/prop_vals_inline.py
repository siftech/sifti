"""Properties and their values, compact: a muted label over each value's
chips, with a list's first few shown and the rest counted."""

from sifti.dash import PropVals


def example():
    return PropVals(
        {
            "Corpus": "Sanctions coverage",
            "Documents": "2,041",
            "Languages": ["Russian", "English", "Ukrainian", "German", "French"],
            "Updated": "2026-12-20",
        },
        layout="inline",
    )
