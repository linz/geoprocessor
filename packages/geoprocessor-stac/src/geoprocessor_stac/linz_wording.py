"""LINZ wording shared by the STAC Collections of every product (raster and point cloud)."""

from geoprocessor_common.datetimes import convert_utc_to_nz_datetime, parse_rfc_3339_datetime
from geoprocessor_stac.base_collection import CollectionDict

HUMAN_READABLE_REGIONS = {
    "antarctica": "Antarctica",
    "auckland": "Auckland",
    "bay-of-plenty": "Bay of Plenty",
    "canterbury": "Canterbury",
    "gisborne": "Gisborne",
    "global": "Global",
    "hawkes-bay": "Hawke's Bay",
    "manawatu-whanganui": "Manawatū-Whanganui",
    "marlborough": "Marlborough",
    "nelson": "Nelson",
    "new-zealand": "New Zealand",
    "northland": "Northland",
    "otago": "Otago",
    "pacific-islands": "Pacific Islands",
    "southland": "Southland",
    "taranaki": "Taranaki",
    "tasman": "Tasman",
    "waikato": "Waikato",
    "wellington": "Wellington",
    "west-coast": "West Coast",
    "chatham-islands": "Chatham Islands",
    "offshore-islands": "Offshore Islands",
}

LIFECYCLES = ["under development", "preview", "ongoing", "completed", "deprecated"]

LIFECYCLE_SUFFIXES = {
    "preview": "- Preview",
    "ongoing": "- Draft",
}

# DOMAINS
LAND = "land"
COASTAL = "coastal"
DATA_DOMAINS = {
    LAND: "",
    COASTAL: "Coastal",
}


def _capture_years(stac: CollectionDict, used_for: str) -> tuple[int, int]:
    """Get the start and end year of the Collection, in New Zealand time."""
    temporal_extent = extent["temporal"]["interval"] if (extent := stac.get("extent")) else None
    if not temporal_extent:
        raise ValueError(f"temporal extent must be set before capturing years for {used_for}")
    start_year = convert_utc_to_nz_datetime(parse_rfc_3339_datetime(temporal_extent[0][0])).year
    end_year = convert_utc_to_nz_datetime(parse_rfc_3339_datetime(temporal_extent[0][1])).year
    return start_year, end_year


def _combine_with_region(region: str, term: str | None) -> str:
    """Combine a region with a location term, avoiding repeated region text."""
    if not term:
        return region
    if region.lower() in term.lower():
        return term
    return f"{region} - {term}"
