from typing import TypedDict

ASPRS_CLASSES: dict[int, tuple[str, str]] = {
    0: ("never-classified", "Created, never classified"),
    1: ("unclassified", "Unclassified"),
    2: ("ground", "Ground"),
    3: ("low-vegetation", "Low vegetation"),
    4: ("medium-vegetation", "Medium vegetation"),
    5: ("high-vegetation", "High vegetation"),
    6: ("building", "Building"),
    7: ("low-noise", "Low point (noise)"),
    9: ("water", "Water"),
    10: ("rail", "Rail"),
    11: ("road-surface", "Road surface"),
    13: ("wire-guard", "Wire - guard (shield)"),
    14: ("wire-conductor", "Wire - conductor (phase)"),
    15: ("transmission-tower", "Transmission tower"),
    16: ("wire-structure-connector", "Wire-structure connector (insulator)"),
    17: ("bridge-deck", "Bridge deck"),
    18: ("high-noise", "High noise"),
    19: ("overhead-structure", "Overhead structure"),
    20: ("ignored-ground", "Ignored ground"),
    21: ("snow", "Snow"),
    22: ("temporal-exclusion", "Temporal exclusion"),
}
"""The ASPRS standard point classes of LAS 1.4 (R15), as (STAC `name`, `title`).
8 and 12 are reserved in LAS 1.4, 23 to 63 are reserved and 64 to 255 are user definable."""


class ClassificationClass(TypedDict):
    """A STAC classification extension Class Object (https://github.com/stac-extensions/classification)."""

    value: int
    name: str
    title: str
    count: int
    percentage: float


def get_classification_classes(classification_counts: dict[int, int]) -> list[ClassificationClass]:
    """Describe the point classes found in a point cloud as STAC `classification:classes`.

    Args:
        classification_counts: the number of points for each classification code, see `PointCloudStats`

    Returns:
        one Class Object per code, sorted by code, with its `count` and its `percentage` of all the points (rounded to
        2 decimals). Codes that are not ASPRS standard classes are named `class-<code>`.

    Example:
        >>> ground, building = get_classification_classes({6: 237, 2: 263})
        >>> ground
        {'value': 2, 'name': 'ground', 'title': 'Ground', 'count': 263, 'percentage': 52.6}
        >>> building
        {'value': 6, 'name': 'building', 'title': 'Building', 'count': 237, 'percentage': 47.4}
        >>> get_classification_classes({64: 10})
        [{'value': 64, 'name': 'class-64', 'title': 'Class 64', 'count': 10, 'percentage': 100.0}]
    """
    # every point has a Classification value, so the counts add up to the number of points (`pc:count`)
    total = sum(classification_counts.values())
    classes: list[ClassificationClass] = []
    for value, count in sorted(classification_counts.items()):
        name, title = ASPRS_CLASSES.get(value, (f"class-{value}", f"Class {value}"))
        percentage = round(count / total * 100, 2)
        classes.append({"value": value, "name": name, "title": title, "count": count, "percentage": percentage})
    return classes
