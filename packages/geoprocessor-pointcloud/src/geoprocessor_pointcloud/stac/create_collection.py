from typing import Any

from geoprocessor_pointcloud.stac.collection import PointCloudCollection, make_summaries
from geoprocessor_pointcloud.stac.collection_settings import PointCloudCollectionSettings
from geoprocessor_pointcloud.stac.constants import POINT_CLOUD
from geoprocessor_pointcloud.stac.title_description import make_description, make_title
from geoprocessor_stac.base_collection import (
    load_collection_for_resupply,
    merge_items_for_resupply,
    warn_if_delete_existing_items_is_ignored,
)
from geoprocessor_stac.util.stac_extensions import StacExtensions


def create_collection(
    items: list[dict[str, Any]], settings: PointCloudCollectionSettings, current_datetime: str, odr_url: str | None = None
) -> PointCloudCollection:
    """Create the STAC Collection of a point cloud dataset from its Items.

    To re-supply a published dataset, give its `odr_url`: the published Collection keeps its `id`, `created` and
    `linz:slug`, and a supplied Item replaces the published Item with the same `id`. With
    `settings.delete_existing_items`, only the supplied Items are kept.

    Args:
        items: the STAC Items of the dataset, or the new and changed Items of a re-supply
        settings: what the user told us about the dataset
        current_datetime: when the Collection is created or re-supplied
        odr_url: the folder of the published dataset, if this is a re-supply. Defaults to None.

    Returns:
        the Collection
    """
    if odr_url:
        collection = load_collection_for_resupply(
            odr_url,
            settings.collection_id,
            current_datetime,
            from_file=PointCloudCollection.from_file,
            linz_slug=settings.linz_slug,
        )
        if not settings.delete_existing_items:
            items = merge_items_for_resupply(collection.get_items_stac(), items)
        collection.reset_items()
        collection.reset_extent()
        collection.stac["providers"] = []
        collection.stac.update(
            {
                "linz:lifecycle": settings.lifecycle,
                "linz:geospatial_category": POINT_CLOUD,
                "linz:region": settings.region,
                "linz:security_classification": "unclassified",
            }
        )
    else:
        warn_if_delete_existing_items_is_ignored(settings.delete_existing_items, odr_url)

        collection = PointCloudCollection(
            settings.collection_id,
            current_datetime,
            fields={
                "linz:lifecycle": settings.lifecycle,
                "linz:geospatial_category": POINT_CLOUD,
                "linz:region": settings.region,
                "linz:security_classification": "unclassified",
                "linz:slug": settings.linz_slug,
            },
        )
    # Optional metadata - if not provided, the field will be removed from the Collection, as for raster.
    # On a re-supply, the arguments describe the dataset in full, so a published value must be passed again to keep it.
    if settings.geographic_description:
        collection.stac["linz:geographic_description"] = settings.geographic_description
    else:
        collection.stac.pop("linz:geographic_description", None)
    collection.add_providers(settings.providers)

    items = sorted(items, key=lambda item: str(item["id"]))

    for item in items:
        collection.add_item(item)

    collection.stac["summaries"] = make_summaries(items)
    collection.add_extension(StacExtensions.pointcloud.value)
    if "classification:classes" in collection.stac["summaries"]:
        collection.add_extension(StacExtensions.classification.value)

    # the title and description need the temporal extent, which the Items set
    collection.stac["title"] = make_title(collection.stac, settings.add_title_suffix)
    collection.stac["description"] = make_description(collection.stac)
    return collection
