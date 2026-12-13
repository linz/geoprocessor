"""Title and description wording for imagery and elevation (raster) STAC Collections.

The naming rules come from:
- https://github.com/linz/imagery/blob/master/docs/naming.md
- https://github.com/linz/elevation/blob/master/docs/naming.md
"""

from typing import Any, TypedDict

from geoprocessor_common.datetimes import convert_utc_to_nz_datetime, parse_rfc_3339_datetime
from geoprocessor_raster.stac.collection_context import CollectionContext
from geoprocessor_raster.stac.constants import (
    ANCILLARY_AERIAL_PHOTOS,
    ANCILLARY_NEAR_INFRARED_AERIAL_PHOTOS,
    DATA_CATEGORIES,
    DATA_DOMAINS,
    DEM,
    DEM_HILLSHADE,
    DEM_HILLSHADE_IGOR,
    DSM,
    DSM_HILLSHADE,
    DSM_HILLSHADE_IGOR,
    INTENSITY,
    NEAR_INFRARED_AERIAL_PHOTOS,
    NEAR_INFRARED_SATELLITE_IMAGERY,
    RURAL_AERIAL_PHOTOS,
    SATELLITE_IMAGERY,
    SCANNED_AERIAL_PHOTOS,
    URBAN_AERIAL_PHOTOS,
)
from geoprocessor_stac.linz_wording import HUMAN_READABLE_REGIONS, LIFECYCLE_SUFFIXES

ANY_ORTHO_AERIAL_PHOTOS = {
    ANCILLARY_AERIAL_PHOTOS,
    ANCILLARY_NEAR_INFRARED_AERIAL_PHOTOS,
    URBAN_AERIAL_PHOTOS,
    RURAL_AERIAL_PHOTOS,
    NEAR_INFRARED_AERIAL_PHOTOS,
}
ANY_SATELLITE_IMAGERY = {SATELLITE_IMAGERY, NEAR_INFRARED_SATELLITE_IMAGERY}
IMAGERY = {SCANNED_AERIAL_PHOTOS, *ANY_SATELLITE_IMAGERY, *ANY_ORTHO_AERIAL_PHOTOS}
ELEVATION = {DEM, DSM}
HILLSHADES = {DEM_HILLSHADE, DEM_HILLSHADE_IGOR, DSM_HILLSHADE, DSM_HILLSHADE_IGOR}
ANCILLARY_CATEGORIES = {ANCILLARY_AERIAL_PHOTOS, ANCILLARY_NEAR_INFRARED_AERIAL_PHOTOS}
GSD_UNIT = "m"


class CategoryWording(TypedDict):
    title: str
    description: str


# When an ancillary category is published as part of a named event, the title/description
# read as plain (non-ancillary) orthophotography instead of "Ancillary ...".
EVENTS: dict[str, CategoryWording] = {
    ANCILLARY_AERIAL_PHOTOS: {"title": "Aerial Photos", "description": "Orthophotography"},
    ANCILLARY_NEAR_INFRARED_AERIAL_PHOTOS: {
        "title": "Near-Infrared Aerial Photos",
        "description": "Near-infrared orthophotography",
    },
}
# The opening words of each imagery and elevation description
BASE_DESCRIPTIONS: dict[str, str] = {
    SCANNED_AERIAL_PHOTOS: "Scanned aerial imagery",
    SATELLITE_IMAGERY: "Satellite imagery",
    NEAR_INFRARED_SATELLITE_IMAGERY: "Near-infrared satellite imagery",
    ANCILLARY_AERIAL_PHOTOS: "Ancillary orthophotography",
    ANCILLARY_NEAR_INFRARED_AERIAL_PHOTOS: "Ancillary near-infrared orthophotography",
    URBAN_AERIAL_PHOTOS: "Orthophotography",
    RURAL_AERIAL_PHOTOS: "Orthophotography",
    NEAR_INFRARED_AERIAL_PHOTOS: "Near-infrared orthophotography",
    DEM: "Digital Elevation Model",
    DSM: "Digital Surface Model",
    INTENSITY: "Intensity Raster",
}


class SubtypeParameterError(Exception):
    def __init__(self, category: str) -> None:
        self.message = f"Unrecognised/Unimplemented Subtype Parameter: {category}"


class MissingMetadataError(Exception):
    def __init__(self, metadata: str) -> None:
        self.message = f"Missing metadata: {metadata}"


def make_title(stac: dict[str, Any], context: CollectionContext) -> str:
    """Make the Collection title from its STAC metadata.
    Satellite Imagery / Near-Infrared Satellite Imagery / Urban Aerial Photos / Rural Aerial Photos /
    Near-Infrared Aerial Photos / Ancillary Aerial Photos / Ancillary Near-Infrared Aerial Photos /
    Scanned Aerial Photos:
      https://github.com/linz/imagery/blob/master/docs/naming.md
    DEM / DSM / Intensity / DEM Hillshade / DEM Hillshade Igor / DSM Hillshade / DSM Hillshade Igor:
      https://github.com/linz/elevation/blob/master/docs/naming.md

    Args:
        stac: the STAC Collection, with its temporal extent already set
        context: gives the GSD, domain and whether to add the lifecycle suffix

    Raises:
        MissingMetadataError: if required metadata is missing
        SubtypeParameterError: if category is not recognised

    Returns:
        Dataset Title
    """
    category = stac["linz:geospatial_category"]
    is_ancillary_event = category in ANCILLARY_CATEGORIES and bool(stac.get("linz:event_name"))

    # format optional metadata
    geographic_description = stac.get("linz:geographic_description")
    historic_survey_number = stac.get("linz:historic_survey_number")

    # format region
    region = HUMAN_READABLE_REGIONS[stac["linz:region"]]

    # format date
    start_year, end_year = _capture_years(stac, "title")
    date = f"({start_year})" if start_year == end_year else f"({start_year}-{end_year})"

    # format gsd
    gsd_str = f"{context.gsd}{GSD_UNIT}"

    # determine suffix based on its lifecycle
    lifecycle_suffix = LIFECYCLE_SUFFIXES.get(stac["linz:lifecycle"], "") if context.add_title_suffix else None
    event_name = stac.get("linz:event_name")

    if category == SCANNED_AERIAL_PHOTOS:
        if not historic_survey_number:
            raise MissingMetadataError("historic_survey_number")
        components = [
            _combine_with_event(geographic_description or region, event_name),
            gsd_str,
            historic_survey_number,
            date,
            lifecycle_suffix,
        ]

    elif category in {*ANY_SATELLITE_IMAGERY, *ANY_ORTHO_AERIAL_PHOTOS}:
        category_title = EVENTS[category]["title"] if is_ancillary_event else DATA_CATEGORIES[category]
        components = [
            _combine_with_event(geographic_description or region, event_name),
            gsd_str,
            category_title,
            date,
            lifecycle_suffix,
        ]

    elif category in {*ELEVATION, INTENSITY}:
        components = [
            _combine_with_region(region, _combine_with_event(geographic_description, event_name)),
            DATA_DOMAINS[context.domain],
            "LiDAR",
            gsd_str,
            DATA_CATEGORIES[category],
            date,
            lifecycle_suffix,
        ]

    elif category in HILLSHADES:
        components = [
            region,
            DATA_DOMAINS[context.domain],
            gsd_str,
            DATA_CATEGORIES[category],
        ]

    else:
        raise SubtypeParameterError(category)

    return " ".join(filter(None, components))


def make_description(stac: dict[str, Any], context: CollectionContext) -> str:
    """Make the description for imagery and elevation datasets.
    Urban / Rural Aerial Photos / Near-Infrared Aerial Photos:
      [Orthophotography / Near-infrared orthophotography] within the [Region] region captured in the
      [year(s)] flying season.
    Ancillary Aerial Photos / Ancillary Near-Infrared Aerial Photos:
      [Ancillary orthophotography / Ancillary near-infrared orthophotography] within the [Region] region
      captured in the [year(s)] flying season. If published as part of a named event, the "Ancillary"
      prefix is dropped and the description reads as plain (near-infrared) orthophotography instead.
    DEM / DSM:
      [Digital Elevation Model / Digital Surface Model] within the [Region] region captured in [year(s)].
    Intensity:
      Intensity Raster within the [Region] region captured in [year(s)].
    DEM/DSM Hillshade / Hillshade Igor:
      [Digital Elevation Model / Digital Surface Model] [mono-directional / whiter multi-directional]
      hillshade derived from 1m LiDAR. Gaps filled with lower resolution elevation data (8m contour) as needed.
    Satellite Imagery / Near-Infrared Satellite Imagery / Scanned Aerial Photos:
      [Satellite imagery / Near-infrared satellite imagery / Scanned aerial imagery] within the [Region]
      region captured in [year(s)].

    If `linz:event_name` is set, the description is suffixed with
    ", published as a record of the [event name] event."

    Args:
        stac: the STAC Collection, with its temporal extent already set
        context: gives the GSD and domain

    Raises:
        SubtypeParameterError: if category is not recognised

    Returns:
        Dataset Description
    """
    category = stac["linz:geospatial_category"]

    components = [DATA_DOMAINS[context.domain] if category in {*ELEVATION, *HILLSHADES, INTENSITY} else None]
    if category in {*IMAGERY, *ELEVATION, INTENSITY}:
        components.extend(_get_imagery_description_components(stac))
    elif category in HILLSHADES:
        components.extend(_get_hillshade_description_components(stac, context))
    else:
        raise SubtypeParameterError(category)

    return " ".join(filter(None, components)) + (
        f", published as a record of the {stac['linz:event_name']} event." if stac.get("linz:event_name") else "."
    )


def _capture_years(stac: dict[str, Any], used_for: str) -> tuple[int, int]:
    """Get the start and end year of the Collection, in New Zealand time."""
    temporal_extent = stac.get("extent", {}).get("temporal", {}).get("interval")
    if not temporal_extent:
        raise ValueError(f"temporal extent must be set before capturing years for {used_for}")
    start_year = convert_utc_to_nz_datetime(parse_rfc_3339_datetime(temporal_extent[0][0])).year
    end_year = convert_utc_to_nz_datetime(parse_rfc_3339_datetime(temporal_extent[0][1])).year
    return start_year, end_year


def _combine_with_event(term: str | None, event_name: str | None) -> str | None:
    """Combine a location/description term with an event name, without repeating an overlapping term."""
    if not event_name:
        return term
    if not term:
        return event_name
    if term.lower() in event_name.lower():
        return event_name
    if event_name.lower() in term.lower():
        return term
    return f"{term} {event_name}"


def _combine_with_region(region: str, term: str | None) -> str:
    """Combine a region with a location term, avoiding repeated region text."""
    if not term:
        return region
    if region.lower() in term.lower():
        return term
    return f"{region} - {term}"


def _get_imagery_description_components(stac: dict[str, Any]) -> list[str | None]:
    start_year, end_year = _capture_years(stac, "description")

    category = stac["linz:geospatial_category"]
    is_ancillary_event = category in ANCILLARY_CATEGORIES and bool(stac.get("linz:event_name"))

    base_description = EVENTS[category]["description"] if is_ancillary_event else BASE_DESCRIPTIONS[category]

    return [
        base_description,
        "within the",
        HUMAN_READABLE_REGIONS[stac["linz:region"]],
        "region captured in",
        "the" if category in ANY_ORTHO_AERIAL_PHOTOS else None,
        str(start_year) if start_year == end_year else f"{start_year}-{end_year}",
        "flying season" if category in ANY_ORTHO_AERIAL_PHOTOS else None,
    ]


def _get_hillshade_description_components(stac: dict[str, Any], context: CollectionContext) -> list[str]:
    """Generates the description for hillshade datasets."""

    region = HUMAN_READABLE_REGIONS[stac["linz:region"]]
    category = DATA_CATEGORIES[stac["linz:geospatial_category"]]
    category_prefix = category[0:3]  # e.g. "dem" or "dsm"
    category_suffix = category[4:]  # e.g. "hillshade" or "hillshade-igor"
    gsd_str = f"{context.gsd}{GSD_UNIT}"

    if category_suffix == "Hillshade":
        shading_option = "GDAL’s default hillshading parameters of 315˚ azimuth and 45˚ elevation angle"
    else:
        shading_option = (
            "the -igor option in GDAL. This renders a softer hillshade that tries to minimize effects on other map features"
        )

    return [
        "Hillshade generated from the",
        region,
        "LiDAR" if gsd_str != "8m" else "Contour-Derived",
        gsd_str,
        category_prefix,
        "using",
        shading_option,
    ]
