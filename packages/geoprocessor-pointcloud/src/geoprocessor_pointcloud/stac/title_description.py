from geoprocessor_stac.base_collection import CollectionDict
from geoprocessor_stac.linz_wording import (
    HUMAN_READABLE_REGIONS,
    LIFECYCLE_SUFFIXES,
    _capture_years,
    _combine_with_region,
)


def _format_capture_years(stac: CollectionDict, used_for: str) -> str:
    """The capture years in New Zealand time, e.g. "2024" or "2023-2024"."""
    start_year, end_year = _capture_years(stac, used_for)
    return str(start_year) if start_year == end_year else f"{start_year}-{end_year}"


def make_title(stac: CollectionDict, add_title_suffix: bool = True) -> str:
    """Make the title of a point cloud Collection, after the elevation naming
    (https://github.com/linz/elevation/blob/master/docs/naming.md):
    `[Region][ - Geographic Description] LiDAR Point Cloud ([year(s)])[ - lifecycle]`.

    Args:
        stac: the Collection, with its temporal extent already set
        add_title_suffix: add the lifecycle suffix, e.g. "- Draft". Defaults to True.

    Returns:
        the title

    Example:
        >>> stac = {"linz:region": "wellington", "linz:lifecycle": "ongoing",
        ...         "extent": {"temporal": {"interval": [["2023-12-31T11:00:00Z", "2024-02-01T11:00:00Z"]]}}}
        >>> make_title(stac)
        'Wellington LiDAR Point Cloud (2024) - Draft'
    """
    region = _combine_with_region(HUMAN_READABLE_REGIONS[stac["linz:region"]], stac.get("linz:geographic_description"))
    suffix = LIFECYCLE_SUFFIXES.get(stac["linz:lifecycle"]) if add_title_suffix else None
    return " ".join(filter(None, [region, "LiDAR Point Cloud", f"({_format_capture_years(stac, 'title')})", suffix]))


def make_description(stac: CollectionDict) -> str:
    """Make the description of a point cloud Collection.

    Args:
        stac: the Collection, with its temporal extent already set

    Returns:
        the description

    Example:
        >>> stac = {"linz:region": "hawkes-bay",
        ...         "extent": {"temporal": {"interval": [["2022-12-31T11:00:00Z", "2024-02-01T11:00:00Z"]]}}}
        >>> make_description(stac)
        "LiDAR point cloud within the Hawke's Bay region captured in 2023-2024."
    """
    region = HUMAN_READABLE_REGIONS[stac["linz:region"]]
    return f"LiDAR point cloud within the {region} region captured in {_format_capture_years(stac, 'description')}."
