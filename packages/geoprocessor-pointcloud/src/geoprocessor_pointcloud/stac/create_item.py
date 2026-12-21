from importlib.metadata import version
from typing import TypedDict

from geoprocessor_common.files import fs
from geoprocessor_common.files.files_helper import ContentType
from geoprocessor_pdal.pdal_stats import PointCloudStats
from geoprocessor_pointcloud.stac.classification import ClassificationClass, get_classification_classes
from geoprocessor_stac.asset import AssetDict
from geoprocessor_stac.base_item import (
    STACItem,
    STACProcessingSoftwarePdal,
    create_asset,
    create_processing,
    get_commit_url,
)
from geoprocessor_stac.util.stac_extensions import StacExtensions
from linz_logger import get_log

_ClassificationFields = TypedDict("_ClassificationFields", {"classification:classes": list[ClassificationClass]}, total=False)


class PointCloudAssetDict(
    AssetDict, _ClassificationFields
):  # pylint: disable=inherit-non-class,duplicate-bases  # pylint does not see a TypedDict(...) call as a class
    """A COPC asset, with the point classes it contains (https://github.com/stac-extensions/classification)."""


# pylint: disable=too-many-arguments
# pylint: disable=too-many-positional-arguments
def create_item(
    asset_path: str,
    tile_name: str,
    stats: PointCloudStats,
    start_datetime: str,
    end_datetime: str,
    collection_id: str,
    pdal_version: str,
    current_datetime: str,
    asset_checksum: str | None = None,
) -> STACItem:
    """Create the STAC Item for a COPC file, with the file as its `data` asset.

    The Item has the point cloud extension fields (`pc:count`, `pc:type`, `pc:schemas`, and `pc:density` and
    `pc:statistics` when PDAL could work them out), and the asset lists the
    point classes it contains with the classification extension (`classification:classes`). `pc:encoding` was removed
    in the point cloud extension v2.0.0: the asset media type says the file is COPC.

    Args:
        asset_path: path of the COPC file (S3 or local)
        tile_name: the tile name, used as the Item id, e.g. "BY16_5000_0410"
        stats: what `pdal info` read from the COPC file, see `get_pdal_stats()`
        start_datetime: start of the capture, e.g. "2024-01-01T00:00:00Z"
        end_datetime: end of the capture
        collection_id: id of the Collection the Item belongs to
        pdal_version: the PDAL version that wrote the COPC file, see `get_pdal_version()`
        current_datetime: when the Item is created, used for every `created`, `updated` and `processing:datetime`
        asset_checksum: multihash of the COPC file, if it is already known. Defaults to None = compute it.

    Returns:
        the STAC Item
    """
    checksum = fs.multihash(asset_path) if asset_checksum is None else asset_checksum

    item = STACItem(tile_name, current_datetime)
    asset = create_asset(asset_path, ContentType.COPC.value, checksum, current_datetime, roles=["data"])
    if stats.classification_counts:  # `classification:classes` needs at least one class
        classified_asset: PointCloudAssetDict = {
            **asset,
            "classification:classes": get_classification_classes(stats.classification_counts),
        }
        asset = classified_asset
        item.add_extension(StacExtensions.classification.value)
    item.add_asset("data", asset)
    software: STACProcessingSoftwarePdal = {
        "pdal": pdal_version,
        "geoprocessor-pointcloud": version("geoprocessor-pointcloud"),
        "linz/geoprocessor": get_commit_url(),
    }
    item.update_processing(create_processing(software, current_datetime))
    item.update_properties({"pc:count": stats.count, "pc:type": "lidar", "pc:schemas": stats.schema})
    if stats.density is not None:
        item.update_properties({"pc:density": round(stats.density, 2)})
    if stats.statistics:
        item.update_properties({"pc:statistics": stats.statistics})
    item.add_extension(StacExtensions.pointcloud.value)
    item.update_datetime(start_datetime, end_datetime)
    item.update_spatial(stats.geometry_wgs84, stats.bbox_wgs84)
    item.add_collection(collection_id)

    get_log().info("Point cloud Item created", path=asset_path)
    return item
