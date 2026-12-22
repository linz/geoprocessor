import json
import re
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from boto3 import client
from geoprocessor_common.cli.cli_helper import TileFiles
from geoprocessor_common.files.checksum import multihash_as_hex
from geoprocessor_common.files.fs import copy
from geoprocessor_pdal.pdal_commands import PDALExecutionException
from geoprocessor_pdal.pdal_stats import PointCloudStats
from geoprocessor_pointcloud.stac.create_item import ItemSettings
from geoprocessor_pointcloud.standardise_copc import get_args_parser, pdal_standardise_copc
from moto import mock_aws
from moto.s3.responses import DEFAULT_REGION_NAME
from mypy_boto3_s3 import S3Client

SETTINGS = ItemSettings(
    collection_id="01HQRJ",
    start_datetime="2023-12-31T11:00:00Z",
    end_datetime="2024-01-31T11:00:00Z",
    current_datetime="2026-12-09T00:00:00Z",
    pdal_version="pdal 2.10.2",
)

STATS = PointCloudStats(
    count=2,
    bbox=(1750000, 5900000, 1750001, 5900001),
    bbox_wgs84=(174.68, -37.03, 174.69, -37.02),
    geometry_wgs84={
        "type": "Polygon",
        "coordinates": [[[174.68, -37.03], [174.68, -37.02], [174.69, -37.02], [174.69, -37.03], [174.68, -37.03]]],
    },
    schema=[{"name": "X", "size": 8, "type": "floating"}],
    classification_counts={2: 2},
)

REQUIRED_ARGS = [
    "--from-file",
    "files.json",
    "--collection-id",
    "01HQRJ",
    "--start-datetime",
    "2024-01-01",
    "--end-datetime",
    "2024-02-01",
]


@pytest.fixture(name="get_pdal_stats", autouse=True)
def fixture_get_pdal_stats() -> Iterator[MagicMock]:
    """PDAL is not installed where the unit tests run."""
    with patch("geoprocessor_pointcloud.standardise_copc.get_pdal_stats", return_value=STATS) as get_pdal_stats:
        yield get_pdal_stats


def test_get_args_parser_defaults_the_domain_to_land() -> None:
    assert get_args_parser().parse_args(REQUIRED_ARGS).domain == "land"


def test_get_args_parser_reads_a_coastal_domain() -> None:
    assert get_args_parser().parse_args([*REQUIRED_ARGS, "--domain", "coastal"]).domain == "coastal"


def test_get_args_parser_rejects_an_unknown_domain() -> None:
    with pytest.raises(SystemExit):
        get_args_parser().parse_args([*REQUIRED_ARGS, "--domain", "rivers"])


def test_get_args_parser_reads_the_concurrency() -> None:
    arguments = get_args_parser().parse_args([*REQUIRED_ARGS, "--concurrency", "3"])

    assert arguments.concurrency == 3


def test_get_args_parser_defaults_the_concurrency_to_1() -> None:
    arguments = get_args_parser().parse_args(REQUIRED_ARGS)

    assert arguments.concurrency == 1


@pytest.mark.parametrize("concurrency", ["0", "-1", "abc"])
def test_get_args_parser_rejects_a_concurrency_that_is_not_a_positive_integer(concurrency: str) -> None:
    with pytest.raises(SystemExit):
        get_args_parser().parse_args([*REQUIRED_ARGS, "--concurrency", concurrency])


def fake_pdal_merge_copc(input_files: list[str], output_file: str, crs: str | None = None) -> str:
    # pylint: disable=unused-argument
    Path(output_file).write_bytes(b"copc")
    return output_file


def test_pdal_standardise_copc_merges_the_tile_files_into_one_copc_file_named_after_the_tile(tmp_path: Path) -> None:
    source = tmp_path / "source"
    (source / "x").mkdir(parents=True)
    (source / "y").mkdir()
    (source / "x" / "a.laz").write_bytes(b"laz")
    (source / "y" / "a.laz").write_bytes(b"laz")
    target = tmp_path / "target"
    target.mkdir()
    tile = TileFiles(output="BY16_5000_0410", inputs=[str(source / "x" / "a.laz"), str(source / "y" / "a.laz")])

    with patch(
        "geoprocessor_pointcloud.standardise_copc.pdal_merge_copc", side_effect=fake_pdal_merge_copc
    ) as pdal_merge_copc:
        result = pdal_standardise_copc(tile, SETTINGS, target=str(target))

    assert result == str(target / "BY16_5000_0410.copc.laz")
    assert (target / "BY16_5000_0410.copc.laz").read_bytes() == b"copc"
    pdal_merge_copc.assert_called_once()
    local_inputs = pdal_merge_copc.call_args.args[0]
    assert len(local_inputs) == 2
    assert len(set(local_inputs)) == 2, "inputs with the same file name must not overwrite each other"


def test_pdal_standardise_copc_assigns_the_given_source_crs(tmp_path: Path) -> None:
    source_file = tmp_path / "a.laz"
    source_file.write_bytes(b"laz")
    target = tmp_path / "target"
    target.mkdir()

    with patch(
        "geoprocessor_pointcloud.standardise_copc.pdal_merge_copc", side_effect=fake_pdal_merge_copc
    ) as pdal_merge_copc:
        pdal_standardise_copc(
            TileFiles(output="tile", inputs=[str(source_file)]), SETTINGS, target=str(target), source_crs="EPSG:2193+4440"
        )

    assert pdal_merge_copc.call_args.args[2] == "EPSG:2193+4440"


@mock_aws
def test_pdal_standardise_copc_uploads_with_the_copc_content_type(tmp_path: Path) -> None:
    s3_client: S3Client = client("s3", region_name=DEFAULT_REGION_NAME)
    s3_client.create_bucket(Bucket="testbucket")
    source_file = tmp_path / "a.laz"
    source_file.write_bytes(b"laz")

    with patch("geoprocessor_pointcloud.standardise_copc.pdal_merge_copc", side_effect=fake_pdal_merge_copc):
        result = pdal_standardise_copc(
            TileFiles(output="tile", inputs=[str(source_file)]), SETTINGS, target="s3://testbucket/target/"
        )

    assert result == "s3://testbucket/target/tile.copc.laz"
    uploaded = s3_client.get_object(Bucket="testbucket", Key="target/tile.copc.laz")
    assert uploaded["Body"].read() == b"copc"
    assert uploaded["ContentType"] == "application/vnd.laszip+copc"


def test_pdal_standardise_copc_skips_a_tile_that_has_already_been_processed(tmp_path: Path) -> None:
    target_file = tmp_path / "tile.copc.laz"
    target_file.write_bytes(b"already processed")
    item_file = tmp_path / "tile.json"
    item_file.write_text("{}")

    with patch("geoprocessor_pointcloud.standardise_copc.pdal_merge_copc") as pdal_merge_copc:
        result = pdal_standardise_copc(TileFiles(output="tile", inputs=["s3://bucket/a.laz"]), SETTINGS, target=str(tmp_path))

    assert result == str(target_file)
    assert target_file.read_bytes() == b"already processed"
    assert item_file.read_text() == "{}"
    pdal_merge_copc.assert_not_called()


def test_pdal_standardise_copc_writes_a_missing_item_for_an_already_processed_tile(
    tmp_path: Path, get_pdal_stats: MagicMock
) -> None:
    """A COPC file written before STAC Items were added gets its Item without being merged again."""
    target_file = tmp_path / "tile.copc.laz"
    target_file.write_bytes(b"already processed")

    with patch("geoprocessor_pointcloud.standardise_copc.pdal_merge_copc") as pdal_merge_copc:
        pdal_standardise_copc(TileFiles(output="tile", inputs=["s3://bucket/a.laz"]), SETTINGS, target=str(tmp_path))

    pdal_merge_copc.assert_not_called()
    get_pdal_stats.assert_called_once()
    item = json.loads((tmp_path / "tile.json").read_text())
    assert item["assets"]["data"]["href"] == "./tile.copc.laz"
    assert item["assets"]["data"]["file:checksum"] == multihash_as_hex(b"already processed")


@mock_aws
def test_pdal_standardise_copc_downloads_an_already_processed_tile_once_for_its_item(
    tmp_path: Path, get_pdal_stats: MagicMock
) -> None:
    s3_client: S3Client = client("s3", region_name=DEFAULT_REGION_NAME)
    s3_client.create_bucket(Bucket="testbucket")
    s3_client.put_object(Bucket="testbucket", Key="target/tile.copc.laz", Body=b"already processed")

    with patch("geoprocessor_pointcloud.standardise_copc.copy", wraps=copy) as copy_spy:
        pdal_standardise_copc(
            TileFiles(output="tile", inputs=[str(tmp_path / "a.laz")]), SETTINGS, target="s3://testbucket/target/"
        )

    copy_spy.assert_called_once()
    assert copy_spy.call_args.kwargs["source"] == "s3://testbucket/target/tile.copc.laz"
    # the stats are read from the downloaded copy, not from S3
    assert get_pdal_stats.call_args.args[0] == copy_spy.call_args.kwargs["target"]
    item = json.loads(s3_client.get_object(Bucket="testbucket", Key="target/tile.json")["Body"].read())
    assert item["assets"]["data"]["file:checksum"] == multihash_as_hex(b"already processed")


def test_pdal_standardise_copc_names_the_classes_of_its_domain(tmp_path: Path, get_pdal_stats: MagicMock) -> None:
    get_pdal_stats.return_value = replace(STATS, classification_counts={64: 2})
    source_file = tmp_path / "a.laz"
    source_file.write_bytes(b"laz")

    with patch("geoprocessor_pointcloud.standardise_copc.pdal_merge_copc", side_effect=fake_pdal_merge_copc):
        pdal_standardise_copc(
            TileFiles(output="BY16_5000_0410", inputs=[str(source_file)]),
            replace(SETTINGS, domain="coastal"),
            target=str(tmp_path),
        )

    item = json.loads((tmp_path / "BY16_5000_0410.json").read_text())
    assert item["properties"]["classification:classes"][0]["name"] == "submerged-aquatic-vegetation"


def test_pdal_standardise_copc_writes_the_item_next_to_the_copc_file(tmp_path: Path, get_pdal_stats: MagicMock) -> None:
    source_file = tmp_path / "a.laz"
    source_file.write_bytes(b"laz")
    target = tmp_path / "target"
    target.mkdir()

    with patch("geoprocessor_pointcloud.standardise_copc.pdal_merge_copc", side_effect=fake_pdal_merge_copc):
        pdal_standardise_copc(TileFiles(output="BY16_5000_0410", inputs=[str(source_file)]), SETTINGS, target=str(target))

    item = json.loads((target / "BY16_5000_0410.json").read_text())
    assert item["id"] == "BY16_5000_0410"
    assert item["collection"] == "01HQRJ"
    assert item["assets"]["data"]["href"] == "./BY16_5000_0410.copc.laz"
    assert item["assets"]["data"]["file:checksum"] == multihash_as_hex(b"copc")
    assert item["properties"]["start_datetime"] == "2023-12-31T11:00:00Z"
    assert item["properties"]["end_datetime"] == "2024-01-31T11:00:00Z"
    assert item["properties"]["processing:software"]["pdal"] == "pdal 2.10.2"
    assert item["properties"]["pc:count"] == 2
    # the stats are read from the local copy, not downloaded again from the target
    assert get_pdal_stats.call_args.args[0] != str(target / "BY16_5000_0410.copc.laz")


@mock_aws
def test_pdal_standardise_copc_uploads_the_item_as_geojson(tmp_path: Path) -> None:
    s3_client: S3Client = client("s3", region_name=DEFAULT_REGION_NAME)
    s3_client.create_bucket(Bucket="testbucket")
    source_file = tmp_path / "a.laz"
    source_file.write_bytes(b"laz")

    with patch("geoprocessor_pointcloud.standardise_copc.pdal_merge_copc", side_effect=fake_pdal_merge_copc):
        pdal_standardise_copc(TileFiles(output="tile", inputs=[str(source_file)]), SETTINGS, target="s3://testbucket/target/")

    uploaded = s3_client.get_object(Bucket="testbucket", Key="target/tile.json")
    assert uploaded["ContentType"] == "application/geo+json"
    assert json.loads(uploaded["Body"].read())["assets"]["data"]["href"] == "./tile.copc.laz"


def test_pdal_standardise_copc_writes_no_item_when_pdal_writes_no_file(tmp_path: Path) -> None:
    source_file = tmp_path / "empty.laz"
    source_file.write_bytes(b"laz without points")
    target = tmp_path / "target"
    target.mkdir()

    with (
        patch("geoprocessor_pointcloud.standardise_copc.pdal_merge_copc"),
        pytest.raises(PDALExecutionException),
    ):
        pdal_standardise_copc(TileFiles(output="tile", inputs=[str(source_file)]), SETTINGS, target=str(target))

    assert not (target / "tile.json").exists()


@pytest.mark.parametrize("missing", ["--collection-id", "--start-datetime", "--end-datetime"])
def test_get_args_parser_requires_the_stac_arguments(missing: str) -> None:
    arguments = list(REQUIRED_ARGS)
    index = arguments.index(missing)
    del arguments[index : index + 2]

    with pytest.raises(SystemExit):
        get_args_parser().parse_args(arguments)


def test_get_args_parser_reads_the_dates() -> None:
    arguments = get_args_parser().parse_args(REQUIRED_ARGS)

    assert arguments.collection_id == "01HQRJ"
    assert arguments.start_datetime.strftime("%Y-%m-%d") == "2024-01-01"
    assert arguments.end_datetime.strftime("%Y-%m-%d") == "2024-02-01"


def test_pdal_standardise_copc_overwrites_an_existing_output_when_forced(tmp_path: Path) -> None:
    source_file = tmp_path / "a.laz"
    source_file.write_bytes(b"laz")
    target_file = tmp_path / "tile.copc.laz"
    target_file.write_bytes(b"already processed")

    with patch("geoprocessor_pointcloud.standardise_copc.pdal_merge_copc", side_effect=fake_pdal_merge_copc):
        result = pdal_standardise_copc(
            TileFiles(output="tile", inputs=[str(source_file)]), SETTINGS, target=str(tmp_path), force=True
        )

    assert result == str(target_file)
    assert target_file.read_bytes() == b"copc"


@pytest.mark.parametrize("force", [False, True])
def test_pdal_standardise_copc_refuses_to_overwrite_a_source_file(tmp_path: Path, force: bool) -> None:
    """A COPC source named after the tile and processed into its own directory would be replaced by the output."""
    source_file = tmp_path / "tile.copc.laz"
    source_file.write_bytes(b"source")
    tile = TileFiles(output="tile", inputs=[str(tmp_path / "other.laz"), str(source_file)])

    with (
        patch("geoprocessor_pointcloud.standardise_copc.pdal_merge_copc") as pdal_merge_copc,
        pytest.raises(ValueError, match="would overwrite a source file"),
    ):
        pdal_standardise_copc(tile, SETTINGS, target=f"{tmp_path}/./", force=force)

    assert source_file.read_bytes() == b"source"
    pdal_merge_copc.assert_not_called()


def test_pdal_standardise_copc_refuses_to_overwrite_a_source_file_on_s3() -> None:
    with (
        patch("geoprocessor_pointcloud.standardise_copc.pdal_merge_copc") as pdal_merge_copc,
        pytest.raises(ValueError, match="would overwrite a source file"),
    ):
        pdal_standardise_copc(
            TileFiles(output="tile", inputs=["s3://bucket/path/tile.copc.laz"]),
            SETTINGS,
            target="s3://bucket/path",
            force=True,
        )

    pdal_merge_copc.assert_not_called()


def test_pdal_standardise_copc_raises_when_pdal_writes_no_file(tmp_path: Path) -> None:
    """`writers.copc` writes nothing when the source files have no points and still exits 0."""
    source_file = tmp_path / "empty.laz"
    source_file.write_bytes(b"laz without points")
    target = tmp_path / "target"
    target.mkdir()

    with (
        patch("geoprocessor_pointcloud.standardise_copc.pdal_merge_copc"),
        pytest.raises(PDALExecutionException, match=re.escape(f"tile, its source files may have no points: {source_file}")),
    ):
        pdal_standardise_copc(TileFiles(output="tile", inputs=[str(source_file)]), SETTINGS, target=str(target))

    assert not list(target.iterdir())
