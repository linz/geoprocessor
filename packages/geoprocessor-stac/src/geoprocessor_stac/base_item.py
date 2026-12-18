import os
from collections.abc import Mapping
from typing import Any, NotRequired, TypedDict

from geoprocessor_common.geometry import BoundingBox, GeojsonPolygon
from geoprocessor_stac.asset import AssetDict
from geoprocessor_stac.link import Link, LinkDict, Relation
from geoprocessor_stac.util.STAC_VERSION import STAC_VERSION
from geoprocessor_stac.util.media_type import StacMediaType
from geoprocessor_stac.util.stac_extensions import StacExtensions


def get_commit_url() -> str:
    """The `linz/geoprocessor` commit that produced the metadata, from the `GIT_HASH` environment variable.

    Returns:
        the GitHub URL of the commit, or "GIT_HASH not specified"
    """
    if (geoprocessor_hash := os.environ.get("GIT_HASH")) is not None:
        return f"https://github.com/linz/geoprocessor/commit/{geoprocessor_hash}"
    return "GIT_HASH not specified"


STACProcessingSoftwareGdal = TypedDict(
    "STACProcessingSoftwareGdal", {"gdal": str, "geoprocessor-raster": str, "linz/geoprocessor": str}
)
"""STAC Processing extension LINZ specific fields for a raster asset produced by GDAL"""

STACProcessingSoftwarePdal = TypedDict(
    "STACProcessingSoftwarePdal", {"pdal": str, "geoprocessor-pointcloud": str, "linz/geoprocessor": str}
)
"""STAC Processing extension LINZ specific fields for a point cloud asset produced by PDAL"""

type STACProcessingSoftware = STACProcessingSoftwareGdal | STACProcessingSoftwarePdal
"""An Item names the one software that produced its asset, so these are alternatives rather than
optional fields: a raster Item carries `gdal` and a point cloud Item carries `pdal`, never both
and never neither.
"""

STACProcessing = TypedDict(
    "STACProcessing",
    {
        "processing:datetime": str,
        "processing:software": STACProcessingSoftware,
        "processing:version": str,
    },
)
"""Some of the STAC processing extension fields are not declared in this TypedDict 
(https://github.com/stac-extensions/processing?tab=readme-ov-file#fields)
"""


def create_processing(software: STACProcessingSoftware, current_datetime: str) -> STACProcessing:
    """Build the STAC processing extension fields (https://github.com/stac-extensions/processing).

    Args:
        software: the software that produced the asset, the geoprocessor package that ran it, and the
            `linz/geoprocessor` commit (see `get_commit_url()`), e.g.
            `{"pdal": "pdal 2.10.2", "geoprocessor-pointcloud": "1.1.0", "linz/geoprocessor": "https://..."}`
        current_datetime: when the processing happened

    Returns:
        the `processing:*` properties
    """
    return {
        "processing:datetime": current_datetime,
        "processing:software": software,
        "processing:version": os.environ.get("GIT_VERSION", "GIT_VERSION not specified"),
    }


def create_asset(
    path: str, media_type: str, checksum: str, current_datetime: str, roles: list[str] | None = None
) -> AssetDict:
    """Build a STAC Asset that sits next to its Item, with its `file:checksum`.

    Args:
        path: path of the asset file; only its file name is kept, as a relative `href`
        media_type: media type of the asset, e.g. "application/vnd.laszip+copc"
        checksum: multihash of the asset
        current_datetime: the asset `created` and `updated` date
        roles: the asset roles, e.g. `["data"]`. Defaults to no roles.

    Returns:
        the STAC Asset

    Example:
        >>> create_asset("s3://bucket/a.copc.laz", "application/vnd.laszip+copc", "1220ab", "2026-12-09T00:00:00Z")["href"]
        './a.copc.laz'
    """
    asset: AssetDict = {"href": f"./{os.path.basename(path)}", "type": media_type}
    if roles:
        asset["roles"] = roles
    asset["file:checksum"] = checksum
    asset["created"] = current_datetime
    asset["updated"] = current_datetime
    return asset


class ItemDict(TypedDict):
    """A STAC Item (https://github.com/radiantearth/stac-spec/blob/v1.0.0/item-spec/item-spec.md).

    `properties` stays an open `dict`: each product and STAC extension adds its own fields to it,
    e.g. `processing:*` (see `STACProcessing`) or `pc:*` for a point cloud.
    """

    type: str
    stac_version: str
    id: str
    links: list[LinkDict]
    assets: dict[str, AssetDict]
    stac_extensions: list[str]
    properties: dict[str, Any]
    geometry: NotRequired[GeojsonPolygon]
    bbox: NotRequired[BoundingBox]
    collection: NotRequired[str]


class STACItem:
    """A generic STAC Item (https://github.com/radiantearth/stac-spec/blob/v1.0.0/item-spec/item-spec.md).

    Product packages (e.g. geoprocessor-pointcloud) add their own assets, properties and extensions.
    """

    stac: ItemDict

    def __init__(self, id_: str, current_datetime: str) -> None:
        self.stac = {
            "type": "Feature",
            "stac_version": STAC_VERSION,
            "id": id_,
            "links": [Link(path=f"./{id_}.json", rel=Relation.SELF, media_type=StacMediaType.GEOJSON).stac],
            "assets": {},
            "stac_extensions": [],
            "properties": {"created": current_datetime, "updated": current_datetime},
        }

    def add_extension(self, extension: str) -> None:
        """Add a STAC extension schema URL, once."""
        if extension not in self.stac["stac_extensions"]:
            self.stac["stac_extensions"].append(extension)

    def add_asset(self, key: str, asset: AssetDict) -> None:
        """Add an asset, and the file extension if it has a `file:*` field."""
        self.stac["assets"][key] = asset
        if any(field.startswith("file:") for field in asset):
            self.add_extension(StacExtensions.file.value)

    def update_properties(self, properties: Mapping[str, Any]) -> None:
        """Add or replace Item properties."""
        self.stac["properties"].update(properties)

    def update_processing(self, processing: STACProcessing) -> None:
        """Set the processing extension fields, see `create_processing()`."""
        self.update_properties(processing)
        self.add_extension(StacExtensions.processing.value)

    def update_datetime(self, start_datetime: str, end_datetime: str) -> None:
        """Set the `start_datetime` and `end_datetime`, with `datetime` set to null as STAC requires.

        Args:
            start_datetime: start of the capture, e.g. "2024-01-01T00:00:00Z"
            end_datetime: end of the capture
        """
        self.update_properties({"start_datetime": start_datetime, "end_datetime": end_datetime, "datetime": None})

    def update_spatial(self, geometry: GeojsonPolygon, bbox: BoundingBox) -> None:
        """Set the Item `geometry` and `bbox` (in WGS84)."""
        self.stac["geometry"] = geometry
        self.stac["bbox"] = bbox

    def add_collection(self, collection_id: str) -> None:
        """Link the Item to its Collection (`./collection.json`) as `collection` and `parent`."""
        self.stac["collection"] = collection_id
        self.add_link(Link(path="./collection.json", rel=Relation.COLLECTION, media_type=StacMediaType.JSON))
        self.add_link(Link(path="./collection.json", rel=Relation.PARENT, media_type=StacMediaType.JSON))

    def add_link(self, link: Link) -> None:
        """Add a link. An Item has only one `self`, `collection` and `parent` link, so those replace the old one."""
        links = self.stac.setdefault("links", [])
        if link.stac["rel"] in [Relation.SELF, Relation.COLLECTION, Relation.PARENT]:
            links[:] = [existing for existing in links if existing["rel"] != link.stac["rel"]]
        links.append(link.stac)
