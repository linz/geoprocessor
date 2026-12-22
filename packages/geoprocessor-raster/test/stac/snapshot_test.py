"""Snapshot tests for the full raster STAC Item and Collection JSON.

These are the safety net for the generic STAC core refactor (TDE-2276): every commit in that
refactor must keep these passing without editing the saved snapshots.

The saved JSON lives in `test/data/snapshots/`. When a change is *meant* to alter the output,
regenerate the snapshots and review the diff in git before committing:

    UPDATE_SNAPSHOTS=1 uv run pytest packages/geoprocessor-raster/test/stac/snapshot_test.py
"""

import json
import os
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from data_dir import DATA_DIR
from geoprocessor_common.data_type import DataType
from geoprocessor_raster.stac.collection_settings import RasterCollectionSettings
from geoprocessor_raster.stac.create_collection import create_collection
from geoprocessor_raster.stac.create_item import create_item
from geoprocessor_raster.testing.generators import any_gdal_processing_package
from shapely.geometry import Polygon, shape

SNAPSHOT_DIR = DATA_DIR / "snapshots"

CREATED = "2024-01-01T00:00:00Z"
UPDATED = "2025-06-01T00:00:00Z"
START = "2023-02-01T00:00:00Z"
END = "2023-02-03T00:00:00Z"
CHECKSUM_A = "1220aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
CHECKSUM_B = "1220bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
CHECKSUM_B_RESUPPLIED = "1220cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc"

# Two side-by-side tiles, in NZTM-like coordinates
GEOMETRY_A: dict[str, Any] = {
    "type": "Polygon",
    "coordinates": [
        [
            [1750000.0, 5900000.0],
            [1751000.0, 5900000.0],
            [1751000.0, 5899000.0],
            [1750000.0, 5899000.0],
            [1750000.0, 5900000.0],
        ]
    ],
}
GEOMETRY_B: dict[str, Any] = {
    "type": "Polygon",
    "coordinates": [
        [
            [1751000.0, 5900000.0],
            [1752000.0, 5900000.0],
            [1752000.0, 5899000.0],
            [1751000.0, 5899000.0],
            [1751000.0, 5900000.0],
        ]
    ],
}


@pytest.fixture(autouse=True)
def fixed_build_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pin the environment values that end up in `processing:*` so the output is the same on every run."""
    monkeypatch.setenv("GIT_HASH", "0000000000000000000000000000000000000000")
    monkeypatch.setenv("GIT_VERSION", "v0.0.0-snapshot")


def assert_matches_snapshots(snapshots: Mapping[str, Mapping[str, Any]]) -> None:
    """Compare each STAC document with `test/data/snapshots/<name>.json`.

    When `UPDATE_SNAPSHOTS=1`, (re)write all the files instead, then skip the test: an update run
    compares nothing, so it must never be reported as a pass (e.g. if the variable leaked into CI).
    """
    # normalise tuples, enums, etc. to plain JSON values
    actuals = {name: json.loads(json.dumps(stac)) for name, stac in snapshots.items()}

    if os.environ.get("UPDATE_SNAPSHOTS") == "1":
        SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
        for name, actual in actuals.items():
            (SNAPSHOT_DIR / f"{name}.json").write_text(
                json.dumps(actual, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
        pytest.skip(f"UPDATE_SNAPSHOTS=1: wrote {', '.join(actuals)}; nothing was compared")

    for name, actual in actuals.items():
        snapshot_path = SNAPSHOT_DIR / f"{name}.json"
        assert snapshot_path.exists(), f"Missing snapshot {snapshot_path}. Run with UPDATE_SNAPSHOTS=1 to create it."
        # compare the text, not the dicts: dict equality ignores key order, and we want a stable key order
        expected = snapshot_path.read_text(encoding="utf-8")
        actual_text = json.dumps(actual, indent=2, ensure_ascii=False) + "\n"
        assert actual_text == expected, f"{name} does not match its snapshot (content or key order)"


def make_item(
    id_: str, geometry: dict[str, Any], checksum: str, collection_id: str, odr_url: str | None = None
) -> dict[str, Any]:
    bbox = Polygon(geometry["coordinates"][0]).bounds
    item = create_item(
        asset_path=f"s3://bucket/source/{id_}.tiff",
        start_datetime=START,
        end_datetime=END,
        collection_id=collection_id,
        processing_package=any_gdal_processing_package("3.11.0"),
        current_datetime=UPDATED if odr_url else CREATED,
        geometry=geometry,  # type: ignore[arg-type]
        bbox=bbox,
        odr_url=odr_url,
        asset_checksum=checksum,
    )
    stac: dict[str, Any] = {**item.stac}
    return stac


def run_case(name: str, context: RasterCollectionSettings, tmp_path: Path, with_capture_area: bool = True) -> None:
    assert context.collection_id
    items = [
        make_item("BQ31_5000_0101", GEOMETRY_A, CHECKSUM_A, context.collection_id),
        make_item("BQ31_5000_0102", GEOMETRY_B, CHECKSUM_B, context.collection_id),
    ]
    polygons = [shape(item["geometry"]) for item in items] if with_capture_area else []

    collection = create_collection(
        collection_settings=context,
        current_datetime=CREATED,
        stac_items=items,
        item_polygons=polygons,
        uri=tmp_path.as_posix(),
    )

    assert_matches_snapshots({f"{name}_item": items[0], f"{name}_collection": collection.stac})


def test_snapshot_imagery(tmp_path: Path) -> None:
    context = RasterCollectionSettings(
        category="rural-aerial-photos",
        domain="land",
        region="hawkes-bay",
        gsd=Decimal("0.3"),
        data_type=DataType.UINT8,
        lifecycle="completed",
        linz_slug="hawkes-bay_2023_0.3m",
        collection_id="01HSNAPSHOTIMAGERY0000000000",
        producers=["Aerial Surveys"],
        licensors=["Hawke's Bay Regional Council"],
    )
    run_case("imagery", context, tmp_path)


def test_snapshot_dem(tmp_path: Path) -> None:
    context = RasterCollectionSettings(
        category="dem",
        domain="land",
        region="hawkes-bay",
        gsd=Decimal("1"),
        data_type=DataType.FLOAT32,
        lifecycle="completed",
        linz_slug="hawkes-bay_2023",
        collection_id="01HSNAPSHOTDEM00000000000000",
        producers=["Aerial Surveys"],
        licensors=["Hawke's Bay Regional Council"],
    )
    run_case("dem", context, tmp_path)


def test_snapshot_hillshade(tmp_path: Path) -> None:
    context = RasterCollectionSettings(
        category="dem-hillshade",
        domain="land",
        region="new-zealand",
        gsd=Decimal("8"),
        data_type=DataType.UINT8,
        lifecycle="completed",
        linz_slug="new-zealand",
        collection_id="01HSNAPSHOTHILLSHADE00000000",
        add_title_suffix=False,
    )
    run_case("hillshade", context, tmp_path, with_capture_area=False)


def test_snapshot_resupply(tmp_path: Path) -> None:
    """Publish two tiles, then re-supply one of them with a changed file.

    Checks the re-supply rules: the collection ID and `created` stay the same, the re-supplied Item is
    replaced (not duplicated), and the untouched Item is kept.
    """
    context = RasterCollectionSettings(
        category="rural-aerial-photos",
        domain="land",
        region="hawkes-bay",
        gsd=Decimal("0.3"),
        data_type=DataType.UINT8,
        lifecycle="completed",
        linz_slug="hawkes-bay_2023_0.3m",
        collection_id="01HSNAPSHOTRESUPPLY000000000",
        producers=["Aerial Surveys"],
        licensors=["Hawke's Bay Regional Council"],
    )
    assert context.collection_id

    # 1. First publish, written to a fake ODR folder
    published = tmp_path / "published"
    published.mkdir()
    first_items = [
        make_item("BQ31_5000_0101", GEOMETRY_A, CHECKSUM_A, context.collection_id),
        make_item("BQ31_5000_0102", GEOMETRY_B, CHECKSUM_B, context.collection_id),
    ]
    first_collection = create_collection(
        collection_settings=context,
        current_datetime=CREATED,
        stac_items=first_items,
        item_polygons=[shape(item["geometry"]) for item in first_items],
        uri=published.as_posix(),
    )
    for item in first_items:
        (published / f"{item['id']}.json").write_text(json.dumps(item))
    first_collection.write_to((published / "collection.json").as_posix())

    # 2. Re-supply tile B with a changed file
    resupplied_item = make_item(
        "BQ31_5000_0102", GEOMETRY_B, CHECKSUM_B_RESUPPLIED, context.collection_id, odr_url=published.as_posix()
    )
    target = tmp_path / "target"
    target.mkdir()
    collection = create_collection(
        collection_settings=context,
        current_datetime=UPDATED,
        stac_items=[resupplied_item],
        item_polygons=[shape(resupplied_item["geometry"])],
        uri=target.as_posix(),
        odr_url=published.as_posix(),
    )

    assert collection.stac["id"] == context.collection_id
    assert_matches_snapshots({"resupply_item": resupplied_item, "resupply_collection": collection.stac})
