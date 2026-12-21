import json
from os import environ
from pathlib import Path
from unittest.mock import patch

from data_dir import DATA_DIR
from geoprocessor_raster.stac.create_item import create_item
from geoprocessor_raster.testing.generators import any_gdal_processing_package, any_geometry_and_bbox, any_multihash_as_hex
from geoprocessor_raster.testing.helpers import any_epoch_datetime_string
from pytest_subtests import SubTests

EMPTY_TIFF_MULTIHASH = "12205f300ac3bd1d289da1517144d4851050e544c43c58c23ccfcc1f6968f764a45a"


def test_create_item(subtests: SubTests) -> None:
    fake_geometry, fake_bbox = any_geometry_and_bbox()
    current_datetime = any_epoch_datetime_string()
    item = create_item(
        str(DATA_DIR / "empty.tiff"),
        "",
        "",
        "abc123",
        any_gdal_processing_package(),
        current_datetime,
        fake_geometry,
        fake_bbox,
    )

    with subtests.test(msg="properties.created"):
        assert item.stac["properties"]["created"] == current_datetime

    with subtests.test(msg="properties.updated"):
        assert item.stac["properties"]["updated"] == current_datetime

    with subtests.test(msg="assets.visual.created"):
        assert item.stac["assets"]["visual"]["created"] == current_datetime

    with subtests.test(msg="assets.visual.updated"):
        assert item.stac["assets"]["visual"]["updated"] == current_datetime


def test_create_item_computes_checksum_from_the_asset() -> None:
    fake_geometry, fake_bbox = any_geometry_and_bbox()

    item = create_item(
        str(DATA_DIR / "empty.tiff"),
        "",
        "",
        "abc123",
        any_gdal_processing_package(),
        any_epoch_datetime_string(),
        fake_geometry,
        fake_bbox,
    )

    assert item.stac["assets"]["visual"]["file:checksum"] == EMPTY_TIFF_MULTIHASH


def test_create_item_uses_the_supplied_checksum() -> None:
    """A checksum computed while writing the asset is reused, to avoid reading a multi GB asset back."""
    fake_geometry, fake_bbox = any_geometry_and_bbox()
    asset_checksum = any_multihash_as_hex()

    item = create_item(
        str(DATA_DIR / "empty.tiff"),
        "",
        "",
        "abc123",
        any_gdal_processing_package(),
        any_epoch_datetime_string(),
        fake_geometry,
        fake_bbox,
        asset_checksum=asset_checksum,
    )

    assert item.stac["assets"]["visual"]["file:checksum"] == asset_checksum


def test_create_item_when_resupplying(subtests: SubTests, tmp_path: Path) -> None:
    item_name = "empty"
    existing_item = tmp_path / f"{item_name}.json"
    tiff_path = str(DATA_DIR / f"{item_name}.tiff")
    derived_from_path = str(DATA_DIR / "fake_item.json")
    created_datetime = "created datetime"
    updated_datetime = "updated datetime"
    links = [
        {
            "href": derived_from_path,
            "rel": "derived_from",
            "type": "application/geo+json",
            "file:checksum": "1220f33d983b9c84d3d0c44f37f4a1b842295a960abcdd3889b898f42988f9e93604",
        },
        {
            "href": "path/to/an/old/derived_from",
            "rel": "derived_from",
            "type": "application/geo+json",
            "file:checksum": "123",
        },
    ]
    existing_item_content = {
        "type": "Feature",
        "id": item_name,
        "links": links,
        "assets": {
            "visual": {
                "href": tiff_path,
                "type": "image/tiff; application=geotiff; profile=cloud-optimized",
                "file:checksum": EMPTY_TIFF_MULTIHASH,
                "created": created_datetime,
                "updated": updated_datetime,
            }
        },
        "properties": {"created": created_datetime, "updated": updated_datetime},
    }

    existing_item.write_text(json.dumps(existing_item_content))
    fake_geometry, fake_bbox = any_geometry_and_bbox()

    current_datetime = "current datetime"
    item = create_item(
        tiff_path,
        "",
        "",
        "abc123",
        any_gdal_processing_package(),
        current_datetime,
        fake_geometry,
        fake_bbox,
        derived_from=[derived_from_path],
        odr_url=tmp_path.as_posix(),
    )

    with subtests.test(msg="properties.created"):
        assert item.stac["properties"]["created"] == created_datetime

    with subtests.test(msg="properties.updated"):
        assert item.stac["properties"]["updated"] == current_datetime

    with subtests.test(msg="assets.visual.created"):
        assert item.stac["assets"]["visual"]["created"] == created_datetime

    with subtests.test(msg="assets.visual.updated"):
        assert item.stac["assets"]["visual"]["updated"] == updated_datetime

    with subtests.test(msg="links"):
        assert len(item.stac["links"]) == 3


def test_create_item_when_resupplying_with_changed_file(subtests: SubTests, tmp_path: Path) -> None:
    item_name = "empty"
    original_item = tmp_path / f"{item_name}.json"
    asset_file = str(DATA_DIR / f"{item_name}.tiff")
    created_datetime = "created datetime"
    updated_datetime = "updated datetime"
    original_item_content = {
        "type": "Feature",
        "id": item_name,
        "stac_extensions": [
            "https://stac-extensions.github.io/file/v2.0.0/schema.json",
        ],
        "assets": {
            "visual": {
                "href": asset_file,
                "type": "image/tiff; application=geotiff; profile=cloud-optimized",
                "file:checksum": any_multihash_as_hex(),
                "created": created_datetime,
                "updated": updated_datetime,
            }
        },
        "properties": {"created": created_datetime, "updated": updated_datetime},
    }

    original_item.write_text(json.dumps(original_item_content))

    current_datetime = "current datetime"
    fake_geometry, fake_bbox = any_geometry_and_bbox()
    item = create_item(
        str(DATA_DIR / "empty.tiff"),
        "",
        "",
        "abc123",
        any_gdal_processing_package(),
        current_datetime,
        fake_geometry,
        fake_bbox,
        odr_url=tmp_path.as_posix(),
    )

    with subtests.test(msg="assets.visual.created"):
        assert item.stac["assets"]["visual"]["created"] == created_datetime

    with subtests.test(msg="assets.visual.updated"):
        assert item.stac["assets"]["visual"]["updated"] == current_datetime


def test_create_item_with_derived_from(tmp_path: Path) -> None:
    derived_from_path = tmp_path / "derived_from_item.json"
    fake_item = {
        "type": "Feature",
        "id": "fake_item",
        "properties": {"start_datetime": "2024-09-02T12:00:00Z", "end_datetime": "2024-09-02T12:00:00Z"},
    }
    derived_from_path.write_text(json.dumps(fake_item))
    fake_geometry, fake_bbox = any_geometry_and_bbox()

    item = create_item(
        str(DATA_DIR / "empty.tiff"),
        "",
        "",
        "abc123",
        any_gdal_processing_package(),
        "any current datetime",
        fake_geometry,
        fake_bbox,
        derived_from=[derived_from_path.as_posix()],
    )

    assert {
        "href": derived_from_path.as_posix(),
        "rel": "derived_from",
        "type": "application/geo+json",
        "file:checksum": "12209c3d50f21fdd739de5c76b3c7ca60ee7f5cf69c2cf92b1d0136308cf63d9c5d5",
    } in item.stac["links"]


def test_create_item_with_derived_from_datetimes(tmp_path: Path) -> None:
    derived_from_path_a = tmp_path / "derived_from_item_a.json"
    derived_from_path_b = tmp_path / "derived_from_item_b.json"
    fake_item_a = {
        "type": "Feature",
        "id": "fake_item",
        "properties": {"start_datetime": "2024-09-02T12:00:00Z", "end_datetime": "2024-09-02T12:00:00Z"},
    }
    fake_item_b = {
        "type": "Feature",
        "id": "fake_item",
        "properties": {"start_datetime": "1998-02-12T11:00:00Z", "end_datetime": "1999-09-02T12:00:00Z"},
    }
    derived_from_path_a.write_text(json.dumps(fake_item_a))
    derived_from_path_b.write_text(json.dumps(fake_item_b))
    fake_geometry, fake_bbox = any_geometry_and_bbox()

    item = create_item(
        str(DATA_DIR / "empty.tiff"),
        "",
        "",
        "abc123",
        any_gdal_processing_package(),
        "any current datetime",
        fake_geometry,
        fake_bbox,
        derived_from=[derived_from_path_a.as_posix(), derived_from_path_b.as_posix()],
    )

    assert item.stac["properties"]["start_datetime"] == "1998-02-12T11:00:00Z"
    assert item.stac["properties"]["end_datetime"] == "2024-09-02T12:00:00Z"


def test_create_item_with_odr_url(tmp_path: Path) -> None:
    item_name = "empty"
    existing_item_file = tmp_path / f"{item_name}.json"
    tiff_path = str(DATA_DIR / f"{item_name}.tiff")

    fake_geometry, fake_bbox = any_geometry_and_bbox()

    item_from_scratch = create_item(
        tiff_path,
        "a start datetime",
        "an end datetime",
        item_name,
        any_gdal_processing_package(),
        "this current datetime",
        fake_geometry,
        fake_bbox,
    )
    existing_item_file.write_text(json.dumps(item_from_scratch.stac))
    item_from_odr_unchanged = create_item(
        tiff_path,
        "a start datetime",
        "an end datetime",
        item_name,
        any_gdal_processing_package(),
        "this current datetime",
        fake_geometry,
        fake_bbox,
        odr_url=tmp_path.as_posix(),
    )
    assert item_from_odr_unchanged.stac == item_from_scratch.stac

    item_from_odr_changed = create_item(
        tiff_path,
        "another start datetime",
        "another end datetime",
        item_name,
        any_gdal_processing_package("another GDAL version"),
        "another current datetime",
        fake_geometry,
        fake_bbox,
        odr_url=tmp_path.as_posix(),
    )
    del item_from_odr_changed.stac["properties"]["start_datetime"]
    del item_from_odr_changed.stac["properties"]["end_datetime"]
    del item_from_scratch.stac["properties"]["start_datetime"]
    del item_from_scratch.stac["properties"]["end_datetime"]
    assert item_from_odr_changed.stac == item_from_scratch.stac


def test_create_item_when_resupplying_with_new_file(subtests: SubTests, tmp_path: Path) -> None:
    fake_geometry, fake_bbox = any_geometry_and_bbox()

    current_datetime = "current datetime"
    item = create_item(
        str(DATA_DIR / "empty.tiff"),
        "",
        "",
        "abc123",
        any_gdal_processing_package(),
        current_datetime,
        fake_geometry,
        fake_bbox,
        odr_url=tmp_path.as_posix(),
    )

    with subtests.test("created"):
        assert item.stac["properties"]["created"] == current_datetime

    with subtests.test("updated"):
        assert item.stac["properties"]["updated"] == current_datetime


def test_create_item_when_resupplying_with_changed_asset_file(subtests: SubTests, tmp_path: Path) -> None:
    item_name = "empty"
    original_item = tmp_path / f"{item_name}.json"
    asset_file = str(DATA_DIR / f"{item_name}.tiff")
    created_datetime = "created datetime"
    updated_datetime = "updated datetime"
    original_item_content = {
        "type": "Feature",
        "id": item_name,
        "stac_extensions": [
            "https://stac-extensions.github.io/file/v2.0.0/schema.json",
        ],
        "assets": {
            "visual": {
                "href": asset_file,
                "type": "image/tiff; application=geotiff; profile=cloud-optimized",
                "file:checksum": any_multihash_as_hex(),
                "created": created_datetime,
                "updated": updated_datetime,
            }
        },
        "properties": {"created": created_datetime, "updated": updated_datetime},
    }

    original_item.write_text(json.dumps(original_item_content))

    current_datetime = "current datetime"
    fake_geometry, fake_bbox = any_geometry_and_bbox()
    item = create_item(
        str(DATA_DIR / "empty.tiff"),
        "",
        "",
        "abc123",
        any_gdal_processing_package(),
        current_datetime,
        fake_geometry,
        fake_bbox,
        odr_url=tmp_path.as_posix(),
    )

    with subtests.test(msg="assets.visual.created"):
        assert item.stac["assets"]["visual"]["created"] == created_datetime

    with subtests.test(msg="assets.visual.updated"):
        assert item.stac["assets"]["visual"]["updated"] == current_datetime


def test_create_item_processing_software_from_processing_package() -> None:
    """`create_item` records what the processing package returns, with the commit URL from `GIT_HASH`."""
    fake_geometry, fake_bbox = any_geometry_and_bbox()
    with patch.dict(environ, {"GIT_HASH": "any Git hash"}):
        item = create_item(
            str(DATA_DIR / "empty.tiff"),
            "",
            "",
            "abc123",
            any_gdal_processing_package("any GDAL version"),
            any_epoch_datetime_string(),
            fake_geometry,
            fake_bbox,
        )

    assert item.stac["properties"]["processing:software"] == {
        "gdal": "any GDAL version",
        "geoprocessor-raster": "any raster version",
        "linz/geoprocessor": "https://github.com/linz/geoprocessor/commit/any Git hash",
    }


def test_create_item_processing_version_from_git_version() -> None:
    fake_geometry, fake_bbox = any_geometry_and_bbox()
    with patch.dict(environ, {"GIT_VERSION": "any Git version"}):
        item = create_item(
            str(DATA_DIR / "empty.tiff"),
            "",
            "",
            "abc123",
            any_gdal_processing_package(),
            any_epoch_datetime_string(),
            fake_geometry,
            fake_bbox,
        )

    assert item.stac["properties"]["processing:version"] == "any Git version"


def test_create_item_processing_version_without_git_version() -> None:
    fake_geometry, fake_bbox = any_geometry_and_bbox()
    with patch.dict(environ):
        environ.pop("GIT_VERSION", None)
        item = create_item(
            str(DATA_DIR / "empty.tiff"),
            "",
            "",
            "abc123",
            any_gdal_processing_package(),
            any_epoch_datetime_string(),
            fake_geometry,
            fake_bbox,
        )

    assert item.stac["properties"]["processing:version"] == "GIT_VERSION not specified"
