import json
import os
from typing import Any

from geoprocessor_common.datetimes import format_rfc_3339_datetime_string, parse_rfc_3339_datetime
from geoprocessor_common.files.files_helper import ContentType
from geoprocessor_common.files.fs import NoSuchFileError, exists, read, write
from geoprocessor_stac.json_codec import dict_to_json_bytes
from geoprocessor_stac.link import Link, Relation
from geoprocessor_stac.provider import Provider
from geoprocessor_stac.util.STAC_VERSION import STAC_VERSION
from geoprocessor_stac.util.media_type import StacMediaType
from geoprocessor_stac.util.stac_extensions import StacExtensions
from linz_logger import get_log

COLLECTION_FILE_NAME = "collection.json"


class STACCollection:
    """A generic STAC Collection (https://github.com/radiantearth/stac-spec/blob/v1.0.0/collection-spec/collection-spec.md).

    Product packages (e.g. geoprocessor-pointcloud) add their own title, description and `linz:*` fields.
    """

    stac: dict[str, Any]
    published_location: str | None = None

    def __init__(self, id_: str, current_datetime: str) -> None:
        self.stac = {
            "type": "Collection",
            "stac_version": STAC_VERSION,
            "stac_extensions": [],
            "id": id_,
            "title": "",
            "description": "",
            "license": "CC-BY-4.0",
            "links": [Link(path=f"./{COLLECTION_FILE_NAME}", rel=Relation.SELF, media_type=StacMediaType.JSON).stac],
            "providers": [],
            "created": current_datetime,
            "updated": current_datetime,
        }

    @classmethod
    def from_file(cls, path: str) -> "STACCollection":
        """Load a published Collection, e.g. to re-supply it. It keeps its `id` and `created`.

        Args:
            path: path of the `collection.json` file (S3 or local)

        Returns:
            the Collection, which remembers the folder it was published in
        """
        collection = cls.__new__(cls)
        collection.stac = json.loads(read(path))
        collection.stac.setdefault("stac_extensions", [])
        collection.published_location = os.path.dirname(path)
        return collection

    def add_extension(self, extension: str) -> None:
        """Add a STAC extension schema URL, once."""
        if extension not in self.stac["stac_extensions"]:
            self.stac["stac_extensions"].append(extension)

    def add_providers(self, providers: list[Provider]) -> None:
        """Add Providers to the Collection, with their roles sorted alphabetically."""
        for provider in providers:
            provider["roles"] = sorted(provider["roles"])
            self.stac["providers"].append(provider)

    def add_item(self, item: dict[str, Any]) -> None:
        """Link an Item to the Collection, and grow the Collection extent to include it.

        The link has the Item's `file:checksum`, so the file extension is added.

        Args:
            item: the STAC Item content
        """
        item_self_link = next((link for link in item["links"] if link["rel"] == Relation.SELF), None)
        if not item_self_link:
            get_log().warn("skipping: Item has no self link", item=item.get("id"))
            return
        self.stac["links"].append(
            Link(
                path=item_self_link["href"],
                rel=Relation.ITEM,
                media_type=StacMediaType.GEOJSON,
                file_content=dict_to_json_bytes(item),
            ).stac
        )
        self.add_extension(StacExtensions.file.value)
        self.update_temporal_extent(item["properties"]["start_datetime"], item["properties"]["end_datetime"])
        self.update_spatial_extent(item["bbox"])

    def update_spatial_extent(self, item_bbox: list[float]) -> None:
        """Grow the spatial extent to include an Item bounding box.

        Args:
            item_bbox: the Item `bbox`, `[min_x, min_y, max_x, max_y]`
        """
        bbox = self.stac.get("extent", {}).get("spatial", {}).get("bbox")
        if not bbox:
            self.update_extent(bbox=item_bbox)
            return
        current = bbox[0]
        self.update_extent(
            bbox=[
                min(current[0], item_bbox[0]),
                min(current[1], item_bbox[1]),
                max(current[2], item_bbox[2]),
                max(current[3], item_bbox[3]),
            ]
        )

    def update_temporal_extent(self, item_start_datetime: str, item_end_datetime: str) -> None:
        """Grow the temporal extent to include an Item's dates.

        Args:
            item_start_datetime: the Item `start_datetime`
            item_end_datetime: the Item `end_datetime`
        """
        interval = self.stac.get("extent", {}).get("temporal", {}).get("interval")
        if not interval:
            self.update_extent(interval=[item_start_datetime, item_end_datetime])
            return
        start = min(parse_rfc_3339_datetime(interval[0][0]), parse_rfc_3339_datetime(item_start_datetime))
        end = max(parse_rfc_3339_datetime(interval[0][1]), parse_rfc_3339_datetime(item_end_datetime))
        self.update_extent(interval=[format_rfc_3339_datetime_string(start), format_rfc_3339_datetime_string(end)])

    def update_extent(self, bbox: list[float] | None = None, interval: list[str] | None = None) -> None:
        """Set the spatial and/or temporal extent."""
        if "extent" not in self.stac:
            self.reset_extent()
        if bbox:
            self.stac["extent"]["spatial"]["bbox"] = [bbox]
        if interval:
            self.stac["extent"]["temporal"]["interval"] = [interval]

    def reset_extent(self) -> None:
        """Empty the extent, so it can be worked out again from the Items."""
        self.stac["extent"] = {"spatial": {"bbox": None}, "temporal": {"interval": None}}

    def reset_items(self) -> None:
        """Remove every Item link."""
        self.stac["links"] = [link for link in self.stac["links"] if link["rel"] != Relation.ITEM]

    def get_items_stac(self) -> list[dict[str, Any]]:
        """Read the Items a published Collection links to.

        Raises:
            NoSuchFileError: if a linked Item file is missing

        Returns:
            the Items' content, or an empty list if the Collection is not published
        """
        if not self.published_location:
            get_log().info("Collection is not published: no STAC Item to load.")
            return []
        items_stac = []
        for link in self.stac["links"]:
            if link["rel"] != Relation.ITEM:
                continue
            item_path = os.path.join(self.published_location, os.path.basename(link["href"]))
            if not exists(item_path):
                get_log().error(f"STAC Item not found: {item_path}")
                raise NoSuchFileError(item_path)
            items_stac.append(json.loads(read(item_path)))
        return items_stac

    def write_to(self, destination: str) -> None:
        """Write the Collection as JSON to `destination`."""
        write(destination, dict_to_json_bytes(self.stac), content_type=ContentType.JSON.value)
