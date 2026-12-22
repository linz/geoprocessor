import json
from os import environ
from pathlib import Path
from typing import Any
from unittest.mock import patch

from data_dir import DATA_DIR
from geoprocessor_common.files.files_helper import get_file_name_from_path
from geoprocessor_common.geometry import GeojsonPolygon
from geoprocessor_raster.stac.collection import ImageryCollection
from geoprocessor_raster.stac.collection_settings import RasterCollectionSettings
from geoprocessor_raster.stac.item import ImageryItem
from geoprocessor_raster.testing.generators import any_stac_asset, any_stac_processing
from geoprocessor_raster.testing.helpers import any_epoch_datetime_string
from geoprocessor_stac.link import Relation
from geoprocessor_stac.util.media_type import StacMediaType
from pytest_subtests import SubTests


def test_imagery_stac_item(subtests: SubTests) -> None:
    # mock functions that interact with files
    geometry: GeojsonPolygon = {
        "type": "Polygon",
        "coordinates": [[[1799667.5, 5815977.0], [1800422.5, 5815977.0], [1800422.5, 5814986.0], [1799667.5, 5814986.0]]],
    }
    bbox = (1799667.5, 5814986.0, 1800422.5, 5815977.0)

    path = str(DATA_DIR / "empty.tiff")
    id_ = get_file_name_from_path(path)
    start_datetime = "2021-01-27T00:00:00Z"
    end_datetime = "2021-01-29T00:00:00Z"

    git_hash = "any Git hash"
    git_version = "any Git version string"
    asset = any_stac_asset()
    stac_processing = any_stac_processing()
    with patch.dict(environ, {"GIT_HASH": git_hash, "GIT_VERSION": git_version}):
        item = ImageryItem(id_, asset, stac_processing)
    item.update_spatial(geometry, bbox)
    item.update_datetime(start_datetime, end_datetime)

    # checks
    with subtests.test():
        assert item.stac == {
            "assets": {
                "visual": {**asset, "type": "image/tiff; application=geotiff; profile=cloud-optimized"},
            },
            "bbox": bbox,
            "geometry": geometry,
            "id": id_,
            "links": [
                {
                    "href": "./empty.json",
                    "rel": Relation.SELF,
                    "type": StacMediaType.GEOJSON,
                },
            ],
            "properties": {
                "created": asset["created"],
                "datetime": None,
                "end_datetime": end_datetime,
                "start_datetime": start_datetime,
                "updated": asset["updated"],
                **stac_processing,
            },
            "stac_extensions": [
                "https://stac-extensions.github.io/file/v2.0.0/schema.json",
                "https://stac-extensions.github.io/processing/v1.2.0/schema.json",
            ],
            "stac_version": "1.0.0",
            "type": "Feature",
        }


def test_create_item_from_file(tmp_path: Path, fake_imagery_item_stac: dict[str, Any]) -> None:
    temp_file = tmp_path / "existing_item.json"
    temp_file.write_text(json.dumps(fake_imagery_item_stac))
    imagery_item = ImageryItem.from_file(str(temp_file))

    assert imagery_item.stac == fake_imagery_item_stac


def test_update_item_checksum(subtests: SubTests, tmp_path: Path, fake_imagery_item_stac: dict[str, Any]) -> None:
    temp_file = tmp_path / "existing_item.json"
    temp_file.write_text(json.dumps(fake_imagery_item_stac))

    existing_checksum = fake_imagery_item_stac["assets"]["visual"]["file:checksum"]

    new_stac_processing = any_stac_processing()
    new_updated_date = new_stac_processing["processing:datetime"]
    new_stac_properties = fake_imagery_item_stac["properties"].copy()
    new_stac_properties.update(new_stac_processing)
    new_checksum = "my_new_checksum"

    imagery_item = ImageryItem.from_file(str(temp_file))

    imagery_item.update_checksum_related_metadata(existing_checksum, new_stac_processing)
    with subtests.test(msg="item.stac should not change when checksum did not change"):
        assert imagery_item.stac == fake_imagery_item_stac

    with subtests.test(msg="item.stac checksum changes to newly supplied checksum"):
        imagery_item.update_checksum_related_metadata(new_checksum, new_stac_processing)
        assert imagery_item.stac["assets"]["visual"]["file:checksum"] == new_checksum

        assert imagery_item.stac["assets"]["visual"]["updated"] == new_updated_date
        assert imagery_item.stac["properties"]["updated"] == new_updated_date

        assert imagery_item.stac["properties"] == new_stac_properties


def test_update_item_processing_extension(
    subtests: SubTests,
    tmp_path: Path,
    fake_imagery_item_stac: dict[str, Any],
) -> None:
    processing_extension = "https://stac-extensions.github.io/processing/v1.2.0/schema.json"
    file_extension = "https://stac-extensions.github.io/file/v2.0.0/schema.json"

    temp_file = tmp_path / "existing_item.json"
    temp_file.write_text(json.dumps(fake_imagery_item_stac))

    new_stac_processing = any_stac_processing()
    new_checksum = "my_new_checksum"
    new_updated_date = new_stac_processing["processing:datetime"]

    with subtests.test(msg="processing extension is not duplicated"):
        item = ImageryItem.from_file(str(temp_file))
        item.update_checksum_related_metadata(new_checksum, new_stac_processing)

        assert item.stac["stac_extensions"] == [
            file_extension,
            processing_extension,
        ]

    with subtests.test(msg="processing extension is added to existing extensions"):
        item = ImageryItem.from_file(str(temp_file))
        item.stac["stac_extensions"].remove(processing_extension)

        item.update_checksum_related_metadata(new_checksum, new_stac_processing)

        assert item.stac["stac_extensions"] == [
            file_extension,
            processing_extension,
        ]

    with subtests.test(msg="processing extension is added when checksum is unchanged"):
        item = ImageryItem.from_file(str(temp_file))
        item.stac["stac_extensions"].remove(processing_extension)

        existing_checksum = item.stac["assets"]["visual"]["file:checksum"]

        item.update_checksum_related_metadata(existing_checksum, new_stac_processing)

        assert item.stac["stac_extensions"] == [
            file_extension,
            processing_extension,
        ]

    with subtests.test(msg="processing extension is not added when processing fields are missing"):
        item = ImageryItem.from_file(str(temp_file))
        existing_checksum = item.stac["assets"]["visual"]["file:checksum"]

        item.stac["properties"].pop("processing:datetime", None)
        item.stac["properties"].pop("processing:software", None)
        item.stac["properties"].pop("processing:version", None)
        item.stac["stac_extensions"].remove(processing_extension)

        item.update_checksum_related_metadata(existing_checksum, new_stac_processing)

        assert item.stac["stac_extensions"] == [file_extension]

    with subtests.test(msg="item updated datetime changes when processing extension is added"):
        item = ImageryItem.from_file(str(temp_file))
        item.stac["stac_extensions"].remove(processing_extension)

        existing_checksum = item.stac["assets"]["visual"]["file:checksum"]
        existing_asset_updated = item.stac["assets"]["visual"]["updated"]

        item.update_checksum_related_metadata(existing_checksum, new_stac_processing)

        assert item.stac["properties"]["updated"] == new_updated_date
        assert item.stac["assets"]["visual"]["updated"] == existing_asset_updated


# pylint: disable=duplicate-code
def test_imagery_add_collection(fake_collection_settings: RasterCollectionSettings, subtests: SubTests) -> None:

    collection = ImageryCollection(
        context=fake_collection_settings,
        created_datetime=any_epoch_datetime_string(),
        updated_datetime=any_epoch_datetime_string(),
    )

    path = str(DATA_DIR / "empty.tiff")
    id_ = get_file_name_from_path(path)
    item = ImageryItem(id_, any_stac_asset(), any_stac_processing())

    item.add_collection(collection.stac["id"])

    with subtests.test():
        assert item.stac["collection"] == fake_collection_settings.collection_id

    with subtests.test():
        assert {"rel": "collection", "href": "./collection.json", "type": "application/json"} in item.stac["links"]

    with subtests.test():
        assert {"rel": "parent", "href": "./collection.json", "type": "application/json"} in item.stac["links"]
