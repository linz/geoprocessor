import json
from dataclasses import replace
from pathlib import Path
from subprocess import CompletedProcess
from typing import Any
from unittest.mock import patch

import pytest
from geoprocessor_pdal.pdal_stats import get_pdal_stats, parse_pdal_stats, pdal_stats_command
from shapely.geometry import Polygon

# Real `pdal info` output (PDAL 2.10.2) for 500 made-up points: 263 ground (2) and 237 building (6), in NZTM2000.
PDAL_INFO_FILE = Path(__file__).parent / "data" / "pdal_info_stats.json"


@pytest.fixture(name="pdal_info")
def fixture_pdal_info() -> dict[str, Any]:
    result: dict[str, Any] = json.loads(PDAL_INFO_FILE.read_text(encoding="utf-8"))
    return result


def test_pdal_stats_command_counts_the_classifications() -> None:
    assert pdal_stats_command == [
        "info",
        "--stats",
        "--schema",
        "--filters.stats.count=Classification",
        "--readers.copc.threads=1",
    ]


def test_parse_pdal_stats_reads_the_point_count(pdal_info: dict[str, Any]) -> None:
    assert parse_pdal_stats(pdal_info).count == 500


def test_parse_pdal_stats_reads_the_classification_counts(pdal_info: dict[str, Any]) -> None:
    assert parse_pdal_stats(pdal_info).classification_counts == {2: 263, 6: 237}


def test_parse_pdal_stats_reads_the_bounds(pdal_info: dict[str, Any]) -> None:
    stats = parse_pdal_stats(pdal_info)

    assert stats.bbox == (1750000, 5900000.09, 1750099.63, 5900099.99)
    assert stats.bbox_wgs84 == (174.6865156, -37.03423362, 174.6876553, -37.03331755)


def test_parse_pdal_stats_drops_the_heights_from_the_geometry(pdal_info: dict[str, Any]) -> None:
    geometry = parse_pdal_stats(pdal_info).geometry_wgs84

    assert geometry["type"] == "Polygon"
    assert all(len(position) == 2 for position in geometry["coordinates"][0])
    assert geometry["coordinates"][0][0] == geometry["coordinates"][0][-1]


def test_parse_pdal_stats_lists_the_geometry_corners_counterclockwise(pdal_info: dict[str, Any]) -> None:
    geometry = parse_pdal_stats(pdal_info).geometry_wgs84

    assert Polygon(geometry["coordinates"][0]).exterior.is_ccw


def test_parse_pdal_stats_rounds_the_wgs84_geometry(pdal_info: dict[str, Any]) -> None:
    geometry = parse_pdal_stats(pdal_info).geometry_wgs84

    assert geometry["coordinates"][0][0] == [174.68653553, -37.03423362]


def test_parse_pdal_stats_reads_the_schema(pdal_info: dict[str, Any]) -> None:
    schema = parse_pdal_stats(pdal_info).schema

    assert schema[0] == {"name": "X", "size": 8, "type": "floating"}
    assert "Classification" in [dimension["name"] for dimension in schema]


def test_parse_pdal_stats_reads_the_statistics_of_each_dimension(pdal_info: dict[str, Any]) -> None:
    statistics = parse_pdal_stats(pdal_info).statistics

    assert len(statistics) == 18
    assert statistics[0] == {
        "name": "X",
        "position": 0,
        "average": 1750048.217,
        "count": 500,
        "maximum": 1750099.63,
        "minimum": 1750000,
        "stddev": 29.2312095,
        "variance": 854.463609,
    }


def test_parse_pdal_stats_statistics_positions_follow_the_schema(pdal_info: dict[str, Any]) -> None:
    stats = parse_pdal_stats(pdal_info)
    schema_names = [dimension["name"] for dimension in stats.schema]

    for statistic in stats.statistics:
        assert schema_names[statistic["position"]] == statistic["name"]


def test_parse_pdal_stats_statistics_drop_the_classification_bins(pdal_info: dict[str, Any]) -> None:
    classification = next(s for s in parse_pdal_stats(pdal_info).statistics if s["name"] == "Classification")

    assert "bins" not in classification
    assert "counts" not in classification


def test_density_is_the_points_per_square_unit_of_the_bounds(pdal_info: dict[str, Any]) -> None:
    density = parse_pdal_stats(pdal_info).density

    assert density == pytest.approx(500 / (99.63 * 99.9))


def test_density_is_none_without_an_area(pdal_info: dict[str, Any]) -> None:
    stats = replace(parse_pdal_stats(pdal_info), bbox=(1750000, 5900000, 1750000, 5900000))

    assert stats.density is None


def test_parse_pdal_stats_without_classification_counts(pdal_info: dict[str, Any]) -> None:
    for statistic in pdal_info["stats"]["statistic"]:
        statistic.pop("bins", None)

    assert not parse_pdal_stats(pdal_info).classification_counts


def test_parse_pdal_stats_rejects_a_file_without_crs(pdal_info: dict[str, Any]) -> None:
    del pdal_info["stats"]["bbox"]["EPSG:4326"]

    with pytest.raises(ValueError, match="no WGS84 bounds"):
        parse_pdal_stats(pdal_info)


def test_get_pdal_stats_runs_pdal_info_on_the_file(pdal_info: dict[str, Any]) -> None:
    output = CompletedProcess([], 0, json.dumps(pdal_info).encode(), b"")

    with patch("geoprocessor_pdal.pdal_stats.run_pdal", return_value=output) as run_pdal:
        stats = get_pdal_stats("s3://bucket/BY16_5000_0410.copc.laz")

    run_pdal.assert_called_once_with(pdal_stats_command, input_file="s3://bucket/BY16_5000_0410.copc.laz")
    assert stats.count == 500


def test_get_pdal_stats_names_the_original_file_in_errors(pdal_info: dict[str, Any]) -> None:
    """`run_pdal` downloads S3 files first, so the `filename` PDAL reports is a local temporary copy."""
    pdal_info["filename"] = "/tmp/tmpabc123/BY16_5000_0410.copc.laz"
    del pdal_info["stats"]["bbox"]["EPSG:4326"]
    output = CompletedProcess([], 0, json.dumps(pdal_info).encode(), b"")

    with patch("geoprocessor_pdal.pdal_stats.run_pdal", return_value=output):
        with pytest.raises(ValueError, match="no CRS: s3://bucket/BY16_5000_0410.copc.laz$"):
            get_pdal_stats("s3://bucket/BY16_5000_0410.copc.laz")
