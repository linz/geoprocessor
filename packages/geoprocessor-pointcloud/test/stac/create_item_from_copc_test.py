import json
from dataclasses import replace
from importlib.metadata import version
from pathlib import Path
from typing import Any

import pytest
from geoprocessor_common.files import fs
from geoprocessor_pdal.pdal_stats import PointCloudStats
from geoprocessor_pointcloud.stac.create_item import ItemSettings, create_item
from geoprocessor_stac.util.stac_extensions import StacExtensions

NOW = "2026-12-09T00:00:00Z"

STATS = PointCloudStats(
    count=500,
    bbox=(1750000, 5900000.09, 1750099.63, 5900099.99),
    bbox_wgs84=(174.6865156, -37.03423362, 174.6876553, -37.03331755),
    geometry_wgs84={
        "type": "Polygon",
        "coordinates": [
            [
                [174.6865355, -37.0342336],
                [174.6865156, -37.0333335],
                [174.6876354, -37.0333175],
                [174.6876553, -37.0342177],
                [174.6865355, -37.0342336],
            ]
        ],
    },
    schema=[{"name": "X", "size": 8, "type": "floating"}, {"name": "Classification", "size": 1, "type": "unsigned"}],
    classification_counts={2: 263, 6: 237},
    statistics=[
        {
            "name": "X",
            "position": 0,
            "average": 1750048.217,
            "count": 500,
            "maximum": 1750099.63,
            "minimum": 1750000,
            "stddev": 29.2312095,
            "variance": 854.463609,
        }
    ],
)


@pytest.fixture(name="copc_file")
def fixture_copc_file(tmp_path: Path) -> str:
    path = tmp_path / "BY16_5000_0410.copc.laz"
    path.write_bytes(b"copc")
    return str(path)


def create_item_stac(
    copc_file: str,
    monkeypatch: pytest.MonkeyPatch,
    *,
    asset_checksum: str | None = None,
    stats: PointCloudStats = STATS,
    domain: str = "land",
    current_datetime: str = NOW,
    end_datetime: str = "2024-02-01T00:00:00Z",
    odr_url: str | None = None,
) -> dict[str, Any]:
    monkeypatch.setenv("GIT_HASH", "abc123")
    monkeypatch.setenv("GIT_VERSION", "v11.3.0")
    item = create_item(
        copc_file,
        "BY16_5000_0410",
        stats,
        ItemSettings(
            collection_id="01HQRJ",
            start_datetime="2024-01-01T00:00:00Z",
            end_datetime=end_datetime,
            current_datetime=current_datetime,
            pdal_version="pdal 2.10.2",
            domain=domain,
            odr_url=odr_url,
        ),
        asset_checksum=asset_checksum,
    )
    stac: dict[str, Any] = {**item.stac}
    return stac


def test_the_copc_file_is_the_data_asset(copc_file: str, monkeypatch: pytest.MonkeyPatch) -> None:
    stac = create_item_stac(copc_file, monkeypatch)

    assert stac["id"] == "BY16_5000_0410"
    assert stac["assets"] == {
        "data": {
            "href": "./BY16_5000_0410.copc.laz",
            "type": "application/vnd.laszip+copc",
            "roles": ["data"],
            "file:checksum": fs.multihash(copc_file),
            "created": NOW,
            "updated": NOW,
        }
    }


def test_the_item_lists_its_point_classes(copc_file: str, monkeypatch: pytest.MonkeyPatch) -> None:
    stac = create_item_stac(copc_file, monkeypatch)

    assert stac["properties"]["classification:classes"] == [
        {"value": 2, "name": "ground", "title": "Ground", "count": 263, "percentage": 52.6},
        {"value": 6, "name": "building", "title": "Building", "count": 237, "percentage": 47.4},
    ]


def test_a_coastal_item_names_the_3d_coastal_mapping_classes(copc_file: str, monkeypatch: pytest.MonkeyPatch) -> None:
    stats = replace(STATS, classification_counts={2: 90, 64: 10})

    coastal = create_item_stac(copc_file, monkeypatch, stats=stats, domain="coastal")
    land = create_item_stac(copc_file, monkeypatch, stats=stats)

    assert coastal["properties"]["classification:classes"][1]["name"] == "submerged-aquatic-vegetation"
    assert land["properties"]["classification:classes"][1]["name"] == "class-64"


def test_a_known_checksum_is_used_as_it_is(copc_file: str, monkeypatch: pytest.MonkeyPatch) -> None:
    stac = create_item_stac(copc_file, monkeypatch, asset_checksum="1220ab")

    assert stac["assets"]["data"]["file:checksum"] == "1220ab"


def test_the_processing_software_is_pdal(copc_file: str, monkeypatch: pytest.MonkeyPatch) -> None:
    stac = create_item_stac(copc_file, monkeypatch)

    assert stac["properties"]["processing:software"] == {
        "pdal": "pdal 2.10.2",
        "geoprocessor-pointcloud": version("geoprocessor-pointcloud"),
        "linz/geoprocessor": "https://github.com/linz/geoprocessor/commit/abc123",
    }
    assert stac["properties"]["processing:version"] == "v11.3.0"
    assert stac["properties"]["processing:datetime"] == NOW
    assert StacExtensions.processing.value in stac["stac_extensions"]


def test_the_item_has_the_capture_dates(copc_file: str, monkeypatch: pytest.MonkeyPatch) -> None:
    properties = create_item_stac(copc_file, monkeypatch)["properties"]

    assert properties["start_datetime"] == "2024-01-01T00:00:00Z"
    assert properties["end_datetime"] == "2024-02-01T00:00:00Z"
    assert properties["datetime"] is None


def test_the_item_uses_the_wgs84_bounds(copc_file: str, monkeypatch: pytest.MonkeyPatch) -> None:
    stac = create_item_stac(copc_file, monkeypatch)

    assert stac["bbox"] == STATS.bbox_wgs84
    assert stac["geometry"] == STATS.geometry_wgs84


def test_the_item_links_to_its_collection(copc_file: str, monkeypatch: pytest.MonkeyPatch) -> None:
    stac = create_item_stac(copc_file, monkeypatch)

    assert stac["collection"] == "01HQRJ"
    assert [(link["rel"], link["href"]) for link in stac["links"]] == [
        ("self", "./BY16_5000_0410.json"),
        ("collection", "./collection.json"),
        ("parent", "./collection.json"),
    ]


def test_the_item_has_the_point_cloud_fields(copc_file: str, monkeypatch: pytest.MonkeyPatch) -> None:
    stac = create_item_stac(copc_file, monkeypatch)

    assert stac["properties"]["pc:count"] == 500
    assert stac["properties"]["pc:type"] == "lidar"
    assert stac["properties"]["pc:schemas"] == STATS.schema
    assert stac["properties"]["pc:density"] == round(500 / (99.63 * 99.9), 2)
    assert stac["properties"]["pc:statistics"] == STATS.statistics
    assert "pc:encoding" not in stac["properties"], "removed in the point cloud extension v2.0.0"


def test_no_density_or_statistics_when_pdal_has_none(copc_file: str, monkeypatch: pytest.MonkeyPatch) -> None:
    stats = replace(STATS, bbox=(1750000, 5900000, 1750000, 5900000), statistics=[])

    stac = create_item_stac(copc_file, monkeypatch, stats=stats)

    assert "pc:density" not in stac["properties"]
    assert "pc:statistics" not in stac["properties"]


def test_the_item_lists_every_extension_it_uses_once(copc_file: str, monkeypatch: pytest.MonkeyPatch) -> None:
    stac = create_item_stac(copc_file, monkeypatch)

    assert stac["stac_extensions"] == [
        StacExtensions.classification.value,
        StacExtensions.file.value,
        StacExtensions.processing.value,
        StacExtensions.pointcloud.value,
    ]


def test_no_classification_without_class_counts(copc_file: str, monkeypatch: pytest.MonkeyPatch) -> None:
    stac = create_item_stac(copc_file, monkeypatch, stats=replace(STATS, classification_counts={}))

    assert "classification:classes" not in stac["properties"]
    assert StacExtensions.classification.value not in stac["stac_extensions"]


RESUPPLY_NOW = "2026-12-23T00:00:00Z"


def publish_item(copc_file: str, monkeypatch: pytest.MonkeyPatch, odr: Path, asset_checksum: str = "1220aa") -> None:
    odr.mkdir()
    published = create_item_stac(copc_file, monkeypatch, asset_checksum=asset_checksum)
    (odr / "BY16_5000_0410.json").write_text(json.dumps(published), encoding="utf-8")


def test_a_resupply_of_an_unchanged_file_keeps_the_published_dates(
    copc_file: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    publish_item(copc_file, monkeypatch, tmp_path / "odr")

    stac = create_item_stac(
        copc_file, monkeypatch, asset_checksum="1220aa", current_datetime=RESUPPLY_NOW, odr_url=str(tmp_path / "odr")
    )

    assert stac["properties"]["created"] == NOW
    assert stac["properties"]["updated"] == NOW
    assert stac["properties"]["processing:datetime"] == NOW
    assert stac["assets"]["data"]["created"] == NOW
    assert stac["assets"]["data"]["updated"] == NOW


def test_a_resupply_of_a_changed_file_keeps_only_the_published_created_dates(
    copc_file: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    publish_item(copc_file, monkeypatch, tmp_path / "odr")

    stac = create_item_stac(
        copc_file, monkeypatch, asset_checksum="1220bb", current_datetime=RESUPPLY_NOW, odr_url=str(tmp_path / "odr")
    )

    assert stac["properties"]["created"] == NOW
    assert stac["properties"]["updated"] == RESUPPLY_NOW
    assert stac["properties"]["processing:datetime"] == RESUPPLY_NOW
    assert stac["assets"]["data"]["created"] == NOW
    assert stac["assets"]["data"]["updated"] == RESUPPLY_NOW


def test_a_resupply_with_changed_metadata_updates_the_item_but_not_the_asset(
    copc_file: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    publish_item(copc_file, monkeypatch, tmp_path / "odr")

    stac = create_item_stac(
        copc_file,
        monkeypatch,
        asset_checksum="1220aa",
        current_datetime=RESUPPLY_NOW,
        end_datetime="2024-03-01T00:00:00Z",
        odr_url=str(tmp_path / "odr"),
    )

    assert stac["properties"]["created"] == NOW
    assert stac["properties"]["updated"] == RESUPPLY_NOW
    assert stac["assets"]["data"]["updated"] == NOW


def test_a_resupply_of_a_new_tile_creates_a_new_item(copc_file: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "odr").mkdir()

    stac = create_item_stac(
        copc_file, monkeypatch, asset_checksum="1220aa", current_datetime=RESUPPLY_NOW, odr_url=str(tmp_path / "odr")
    )

    assert stac["properties"]["created"] == RESUPPLY_NOW
    assert stac["properties"]["updated"] == RESUPPLY_NOW
    assert stac["assets"]["data"]["created"] == RESUPPLY_NOW
