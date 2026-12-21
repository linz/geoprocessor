from typing import TypedDict

from geoprocessor_pointcloud.stac.constants import COASTAL, LAND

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

COASTAL_CLASSES: dict[int, tuple[str, str]] = {
    40: ("bathymetric-point", "Bathymetric point, submerged topography"),
    41: ("water-surface", "Water surface"),
    43: ("submerged-object", "Submerged object, not otherwise specified"),
    45: ("no-bottom-found", "No-bottom-found"),
    64: ("submerged-aquatic-vegetation", "Submerged aquatic vegetation"),
}
"""The extra point classes of the New Zealand 3D Coastal Mapping TopoBathy LiDAR Specification v1.1, as (STAC `name`,
`title`), used for coastal datasets only: a land dataset may use 64 for something else.
https://www.linz.govt.nz/sites/default/files/doc/New%20Zealand%203D%20Coastal%20Mapping%20TopoBathy%20LiDAR%20Specification%20v1.1.pdf
"""


def get_class_names(domain: str = LAND) -> dict[int, tuple[str, str]]:
    """Get the (STAC `name`, `title`) of each known classification code of a dataset domain.

    Args:
        domain: the dataset domain, `land` or `coastal`. Defaults to `land`.

    Returns:
        the ASPRS standard classes, plus the 3D Coastal Mapping classes for a coastal dataset

    Example:
        >>> get_class_names("coastal")[64]
        ('submerged-aquatic-vegetation', 'Submerged aquatic vegetation')
        >>> 64 in get_class_names("land")
        False
    """
    if domain == COASTAL:
        return {**ASPRS_CLASSES, **COASTAL_CLASSES}
    return ASPRS_CLASSES


class ClassificationClass(TypedDict):
    """A STAC classification extension Class Object (https://github.com/stac-extensions/classification)."""

    value: int
    name: str
    title: str
    count: int
    percentage: float


def get_classification_classes(
    classification_counts: dict[int, int], class_names: dict[int, tuple[str, str]] | None = None
) -> list[ClassificationClass]:
    """Describe the point classes found in a point cloud as STAC `classification:classes`.

    Args:
        classification_counts: the number of points for each classification code, see `PointCloudStats`
        class_names: the (`name`, `title`) of each known code, see `get_class_names()`.
            Defaults to None = the ASPRS standard classes.

    Returns:
        one Class Object per code, sorted by code, with its `count` and its `percentage` of all the points (rounded to
        2 decimals). Codes not in `class_names` are named `class-<code>`.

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
    if class_names is None:
        class_names = ASPRS_CLASSES
    classes: list[ClassificationClass] = []
    for value, count in sorted(classification_counts.items()):
        name, title = class_names.get(value, (f"class-{value}", f"Class {value}"))
        percentage = round(count / total * 100, 2)
        classes.append({"value": value, "name": name, "title": title, "count": count, "percentage": percentage})
    return classes
