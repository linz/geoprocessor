from dataclasses import dataclass
from importlib.metadata import version

from geoprocessor_common.files import fs
from geoprocessor_common.files.files_helper import ContentType
from geoprocessor_pdal.pdal_stats import PointCloudStats
from geoprocessor_pointcloud.stac.classification import get_class_names, get_classification_classes
from geoprocessor_stac.base_item import (
    STACItem,
    STACProcessingSoftwarePdal,
    create_asset,
    create_processing,
    get_commit_url,
)
from geoprocessor_stac.linz_wording import LAND
from geoprocessor_stac.util.stac_extensions import StacExtensions
from linz_logger import get_log


@dataclass(frozen=True)
class ItemSettings:
    """What every STAC Item of a run shares."""

    collection_id: str
    start_datetime: str
    """start of the capture, RFC 3339 UTC, e.g. "2023-12-31T11:00:00Z" """
    end_datetime: str
    """end of the capture, RFC 3339 UTC"""
    current_datetime: str
    """when the run started, used for every `created`, `updated` and `processing:datetime`"""
    pdal_version: str
    domain: str = LAND
    """the dataset domain, `land` or `coastal`, which decides the class names"""


def create_item(
    asset_path: str,
    tile_name: str,
    stats: PointCloudStats,
    settings: ItemSettings,
    asset_checksum: str | None = None,
) -> STACItem:
    """Create the STAC Item for a COPC file, with the file as its `data` asset.

    The Item has the point cloud extension fields (`pc:count`, `pc:type`, `pc:schemas`, and `pc:density` and
    `pc:statistics` when PDAL could work them out), and the point classes it contains with the classification
    extension (`classification:classes`). `pc:encoding` was removed in the point cloud extension v2.0.0: the asset
    media type says the file is COPC.

    Args:
        asset_path: path of the COPC file (S3 or local)
        tile_name: the tile name, used as the Item id, e.g. "BY16_5000_0410"
        stats: what `pdal info` read from the COPC file, see `get_pdal_stats()`
        settings: what every Item of the run shares
        asset_checksum: multihash of the COPC file, if it is already known. Defaults to None = compute it.

    Returns:
        the STAC Item
    """
    checksum = fs.multihash(asset_path) if asset_checksum is None else asset_checksum

    item = STACItem(tile_name, settings.current_datetime)
    asset = create_asset(asset_path, ContentType.COPC.value, checksum, settings.current_datetime, roles=["data"])
    if stats.classification_counts:  # `classification:classes` needs at least one class
        item.update_properties(
            {
                "classification:classes": get_classification_classes(
                    stats.classification_counts, get_class_names(settings.domain)
                )
            }
        )
        item.add_extension(StacExtensions.classification.value)
    item.add_asset("data", asset)
    software: STACProcessingSoftwarePdal = {
        "pdal": settings.pdal_version,
        "geoprocessor-pointcloud": version("geoprocessor-pointcloud"),
        "linz/geoprocessor": get_commit_url(),
    }
    item.update_processing(create_processing(software, settings.current_datetime))
    item.update_properties({"pc:count": stats.count, "pc:type": "lidar", "pc:schemas": stats.schema})
    if stats.density is not None:
        item.update_properties({"pc:density": round(stats.density, 2)})
    if stats.statistics:
        item.update_properties({"pc:statistics": stats.statistics})
    item.add_extension(StacExtensions.pointcloud.value)
    item.update_datetime(settings.start_datetime, settings.end_datetime)
    item.update_spatial(stats.geometry_wgs84, stats.bbox_wgs84)
    item.add_collection(settings.collection_id)

    get_log().info("Point cloud Item created", path=asset_path)
    return item
