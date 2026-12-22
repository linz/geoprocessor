from typing import Any

from geoprocessor_raster.stac.capture_area import get_capture_area_description
from geoprocessor_raster.stac.collection import ImageryCollection
from geoprocessor_raster.stac.collection_settings import RasterCollectionSettings
from geoprocessor_raster.stac.constants import BASEMAPS_CATEGORIES
from geoprocessor_raster.stac.title_description import make_description, make_title
from geoprocessor_stac.base_collection import (
    load_collection_for_resupply,
    merge_items_for_resupply,
    warn_if_delete_existing_items_is_ignored,
)
from linz_logger import get_log
from shapely.geometry.base import BaseGeometry


# pylint: disable=too-many-positional-arguments
def create_collection(
    collection_settings: RasterCollectionSettings,
    current_datetime: str,
    stac_items: list[dict[Any, Any]],
    item_polygons: list[BaseGeometry],
    uri: str,
    odr_url: str | None = None,
    supplied_capture_area: str | None = None,
    simplified_capture_area: bool = False,
) -> ImageryCollection:
    """Create an ImageryCollection object.
    If `item_polygons` is not empty, it will add a generated capture area to the collection.

    Args:
        collection_settings: context to create the Collection
        current_datetime: datetime string that represents the current time when the item is created.
        stac_items: list of STAC Items to be added as links to the Collection
        item_polygons: list of polygons of the items linked to the Collection
        uri: path of the dataset
        odr_url: path of the published dataset. Defaults to None.
        supplied_capture_area: Externally supplied capture area, if applicable. Defaults to None.
        simplified_capture_area: Whether the capture area is created from simplified footprints. Defaults to False.

    Returns:
        an ImageryCollection object
    """
    if odr_url:
        load_existing_capture_area = not (collection_settings.delete_existing_items or supplied_capture_area)
        collection = load_collection_for_resupply(
            odr_url,
            collection_settings.collection_id,
            current_datetime,
            linz_slug=collection_settings.linz_slug,
            from_file=lambda path: ImageryCollection.from_file(path, load_existing_capture_area),
        )
        collection.update(collection_settings, current_datetime)
        if not collection_settings.delete_existing_items:
            published_items = collection.get_items_stac()
            supplied_ids = {item["id"] for item in stac_items}
            for replaced in (item for item in published_items if item["id"] in supplied_ids):
                collection.remove_item_geometry_from_capture_area(replaced)
            stac_items = merge_items_for_resupply(published_items, stac_items)
        # Remove all Item links
        collection.reset_items()
        # Empty extents so they can be recalculated
        collection.reset_extent()

    else:
        warn_if_delete_existing_items_is_ignored(collection_settings.delete_existing_items, odr_url)
        collection = ImageryCollection(
            context=collection_settings,
            created_datetime=current_datetime,
            updated_datetime=current_datetime,
        )

    for item in stac_items:
        collection.add_item(item)

    # At this stage the title and description can be set using the temporal extent for the dates
    if not collection_settings.keep_title or not odr_url:
        collection.stac["title"] = make_title(collection.stac, collection_settings)
    if not collection_settings.keep_description or not odr_url:
        collection.stac["description"] = make_description(collection.stac, collection_settings)

    if collection_settings.add_capture_dates:
        collection.add_capture_dates(uri)

    if item_polygons:
        capture_area_asset_description = get_capture_area_description(
            is_supplied=bool(supplied_capture_area), is_simplified=simplified_capture_area
        )
        collection.add_capture_area(item_polygons, uri, capture_area_asset_description)
        get_log().info(
            "Capture area created",
        )

    if collection.stac["linz:geospatial_category"] in BASEMAPS_CATEGORIES:
        collection.add_basemaps_links()

    return collection
