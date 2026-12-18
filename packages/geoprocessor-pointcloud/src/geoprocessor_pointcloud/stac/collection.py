from collections import Counter
from typing import Any, NotRequired

from geoprocessor_pointcloud.stac.classification import get_classification_classes
from geoprocessor_stac.base_collection import CollectionDict, STACCollection


class PointCloudCollectionDict(CollectionDict):
    """A point cloud Collection: the shared Collection fields, with the `summaries` of its Items."""

    summaries: NotRequired[dict[str, Any]]


class PointCloudCollection(STACCollection):
    """The STAC Collection of a point cloud dataset."""

    stac: PointCloudCollectionDict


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
