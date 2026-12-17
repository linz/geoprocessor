import json
import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from geoprocessor_common.files.fs import list_file_names, read
from geoprocessor_pointcloud.classification import get_classification_classes
from geoprocessor_stac.base_collection import (
    COLLECTION_FILE_NAME,
    STACCollection,
    load_collection_for_resupply,
    merge_items_for_resupply,
)
from geoprocessor_stac.linz_wording import (
    HUMAN_READABLE_REGIONS,
    LIFECYCLE_SUFFIXES,
    _capture_years,
    _combine_with_region,
)
from geoprocessor_stac.provider import Provider, ProviderRole, merge_provider_roles
from geoprocessor_stac.util.stac_extensions import StacExtensions
from linz_logger import get_log

POINT_CLOUD = "point-cloud"
"""`linz:geospatial_category` of point cloud datasets"""
LIFECYCLES = ["under development", "preview", "ongoing", "completed", "deprecated"]


class NoItemsError(Exception):
    pass


@dataclass(frozen=True)
class CollectionSettings:  # pylint: disable=too-many-instance-attributes
    """What the user tells us about a point cloud dataset, to describe it in its Collection."""

    collection_id: str
    region: str
    """`linz:region`, e.g. "wellington", see `HUMAN_READABLE_REGIONS`"""
    lifecycle: str
    linz_slug: str
    producers: list[str] = field(default_factory=list)
    licensors: list[str] = field(default_factory=list)
    geographic_description: str | None = None
    """e.g. "Hutt City", added to the title after the region"""
    add_title_suffix: bool = True
    """add the lifecycle to the title, e.g. "- Draft" for an ongoing dataset"""
    delete_existing_items: bool = False
    """on a re-supply, drop every published Item and keep only the supplied ones, e.g. to re-create a dataset"""

    @property
    def providers(self) -> list[Provider]:
        providers: list[Provider] = [
            {"name": "Toitū Te Whenua Land Information New Zealand", "roles": [ProviderRole.HOST, ProviderRole.PROCESSOR]}
        ]
        providers.extend({"name": name, "roles": [ProviderRole.PRODUCER]} for name in self.producers)
        providers.extend({"name": name, "roles": [ProviderRole.LICENSOR]} for name in self.licensors)
        return merge_provider_roles(providers)


def _format_capture_years(stac: dict[str, Any], used_for: str) -> str:
    """The capture years in New Zealand time, e.g. "2024" or "2023-2024"."""
    start_year, end_year = _capture_years(stac, used_for)
    return str(start_year) if start_year == end_year else f"{start_year}-{end_year}"


def make_title(stac: dict[str, Any], add_title_suffix: bool = True) -> str:
    """Make the title of a point cloud Collection, after the elevation naming
    (https://github.com/linz/elevation/blob/master/docs/naming.md):
    `[Region][ - Geographic Description] LiDAR Point Cloud ([year(s)])[ - lifecycle]`.

    Args:
        stac: the Collection, with its temporal extent already set
        add_title_suffix: add the lifecycle suffix, e.g. "- Draft". Defaults to True.

    Returns:
        the title

    Example:
        >>> stac = {"linz:region": "wellington", "linz:lifecycle": "ongoing",
        ...         "extent": {"temporal": {"interval": [["2023-12-31T11:00:00Z", "2024-02-01T11:00:00Z"]]}}}
        >>> make_title(stac)
        'Wellington LiDAR Point Cloud (2024) - Draft'
    """
    region = _combine_with_region(HUMAN_READABLE_REGIONS[stac["linz:region"]], stac.get("linz:geographic_description"))
    suffix = LIFECYCLE_SUFFIXES.get(stac["linz:lifecycle"]) if add_title_suffix else None
    return " ".join(filter(None, [region, "LiDAR Point Cloud", f"({_format_capture_years(stac, 'title')})", suffix]))


def make_description(stac: dict[str, Any]) -> str:
    """Make the description of a point cloud Collection.

    Args:
        stac: the Collection, with its temporal extent already set

    Returns:
        the description

    Example:
        >>> stac = {"linz:region": "hawkes-bay",
        ...         "extent": {"temporal": {"interval": [["2022-12-31T11:00:00Z", "2024-02-01T11:00:00Z"]]}}}
        >>> make_description(stac)
        "LiDAR point cloud within the Hawke's Bay region captured in 2023-2024."
    """
    region = HUMAN_READABLE_REGIONS[stac["linz:region"]]
    return f"LiDAR point cloud within the {region} region captured in {_format_capture_years(stac, 'description')}."


def make_summaries(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarise the point cloud fields of the Items, as the point cloud extension requires on a Collection.

    Args:
        items: the STAC Items of the Collection

    Returns:
        `pc:type` (the values found), `pc:count` (the smallest and largest Item) and, if the Items have classes,
        `classification:classes` (each class found, with its points counted over every Item)
    """
    counts = [item["properties"]["pc:count"] for item in items]
    summaries: dict[str, Any] = {
        "pc:type": sorted({item["properties"]["pc:type"] for item in items}),
        "pc:count": {"minimum": min(counts), "maximum": max(counts)},
    }
    class_counts: Counter[int] = Counter()
    for item in items:
        for asset in item["assets"].values():
            for class_ in asset.get("classification:classes", []):
                class_counts[class_["value"]] += class_["count"]
    if class_counts:
        summaries["classification:classes"] = get_classification_classes(dict(class_counts))
    return summaries


def create_pointcloud_collection(
    items: list[dict[str, Any]], settings: CollectionSettings, current_datetime: str, odr_url: str | None = None
) -> STACCollection:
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
        collection = load_collection_for_resupply(odr_url, settings.collection_id, current_datetime)
        if not settings.delete_existing_items:
            items = merge_items_for_resupply(collection.get_items_stac(), items)
        collection.reset_items()
        collection.reset_extent()
        collection.stac["providers"] = []
        if collection.stac.get("linz:slug") != settings.linz_slug:
            get_log().warn(
                f"Collection LINZ slug mismatch: input={settings.linz_slug} != existing={collection.stac.get('linz:slug')}. "
                "Keeping existing Collection linz_slug."
            )
    else:
        if settings.delete_existing_items:
            get_log().warn("--delete-all-existing-items is ignored: it needs --odr-url, the published dataset to re-create")
        collection = STACCollection(settings.collection_id, current_datetime)
        collection.stac["linz:slug"] = settings.linz_slug

        collection = STACCollection(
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
    collection.stac.update(
        {
            "linz:lifecycle": settings.lifecycle,
            "linz:geospatial_category": POINT_CLOUD,
            "linz:region": settings.region,
            "linz:security_classification": "unclassified",
        }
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


def read_items(uri: str, collection_id: str, concurrency: int) -> list[dict[str, Any]]:
    """Read the STAC Items of a Collection from a folder (S3 or local).

    Args:
        uri: the folder that has the Items
        collection_id: only Items of this Collection are read
        concurrency: number of files to read at the same time

    Returns:
        the Items, sorted by id so the Collection links are always in the same order
    """
    paths = [os.path.join(uri, name) for name in list_file_names(uri, suffix=".json") if name != COLLECTION_FILE_NAME]
    with ThreadPoolExecutor(max_workers=concurrency) as executor:
        contents = list(executor.map(lambda path: json.loads(read(path)), paths))

    items = []
    for path, content in zip(paths, contents):
        if not isinstance(content, dict) or content.get("type") != "Feature":
            get_log().warn("skipping: not a STAC Item", file=path)
        elif content.get("collection") != collection_id:
            get_log().warn(f"skipping: {content.get('collection')} and {collection_id} do not match", file=path)
        else:
            items.append(content)
    return sorted(items, key=lambda item: str(item["id"]))


def create_collection_from_items(
    uri: str, settings: CollectionSettings, concurrency: int, current_datetime: str, odr_url: str | None = None
) -> STACCollection:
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
