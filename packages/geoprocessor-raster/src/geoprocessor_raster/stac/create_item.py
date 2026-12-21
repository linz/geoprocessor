import json
import os

from geoprocessor_common.files import fs
from geoprocessor_common.files.files_helper import get_file_name_from_path
from geoprocessor_common.files.fs import NoSuchFileError, read
from geoprocessor_common.geometry import BoundingBox, GeojsonPolygon
from geoprocessor_raster.stac.item import ImageryItem, STACAsset, STACProcessingPackage
from geoprocessor_stac.base_item import create_processing, get_commit_url
from geoprocessor_stac.link import Link, Relation
from geoprocessor_stac.util.media_type import StacMediaType
from linz_logger import get_log


def add_derived_from_links(
    item: ImageryItem, derived_from: list[str], start_datetime: str, end_datetime: str
) -> tuple[str, str]:
    """Link the Items this Item is derived from, and widen its dates to cover theirs.

    Returns:
        the start and end datetime, widened to include the derived Items' dates
    """
    for derived in derived_from:
        derived_item_content = read(derived)
        derived_stac = json.loads(derived_item_content.decode("UTF-8"))
        if not start_datetime or derived_stac["properties"]["start_datetime"] < start_datetime:
            start_datetime = derived_stac["properties"]["start_datetime"]
        if not end_datetime or derived_stac["properties"]["end_datetime"] > end_datetime:
            end_datetime = derived_stac["properties"]["end_datetime"]
        item.add_link(
            Link(path=derived, rel=Relation.DERIVED_FROM, media_type=StacMediaType.GEOJSON, file_content=derived_item_content)
        )
    return start_datetime, end_datetime


# pylint: disable=too-many-arguments
# pylint: disable=too-many-positional-arguments
def create_item(
    asset_path: str,
    start_datetime: str,
    end_datetime: str,
    collection_id: str,
    processing_package: STACProcessingPackage,
    current_datetime: str,
    geometry: GeojsonPolygon,
    bbox: BoundingBox,
    *,
    derived_from: list[str] | None = None,
    odr_url: str | None = None,
    asset_checksum: str | None = None,
) -> ImageryItem:
    """Create an ImageryItem (STAC) to be linked to a Collection.

    Args:
        asset_path: path of the visual asset (TIFF)
        start_datetime: start date of the survey
        end_datetime: end date of the survey
        collection_id: collection id to link to the Item
        processing_package: the software used to produce the asset, and the package that ran it
        current_datetime: date and time for setting consistent update and/or creation timestamp
        geometry: geometry of the asset
        bbox: bounding box of the asset
        derived_from: list of STAC Items from where this Item is derived. Defaults to None.
        odr_url: S3 URL of the already published files in ODR (if this is a resupply). Defaults to None.
        asset_checksum: multihash of the asset, if it has already been computed. Defaults to None = compute it.

    Returns:
        a STAC Item wrapped in ImageryItem
    """
    item = create_or_load_base_item(asset_path, processing_package, current_datetime, odr_url, asset_checksum)
    base_stac = item.stac.copy()

    if item.stac.get("links") is not None:
        # Remove existing derived_from links in case of resupply
        item.stac["links"] = [link for link in item.stac["links"] if link["rel"] != "derived_from"]

    if derived_from is not None:
        start_datetime, end_datetime = add_derived_from_links(item, derived_from, start_datetime, end_datetime)

    item.update_datetime(start_datetime, end_datetime)
    item.update_spatial(geometry, bbox)
    item.add_collection(collection_id)

    if item.stac != base_stac and item.stac["properties"]["updated"] != current_datetime:
        item.stac["properties"][
            "updated"
        ] = current_datetime  # some of the metadata has changed, so we need to make sure the `updated` time is set correctly

    get_log().info("ImageryItem created", path=asset_path)
    return item


def create_or_load_base_item(
    asset_path: str,
    processing_package: STACProcessingPackage,
    current_datetime: str,
    odr_url: str | None = None,
    asset_checksum: str | None = None,
) -> ImageryItem:
    """
    Args:
        asset_path: path with filename of the visual asset (TIFF)
        processing_package: the software used to produce the asset, and the package that ran it
        current_datetime: date and time used for setting consistent update and/or creation timestamp
        odr_url: S3 URL of the already published files in ODR (if this is a resupply). Defaults to None.
        asset_checksum: multihash of the asset, if it has already been computed. Defaults to None = compute it.

    Returns:
        An ImageryItem with basic information.
    """
    id_ = get_file_name_from_path(asset_path)
    file_content_checksum = asset_checksum
    if file_content_checksum is None:
        get_log().debug("checksum_not_supplied", path=asset_path)
        file_content_checksum = fs.multihash(asset_path)

    stac_processing = create_processing(processing_package.to_stac_software(get_commit_url()), current_datetime)

    if odr_url:
        try:
            imagery_item = ImageryItem.from_file(os.path.join(odr_url, f"{id_}.json"))
            imagery_item.update_checksum_related_metadata(file_content_checksum, stac_processing_data=stac_processing)
            return imagery_item

        except NoSuchFileError:
            get_log().info(f"No Item is published for ID: {id_}")

    stac_asset = STACAsset(
        **{
            "href": os.path.join(".", os.path.basename(asset_path)),
            "file:checksum": file_content_checksum,
            "created": current_datetime,
            "updated": current_datetime,
        }
    )

    return ImageryItem(id_, stac_asset, stac_processing)
