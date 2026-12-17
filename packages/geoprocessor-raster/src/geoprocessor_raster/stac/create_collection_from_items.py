import json
import os
from typing import TYPE_CHECKING

from boto3 import client
from geoprocessor_common.cli.cli_helper import get_geometry_from_geojson_feature, get_non_empty_features
from geoprocessor_common.files.files_helper import SUFFIX_FOOTPRINT
from geoprocessor_common.files.fs import list_file_names
from geoprocessor_common.files.fs_s3 import bucket_name_from_path, get_object_parallel_multithreading, prefix_from_path, read
from geoprocessor_common.log.time_helper import time_in_ms
from geoprocessor_raster.stac.collection import CAPTURE_DATES_FILE_NAME, ImageryCollection
from geoprocessor_raster.stac.collection_context import CollectionContext
from geoprocessor_raster.stac.create_stac import create_collection
from geoprocessor_stac.base_collection import COLLECTION_FILE_NAME, NoItemsError, read_items
from linz_logger import get_log
from shapely.geometry.base import BaseGeometry

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client
else:
    S3Client = dict


def read_capture_area_polygons(uri: str, supplied_capture_area: str | None, concurrency: int) -> list[BaseGeometry]:
    """The polygons for the capture area: from the supplied capture area, or else from the footprint files in `uri`."""
    polygons = []
    if supplied_capture_area:
        content = json.loads(read(supplied_capture_area))
        for feature in get_non_empty_features(content, supplied_capture_area):
            polygons.append(get_geometry_from_geojson_feature(feature, supplied_capture_area))
        return polygons

    s3_client: S3Client = client("s3")
    footprint_files = [
        os.path.join(prefix_from_path(uri), name) for name in list_file_names(uri, suffix=SUFFIX_FOOTPRINT, recursive=True)
    ]
    for key, result in get_object_parallel_multithreading(bucket_name_from_path(uri), footprint_files, s3_client, concurrency):
        for feature in get_non_empty_features(json.load(result["Body"]), key):
            polygons.append(get_geometry_from_geojson_feature(feature, key))
    return polygons


# pylint: disable=too-many-positional-arguments
def create_collection_from_items(
    collection_context: CollectionContext,
    uri: str,
    concurrency: int,
    current_datetime: str,
    odr_url: str | None = None,
    supplied_capture_area: str | None = None,
    simplified_capture_area: bool = False,
) -> ImageryCollection:
    """Create a STAC Collection from the STAC Items already written to `uri`, and write it alongside them.

    Items whose `collection` does not match `collection_context.collection_id` are skipped. Unless a
    capture area is supplied, one is generated from any footprint files found next to the Items.

    Args:
        collection_context: context to create the Collection, including the Collection ID to match Items against
        uri: s3 path holding the STAC Items, and the write location of the Collection
        concurrency: number of files to read concurrently
        current_datetime: date and time for setting consistent update and/or creation timestamps
        odr_url: S3 URL of the already published dataset (if this is a resupply). Defaults to None.
        supplied_capture_area: s3 path to an externally supplied EPSG:4326 capture area. Defaults to None.
            Ignored if `collection_context.add_capture_dates` is set, which supplies the capture area
            from the Collection's capture dates file.
        simplified_capture_area: whether the Item footprints have been simplified. Defaults to False.

    Raises:
        NoItemsError: if no Item in `uri` belongs to this Collection

    Returns:
        the ImageryCollection that was written
    """
    start_time = time_in_ms()
    collection_id = collection_context.collection_id
    if not collection_id:
        raise ValueError("a collection_id is needed to find the Collection's Items")

    if collection_context.add_capture_dates:
        supplied_capture_area = os.path.join(uri, CAPTURE_DATES_FILE_NAME)
        get_log().info("Using capture dates file to generate capture area", capture_dates_path=supplied_capture_area)

    # 1. Items: read, filtered to this Collection and sorted by id, by the core
    items_to_add = read_items(uri, collection_id, concurrency, recursive=True)
    if not items_to_add:
        get_log().error(f"Collection {collection_id} has no items. Collection will not be created.")
        raise NoItemsError(f"Collection {collection_id} has no items")

    # 2. Capture area polygons: from the supplied capture area, or else from the footprint files
    polygons = read_capture_area_polygons(uri, supplied_capture_area, concurrency)

    collection = create_collection(
        collection_context=collection_context,
        current_datetime=current_datetime,
        stac_items=items_to_add,
        item_polygons=polygons,
        uri=uri,
        odr_url=odr_url,
        supplied_capture_area=supplied_capture_area,
        simplified_capture_area=simplified_capture_area,
    )

    destination = os.path.join(uri, COLLECTION_FILE_NAME)
    collection.write_to(destination)

    get_log().info(
        "Collection created",
        item_count=len(items_to_add),
        duration=time_in_ms() - start_time,
        destination=destination,
    )
    return collection
