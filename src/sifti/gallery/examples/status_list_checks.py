"""Rows each marked passed, failed, or neutral (a note): a file's checks,
say, with what failed explained."""

from sifti.status import StatusItem, StatusList


def example():
    return StatusList(
        [
            StatusItem("Every document has a date", "passed"),
            StatusItem(
                "Languages are known",
                "failed",
                detail="41 documents have no language: they're left out of translation.",
            ),
            StatusItem("2,041 documents, 6 outlets"),  # neutral: what it is
        ],
    )
