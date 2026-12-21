import json
import os
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any, NotRequired, Self, TypeVar, TypedDict

from geoprocessor_common.datetimes import format_rfc_3339_datetime_string, parse_rfc_3339_datetime
from geoprocessor_common.files.files_helper import ContentType
from geoprocessor_common.files.fs import NoSuchFileError, exists, list_file_names, read, s3_client_for, write
from geoprocessor_stac.asset import AssetDict
from geoprocessor_stac.json_codec import dict_to_json_bytes
from geoprocessor_stac.link import Link, LinkDict, Relation
from geoprocessor_stac.provider import Provider
from geoprocessor_stac.util.STAC_VERSION import STAC_VERSION
from geoprocessor_stac.util.media_type import StacMediaType
from geoprocessor_stac.util.stac_extensions import StacExtensions
from linz_logger import get_log

COLLECTION_FILE_NAME = "collection.json"


class SpatialExtentDict(TypedDict):
    bbox: list[Sequence[float]] | None


class TemporalExtentDict(TypedDict):
    interval: list[list[str]] | None


class ExtentDict(TypedDict):
    """The Collection extent. Empty (`None`) until the Items set it, see `STACCollection.reset_extent()`."""

    spatial: SpatialExtentDict
    temporal: TemporalExtentDict


LinzCollectionFields = TypedDict(
    "LinzCollectionFields",
    {
        "linz:lifecycle": str,
        "linz:geospatial_category": str,
        "linz:region": str,
        "linz:security_classification": str,
        "linz:slug": str,
        "linz:geographic_description": str,
    },
    total=False,
)
"""The `linz:*` fields the Collections of every product (raster and point cloud) have
(https://github.com/stac-extensions/linz)."""


class _CollectionHeadDict(TypedDict):
    """The Collection fields that come before the `linz:*` ones. `extent` and `assets` are added later, at the end."""

    type: str
    stac_version: str
    stac_extensions: list[str]
    id: str
    title: str
    description: str
    license: str
    links: list[LinkDict]
    providers: list[Provider]
    extent: NotRequired[ExtentDict]
    assets: NotRequired[dict[str, AssetDict]]


class CollectionDict(
    _CollectionHeadDict, LinzCollectionFields
):  # pylint: disable=inherit-non-class  # pylint does not see a TypedDict(...) call as a class
    """A STAC Collection (https://github.com/radiantearth/stac-spec/blob/v1.0.0/collection-spec/collection-spec.md),
    with the `linz:*` fields. A product adds its own fields, e.g. `gsd` for raster or `summaries` for point cloud.
    """

    created: str
    updated: str


class STACCollection:
    """A generic STAC Collection (https://github.com/radiantearth/stac-spec/blob/v1.0.0/collection-spec/collection-spec.md).

    Product packages (e.g. geoprocessor-pointcloud) add their own title, description and `linz:*` fields.
    """

    stac: CollectionDict
    published_location: str | None = None

    def __init__(
        self,
        id_: str,
        created_datetime: str,
        updated_datetime: str | None = None,
        fields: LinzCollectionFields | None = None,
    ) -> None:
        """`fields` (`linz:*`, and a product's own, e.g. `gsd`) go before `created` and `updated`,
        to keep a stable key order."""
        head: _CollectionHeadDict = {
            "type": "Collection",
            "stac_version": STAC_VERSION,
            "stac_extensions": [],
            "id": id_,
            "title": "",
            "description": "",
            "license": "CC-BY-4.0",
            "links": [Link(path=f"./{COLLECTION_FILE_NAME}", rel=Relation.SELF, media_type=StacMediaType.JSON).stac],
            "providers": [],
        }
        self.stac = {
            **head,
            **(fields or {}),
            "created": created_datetime,
            "updated": updated_datetime or created_datetime,
        }

    @classmethod
    def from_file(cls, path: str) -> Self:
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

    def add_item(self, item: Mapping[str, Any]) -> None:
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

    def update_spatial_extent(self, item_bbox: Sequence[float]) -> None:
        """Grow the spatial extent to include an Item bounding box. Copes with corners given in either order."""
        bbox = extent["spatial"]["bbox"] if (extent := self.stac.get("extent")) else None
        if not bbox:
            self.update_extent(bbox=item_bbox)
            return
        current = bbox[0]
        self.update_extent(
            bbox=[
                min(current[0], current[2], item_bbox[0], item_bbox[2]),
                min(current[1], current[3], item_bbox[1], item_bbox[3]),
                max(current[0], current[2], item_bbox[0], item_bbox[2]),
                max(current[1], current[3], item_bbox[1], item_bbox[3]),
            ]
        )

    def update_temporal_extent(self, item_start_datetime: str, item_end_datetime: str) -> None:
        """Grow the temporal extent to include an Item's dates.

        Args:
            item_start_datetime: the Item `start_datetime`
            item_end_datetime: the Item `end_datetime`
        """
        interval = extent["temporal"]["interval"] if (extent := self.stac.get("extent")) else None
        if not interval:
            self.update_extent(interval=[item_start_datetime, item_end_datetime])
            return
        start = min(parse_rfc_3339_datetime(interval[0][0]), parse_rfc_3339_datetime(item_start_datetime))
        end = max(parse_rfc_3339_datetime(interval[0][1]), parse_rfc_3339_datetime(item_end_datetime))
        self.update_extent(interval=[format_rfc_3339_datetime_string(start), format_rfc_3339_datetime_string(end)])

    def update_extent(self, bbox: Sequence[float] | None = None, interval: list[str] | None = None) -> None:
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


C = TypeVar("C", bound="STACCollection")
"""A STACCollection or a subclass of it, e.g. ImageryCollection"""


def load_collection_for_resupply(
    odr_url: str,
    collection_id: str,
    current_datetime: str,
    from_file: Callable[[str], C],
    linz_slug: str | None = None,
) -> C:
    """Load a published Collection to re-supply it: it keeps its `id`, `created` and `linz:slug`, and gets a new `updated`.

    Args:
        odr_url: the folder of the published dataset, which has its `collection.json`
        collection_id: the Collection ID given for the re-supply, which must be the published one
        current_datetime: the new `updated` date
        linz_slug: the slug given for the re-supply; a warning is logged if it differs from the published one
        from_file: how to load the Collection, e.g. `ImageryCollection.from_file` with its capture area

    Raises:
        ValueError: if `collection_id` is not the ID of the published Collection

    Returns:
        the published Collection, ready to have the Items added
    """
    path = os.path.join(odr_url, COLLECTION_FILE_NAME)
    get_log().info("Retrieving existing Collection", path=path)
    collection = from_file(path)
    if collection.stac["id"] != collection_id:
        raise ValueError(f"Collection ID mismatch: input={collection_id} != existing={collection.stac['id']}")
    if linz_slug and collection.stac.get("linz:slug") != linz_slug:
        get_log().warn(
            f"Collection LINZ slug mismatch: input={linz_slug} != existing={collection.stac.get('linz:slug')}. "
            "Keeping existing Collection linz_slug."
        )
    collection.stac["updated"] = current_datetime
    return collection


def warn_if_delete_existing_items_is_ignored(delete_existing_items: bool, odr_url: str | None) -> None:
    """Deleting the existing Items only applies to a re-supply, so warn when it is asked for without one."""
    if delete_existing_items and not odr_url:
        get_log().warn("--delete-all-existing-items is ignored: it needs --odr-url, the published dataset to re-create")


def merge_items_for_resupply(
    published_items: list[dict[str, Any]], supplied_items: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Merge the Items of a re-supply with the published ones: a supplied Item replaces the published Item with the
    same `id`, and the other published Items are kept.

    Args:
        published_items: the Items already published
        supplied_items: the Items of the re-supply

    Returns:
        every Item the re-supplied Collection has

    Example:
        >>> [item["id"] for item in merge_items_for_resupply([{"id": "a"}, {"id": "b"}], [{"id": "b"}, {"id": "c"}])]
        ['b', 'c', 'a']
    """
    supplied_ids = {item["id"] for item in supplied_items}
    return supplied_items + [item for item in published_items if item["id"] not in supplied_ids]


class NoItemsError(Exception):
    pass


def read_items(uri: str, collection_id: str, concurrency: int, recursive: bool = False) -> list[dict[str, Any]]:
    """Read the STAC Items of a Collection from a folder (S3 or local).

    Args:
        uri: the folder that has the Items
        collection_id: only Items of this Collection are read
        concurrency: number of files to read at the same time
        recursive: also read Items in subfolders of `uri`. Defaults to False.

    Raises:
        NoItemsError: if no Item in `uri` belongs to the Collection

    Returns:
        the Items, sorted by id so the Collection links are always in the same order
    """
    paths = [
        os.path.join(uri, name)
        for name in list_file_names(uri, suffix=".json", recursive=recursive)
        if os.path.basename(name) != COLLECTION_FILE_NAME
    ]
    s3_client = s3_client_for(uri)
    with ThreadPoolExecutor(max_workers=concurrency) as executor:
        contents = list(executor.map(lambda path: json.loads(read(path, s3_client=s3_client)), paths))

    items = []
    for path, content in zip(paths, contents):
        if not isinstance(content, dict) or content.get("type") != "Feature":
            get_log().warn("skipping: not a STAC Item", file=path)
        elif content.get("collection") != collection_id:
            get_log().warn(f"skipping: {content.get('collection')} and {collection_id} do not match", file=path)
        else:
            items.append(content)

    if not items:
        get_log().error(f"Collection {collection_id} has no items. Collection will not be created.")
        raise NoItemsError(f"Collection {collection_id} has no items")

    return sorted(items, key=lambda item: str(item["id"]))
