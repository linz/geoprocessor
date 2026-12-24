import json
from dataclasses import dataclass, field
from typing import Any, NotRequired, TypedDict

from geoprocessor_common.geometry import BoundingBox, GeojsonPolygon
from geoprocessor_pdal.pdal_commands import get_pdal_command, run_pdal


class SchemaDimension(TypedDict):
    """A point dimension as `pdal info --schema` reports it, e.g. `{"name": "X", "size": 8, "type": "floating"}`."""

    name: str
    size: int
    type: str


class DimensionStatistics(TypedDict):
    """The statistics of one point dimension, as the point cloud extension `pc:statistics` lists them."""

    name: str
    position: int
    average: float
    count: int
    maximum: float
    minimum: float
    stddev: NotRequired[float]
    variance: NotRequired[float]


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
    statistics: list[DimensionStatistics] = field(default_factory=list)
    """minimum, maximum, average... of each point dimension"""

    @property
    def density(self) -> float | None:
        """Number of points per square unit of the file's CRS (e.g. per m² in NZTM2000), over the 2D bounds.

        The bounds include any empty parts of the tile (e.g. sea), so this is the lowest the density can be.

        Returns:
            the density, or None if the bounds have no area (e.g. a single point)
        """
        min_x, min_y, max_x, max_y = self.bbox
        area = (max_x - min_x) * (max_y - min_y)
        if area <= 0:
            return None
        return self.count / area


# `--stats` reads every point. `filters.stats.count` adds the number of points for each Classification value (`bins`).
pdal_stats_command = get_pdal_command(
    "info", ["--stats", "--schema", "--filters.stats.count=Classification", "--readers.copc.threads=1"]
)


WGS84_DECIMAL_PLACES = 8
"""Same precision as the raster footprints (`COORDINATE_PRECISION=8`), about 1 mm"""


def _to_bbox(bounds: dict[str, float], decimal_places: int | None = None) -> BoundingBox:
    minx, miny, maxx, maxy = bounds["minx"], bounds["miny"], bounds["maxx"], bounds["maxy"]
    if decimal_places is None:
        return (minx, miny, maxx, maxy)
    return (
        round(minx, decimal_places),
        round(miny, decimal_places),
        round(maxx, decimal_places),
        round(maxy, decimal_places),
    )


def _to_2d_polygon(boundary: dict[str, Any]) -> GeojsonPolygon:
    """PDAL gives the boundary corners with heights (x, y, z); STAC geometry is 2D, rounded to `WGS84_DECIMAL_PLACES`.

    PDAL lists the corners clockwise, so they are reversed: GeoJSON exterior rings are counterclockwise
    (https://datatracker.ietf.org/doc/html/rfc7946#section-3.1.6), like the raster Items.
    """
    return {
        "type": "Polygon",
        "coordinates": [
            [[round(x, WGS84_DECIMAL_PLACES), round(y, WGS84_DECIMAL_PLACES)] for x, y, *_ in ring[::-1]]
            for ring in boundary["coordinates"]
        ],
    }


def _to_dimension_statistics(statistic: dict[str, Any], position: int) -> DimensionStatistics:
    """Keep the fields `pc:statistics` defines, e.g. drop the Classification `bins`.

    `position` is the index of the dimension in `pc:schemas`, as the point cloud extension defines it.
    PDAL's own `position` does not follow the schema order, e.g. `ScanAngleRank` is 9 but at index 13.
    """
    dimension_statistics: DimensionStatistics = {
        "name": statistic["name"],
        "position": position,
        "average": statistic["average"],
        "count": statistic["count"],
        "maximum": statistic["maximum"],
        "minimum": statistic["minimum"],
    }
    # PDAL leaves out `stddev` and `variance` when a file has only one point
    if "stddev" in statistic:
        dimension_statistics["stddev"] = statistic["stddev"]
    if "variance" in statistic:
        dimension_statistics["variance"] = statistic["variance"]
    return dimension_statistics


def parse_pdal_stats(pdal_info: dict[str, Any], path: str | None = None) -> PointCloudStats:
    """Read the stats from the JSON output of `pdal_stats_command`.

    Args:
        pdal_info: the parsed `pdal info` JSON
        path: the file PDAL read, for errors. Defaults to the `filename` PDAL reports, which is a local temporary copy
            when the file is on S3.

    Raises:
        ValueError: if the output has no WGS84 bounds, which happens when the file has no CRS

    Returns:
        the point cloud stats
    """
    stats = pdal_info["stats"]
    statistics = {statistic["name"]: statistic for statistic in stats["statistic"]}
    schema = pdal_info["schema"]["dimensions"]
    positions = {dimension["name"]: index for index, dimension in enumerate(schema)}
    if "EPSG:4326" not in stats["bbox"]:
        raise ValueError(f"PDAL reported no WGS84 bounds, the file may have no CRS: {path or pdal_info.get('filename')}")

    return PointCloudStats(
        count=statistics["X"]["count"],
        bbox=_to_bbox(stats["bbox"]["native"]["bbox"]),
        bbox_wgs84=_to_bbox(stats["bbox"]["EPSG:4326"]["bbox"], WGS84_DECIMAL_PLACES),
        geometry_wgs84=_to_2d_polygon(stats["bbox"]["EPSG:4326"]["boundary"]),
        schema=schema,
        # `bins` keys are the values as decimals, e.g. {"2.000000": 263}
        classification_counts={
            int(float(value)): count for value, count in statistics.get("Classification", {}).get("bins", {}).items()
        },
        statistics=[_to_dimension_statistics(statistic, positions[statistic["name"]]) for statistic in stats["statistic"]],
    )


def get_pdal_stats(path: str) -> PointCloudStats:
    """Run `pdal info` on a point cloud file (S3 or local) to read its point count, bounds, schema,
    classification counts and dimension statistics.

    Args:
        path: path of the point cloud file

    Returns:
        the point cloud stats
    """
    proc = run_pdal(pdal_stats_command, input_file=path)
    return parse_pdal_stats(json.loads(proc.stdout), path)
