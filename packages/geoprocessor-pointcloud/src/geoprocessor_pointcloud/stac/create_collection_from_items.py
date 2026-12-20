import os

from geoprocessor_pointcloud.stac.collection import PointCloudCollection
from geoprocessor_pointcloud.stac.collection_context import CollectionSettings
from geoprocessor_pointcloud.stac.create_collection import create_pointcloud_collection
from geoprocessor_stac.base_collection import COLLECTION_FILE_NAME, NoItemsError, read_items
from linz_logger import get_log


def create_collection_from_items(
    uri: str, settings: CollectionSettings, concurrency: int, current_datetime: str, odr_url: str | None = None
) -> PointCloudCollection:
    """Create the point cloud Collection from the Items in `uri`, and write it next to them as `collection.json`.

    Args:
        uri: the folder (S3 or local) that has the Items, where the Collection is written
        settings: what the user told us about the dataset
        concurrency: number of Item files to read at the same time
        current_datetime: when the Collection is created or re-supplied
        odr_url: the folder of the published dataset, if this is a re-supply. Defaults to None.

    Raises:
        NoItemsError: if no Item in `uri` belongs to the Collection

    Returns:
        the Collection that was written
    """
    items = read_items(uri, settings.collection_id, concurrency)
    if not items:
        get_log().error(f"Collection {settings.collection_id} has no items. Collection will not be created.")
        raise NoItemsError(f"Collection {settings.collection_id} has no items")

    collection = create_pointcloud_collection(items, settings, current_datetime, odr_url)
    destination = os.path.join(uri, COLLECTION_FILE_NAME)
    collection.write_to(destination)
    get_log().info("Collection created", item_count=len(items), resupply=bool(odr_url), destination=destination)
    return collection
