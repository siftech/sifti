"""What to show when filters leave nothing: a quiet placeholder, not a
chart with empty axes."""

from sifti.dash import EmptyState


def example():
    return EmptyState("No documents match these filters.")
