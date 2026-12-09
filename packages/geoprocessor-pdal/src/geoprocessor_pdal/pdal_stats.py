import json
from dataclasses import dataclass
from typing import Any, TypedDict

from geoprocessor_common.geometry import BoundingBox, GeojsonPolygon
from geoprocessor_pdal.pdal_commands import get_pdal_command, run_pdal


class SchemaDimension(TypedDict):
    """A point dimension as `pdal info --schema` reports it, e.g. `{"name": "X", "size": 8, "type": "floating"}`."""

    name: str
    size: int
    type: str


@dataclass(frozen=True)
class PointCloudStats:
    """What `pdal info` reads from a point cloud file, for its STAC metadata."""

    count: int
    """number of points"""
    bbox: BoundingBox
    """2D bounds in the file's own CRS, e.g. NZTM2000 metres"""
    bbox_wgs84: BoundingBox
    """2D bounds in WGS84 (EPSG:4326) longitude and latitude"""
    geometry_wgs84: GeojsonPolygon
    """footprint of the bounds in WGS84, without heights"""
    schema: list[SchemaDimension]
    """the point dimensions (X, Y, Z, Intensity, Classification, ...)"""
    classification_counts: dict[int, int]
    """number of points for each classification code, e.g. `{2: 263, 6: 237}` for ground and building"""


# `--stats` reads every point. `filters.stats.count` adds the number of points for each Classification value (`bins`).
pdal_stats_command = get_pdal_command("info", ["--stats", "--schema", "--filters.stats.count=Classification"])


def _to_bbox(bounds: dict[str, float]) -> BoundingBox:
    return (bounds["minx"], bounds["miny"], bounds["maxx"], bounds["maxy"])


def _to_2d_polygon(boundary: dict[str, Any]) -> GeojsonPolygon:
    """PDAL gives the boundary corners with heights (x, y, z); STAC geometry is 2D."""
    return {"type": "Polygon", "coordinates": [[[x, y] for x, y, *_ in ring] for ring in boundary["coordinates"]]}


def parse_pdal_stats(pdal_info: dict[str, Any]) -> PointCloudStats:
    """Read the stats from the JSON output of `pdal_stats_command`.

    Args:
        pdal_info: the parsed `pdal info` JSON

    Raises:
        ValueError: if the output has no WGS84 bounds, which happens when the file has no CRS

    Returns:
        the point cloud stats
    """
    stats = pdal_info["stats"]
    statistics = {statistic["name"]: statistic for statistic in stats["statistic"]}
    if "EPSG:4326" not in stats["bbox"]:
        raise ValueError(f"PDAL reported no WGS84 bounds, the file may have no CRS: {pdal_info.get('filename')}")

    return PointCloudStats(
        count=statistics["X"]["count"],
        bbox=_to_bbox(stats["bbox"]["native"]["bbox"]),
        bbox_wgs84=_to_bbox(stats["bbox"]["EPSG:4326"]["bbox"]),
        geometry_wgs84=_to_2d_polygon(stats["bbox"]["EPSG:4326"]["boundary"]),
        schema=pdal_info["schema"]["dimensions"],
        # `bins` keys are the values as decimals, e.g. {"2.000000": 263}
        classification_counts={
            int(float(value)): count for value, count in statistics.get("Classification", {}).get("bins", {}).items()
        },
    )


def get_pdal_stats(path: str) -> PointCloudStats:
    """Run `pdal info` on a point cloud file (S3 or local) to read its point count, bounds, schema and
    classification counts.

    Args:
        path: path of the point cloud file

    Returns:
        the point cloud stats
    """
    proc = run_pdal(pdal_stats_command, input_file=path)
    return parse_pdal_stats(json.loads(proc.stdout))
