"""Small chips, one per item, to check, look into, or remove: the topics a
view is filtered to, say. An item's color fills its chip."""

from sifti.mantine import Nuggets


def example():
    topics = [
        {"name": "Sanctions"},
        {"name": "Energy", "color": "#fde68a"},
        {"name": "Grain corridor"},
        {"name": "Ceasefire"},
    ]
    return Nuggets("gallery_topic", topics, delete=True, label="Topics")
