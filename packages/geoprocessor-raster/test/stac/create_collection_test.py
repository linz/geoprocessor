import json
from datetime import timedelta
from pathlib import Path
from typing import Any

from geoprocessor_common.datetimes import format_rfc_3339_datetime_string
from geoprocessor_raster.stac.collection import ImageryCollection
from geoprocessor_raster.stac.collection_settings import RasterCollectionSettings
from geoprocessor_raster.stac.constants import BASEMAPS_API_KEY
from geoprocessor_raster.stac.create_collection import create_collection
from geoprocessor_raster.testing.helpers import any_epoch_datetime, any_epoch_datetime_string
from geoprocessor_stac.base_collection import merge_items_for_resupply
from geoprocessor_stac.util.STAC_VERSION import STAC_VERSION
from geoprocessor_stac.util.stac_extensions import StacExtensions
from pytest_subtests import SubTests


def test_create_collection(fake_collection_settings: RasterCollectionSettings, subtests: SubTests) -> None:
    current_datetime = any_epoch_datetime_string()
    fake_item = {
        "type": "Feature",
        "id": "fake_item",
        "properties": {"start_datetime": "2024-09-02T12:00:00Z", "end_datetime": "2024-09-02T12:00:00Z"},
        "links": [{"href": "./fake_item.json", "rel": "self", "type": "application/geo+json"}],
        "bbox": [174.5656855, -41.1625951, 174.8593132, -40.8342068],
    }

    collection = create_collection(
        collection_settings=fake_collection_settings,
        current_datetime=current_datetime,
        stac_items=[fake_item],
        item_polygons=[],
        uri="test",
    )

    with subtests.test("collection ID"):
        assert collection.stac["id"] == fake_collection_settings.collection_id

    with subtests.test("created datetime"):
        assert collection.stac["created"] == current_datetime

    with subtests.test("updated datetime"):
        assert collection.stac["updated"] == current_datetime


def test_create_collection_no_basemaps_links_for_excluded_category(
    fake_collection_settings: RasterCollectionSettings, subtests: SubTests
) -> None:
    fake_collection_settings.category = "near-infrared-aerial-photos"
    current_datetime = any_epoch_datetime_string()
    fake_item = {
        "type": "Feature",
        "id": "fake_item",
        "properties": {"start_datetime": "2024-09-02T12:00:00Z", "end_datetime": "2024-09-02T12:00:00Z"},
        "links": [{"href": "./fake_item.json", "rel": "self", "type": "application/geo+json"}],
        "bbox": [174.5656855, -41.1625951, 174.8593132, -40.8342068],
    }

    collection = create_collection(
        collection_settings=fake_collection_settings,
        current_datetime=current_datetime,
        stac_items=[fake_item],
        item_polygons=[],
        uri="test",
    )
    with subtests.test("no basemaps links"):
        basemaps_links = [link for link in collection.stac["links"] if ImageryCollection.is_basemaps_link(link)]
        assert len(basemaps_links) == 0

    with subtests.test("no web-map-links extension"):
        assert StacExtensions.web_map_links.value not in collection.stac.get("stac_extensions", [])


def test_create_collection_adds_basemaps_links(fake_collection_settings: RasterCollectionSettings) -> None:
    fake_collection_settings.linz_slug = "christchurch_2025_0.075m"
    fake_item = {
        "type": "Feature",
        "id": "fake_item",
        "properties": {"start_datetime": "2024-09-02T12:00:00Z", "end_datetime": "2024-09-02T12:00:00Z"},
        "links": [{"href": "./fake_item.json", "rel": "self", "type": "application/geo+json"}],
        "bbox": [174.5656855, -41.1625951, 174.8593132, -40.8342068],
    }

    collection = create_collection(
        collection_settings=fake_collection_settings,
        current_datetime=any_epoch_datetime_string(),
        stac_items=[fake_item],
        item_polygons=[],
        uri="test",
    )

    basemaps_links = [link for link in collection.stac["links"] if ImageryCollection.is_basemaps_link(link)]
    assert basemaps_links == [
        {
            "rel": "related",
            "href": "https://basemaps.linz.govt.nz/v1/link/christchurch-2025-0.075m",
            "type": "text/html",
            "title": "View in LINZ Basemaps",
        },
        {
            "rel": "xyz",
            "href": "https://basemaps.linz.govt.nz/v1/tiles/christchurch-2025-0.075m/WebMercatorQuad/{z}/{x}/{y}.webp"
            f"?api={BASEMAPS_API_KEY}",
            "type": "image/webp",
            "title": "Basemaps XYZ (WebMercatorQuad)",
        },
        {
            "rel": "wmts",
            "type": "application/xml",
            "href": "https://basemaps.linz.govt.nz/v1/tiles/christchurch-2025-0.075m/WebMercatorQuad/WMTSCapabilities.xml"
            f"?api={BASEMAPS_API_KEY}",
            "wmts:layer": "christchurch-2025-0.075m",
            "wmts:encoding": "rest",
            "title": "Basemaps WMTS (WebMercatorQuad)",
        },
        {
            "rel": "wmts",
            "type": "application/xml",
            "href": "https://basemaps.linz.govt.nz/v1/tiles/christchurch-2025-0.075m/NZTM2000Quad/WMTSCapabilities.xml"
            f"?api={BASEMAPS_API_KEY}",
            "wmts:layer": "christchurch-2025-0.075m",
            "wmts:encoding": "rest",
            "title": "Basemaps WMTS (NZTM2000Quad)",
        },
    ]


def test_create_collection_resupply(
    fake_collection_settings: RasterCollectionSettings,
    subtests: SubTests,
    tmp_path: Path,
) -> None:
    created_datetime = any_epoch_datetime()
    created_datetime_string = format_rfc_3339_datetime_string(created_datetime)
    existing_collection_content = {
        "type": "Collection",
        "stac_version": STAC_VERSION,
        "id": fake_collection_settings.collection_id,
        "linz:slug": fake_collection_settings.linz_slug,
        "created": created_datetime_string,
        "updated": created_datetime_string,
        "links": [
            {
                "rel": "root",
                "href": "https://somewhere.s3.ap-southeast-2.amazonaws.com/catalog.json",
                "type": "application/json",
            },
            {"rel": "self", "href": "./collection.json", "type": "application/json"},
        ],
    }
    existing_collection_path = tmp_path / "collection.json"
    existing_collection_path.write_text(json.dumps(existing_collection_content))

    updated_datetime_string = format_rfc_3339_datetime_string(created_datetime + timedelta(days=1))

    fake_item = {
        "type": "Feature",
        "id": "fake_item",
        "properties": {"start_datetime": "2024-09-02T12:00:00Z", "end_datetime": "2024-09-02T12:00:00Z"},
        "links": [{"href": "./fake_item.json", "rel": "self", "type": "application/geo+json"}],
        "bbox": [174.5656855, -41.1625951, 174.8593132, -40.8342068],
    }

    collection = create_collection(
        collection_settings=fake_collection_settings,
        current_datetime=updated_datetime_string,
        stac_items=[fake_item],
        item_polygons=[],
        uri="test",
        odr_url=tmp_path.as_posix(),
    )

    with subtests.test("created datetime"):
        assert collection.stac["created"] == existing_collection_content["created"]

    with subtests.test("updated datetime"):
        assert collection.stac["updated"] == updated_datetime_string


def test_create_collection_resupply_add_items(
    fake_collection_settings: RasterCollectionSettings,
    subtests: SubTests,
    tmp_path: Path,
) -> None:
    created_datetime_string = any_epoch_datetime_string()

    existing_item_path = tmp_path / "item_a.json"
    existing_item = {
        "type": "Feature",
        "id": "item_a",
        "links": [
            {"href": "./item_a.json", "rel": "self", "type": "application/geo+json"},
            {"href": "./collection.json", "rel": "collection", "type": "application/json"},
            {"href": "./collection.json", "rel": "parent", "type": "application/json"},
        ],
        "properties": {"start_datetime": "2024-09-02T12:00:00Z", "end_datetime": "2024-09-02T12:00:00Z"},
        "bbox": [171.8256487, -34.3559317, 172.090076, -34.0291036],
    }
    existing_item_path.write_text(json.dumps(existing_item))
    existing_item_link = {
        "rel": "item",
        "href": "./item_a.json",
        "type": "application/geo+json",
        "file:checksum": "122089598255c76fa1304eb9bfeba4ff6008f183c3c8ca9a31129b934fa8339d8f6b",
    }

    existing_collection_content = {
        "type": "Collection",
        "stac_version": STAC_VERSION,
        "id": fake_collection_settings.collection_id,
        "linz:slug": fake_collection_settings.linz_slug,
        "links": [
            {
                "rel": "root",
                "href": "https://nz-imagery.s3.ap-southeast-2.amazonaws.com/catalog.json",
                "type": "application/json",
            },
            {"rel": "self", "href": "./collection.json", "type": "application/json"},
            existing_item_link,
        ],
        "created": created_datetime_string,
        "updated": created_datetime_string,
    }
    existing_collection_path = tmp_path / "collection.json"
    existing_collection_path.write_text(json.dumps(existing_collection_content))

    item_to_add = {
        "type": "Feature",
        "id": "item_b",
        "links": [
            {"href": "./item_b.json", "rel": "self", "type": "application/geo+json"},
            {"href": "./collection.json", "rel": "collection", "type": "application/json"},
            {"href": "./collection.json", "rel": "parent", "type": "application/json"},
        ],
        "properties": {"start_datetime": "2024-09-02T12:00:00Z", "end_datetime": "2024-09-02T12:00:00Z"},
        "bbox": [171.8256487, -34.3559317, 172.090076, -34.0291036],
    }

    item_to_add_link = {
        "rel": "item",
        "href": "./item_b.json",
        "type": "application/geo+json",
        "file:checksum": "12203040c94dda3807c4430b312e9b400604188a639f22cc8067136084662fc2618d",
    }

    updated_datetime_string = any_epoch_datetime_string()

    collection = create_collection(
        collection_settings=fake_collection_settings,
        current_datetime=updated_datetime_string,
        stac_items=[item_to_add],
        item_polygons=[],
        uri="test",
        odr_url=tmp_path.as_posix(),
    )

    with subtests.test("created datetime"):
        assert collection.stac["created"] == existing_collection_content["created"]

    with subtests.test("updated datetime"):
        assert collection.stac["updated"] == updated_datetime_string

    with subtests.test("links"):
        assert item_to_add_link in collection.stac["links"]
        assert existing_item_link in collection.stac["links"]


def test_create_collection_resupply_delete_existing_items(
    fake_collection_settings: RasterCollectionSettings,
    subtests: SubTests,
    tmp_path: Path,
) -> None:
    created_datetime_string = any_epoch_datetime_string()
    fake_collection_settings.delete_existing_items = True
    existing_item_path = tmp_path / "item_a.json"
    existing_item = {
        "type": "Feature",
        "id": "item_a",
        "links": [
            {"href": "./item_a.json", "rel": "self", "type": "application/geo+json"},
            {"href": "./collection.json", "rel": "collection", "type": "application/json"},
            {"href": "./collection.json", "rel": "parent", "type": "application/json"},
        ],
        "properties": {"start_datetime": "2024-09-02T12:00:00Z", "end_datetime": "2024-09-02T12:00:00Z"},
        "bbox": [171.8256487, -34.3559317, 172.090076, -34.0291036],
    }
    existing_item_path.write_text(json.dumps(existing_item))
    existing_item_link = {
        "rel": "item",
        "href": "./item_a.json",
        "type": "application/geo+json",
        "file:checksum": "122089598255c76fa1304eb9bfeba4ff6008f183c3c8ca9a31129b934fa8339d8f6b",
    }

    existing_collection_content = {
        "type": "Collection",
        "stac_version": STAC_VERSION,
        "id": fake_collection_settings.collection_id,
        "linz:slug": fake_collection_settings.linz_slug,
        "links": [
            {
                "rel": "root",
                "href": "https://nz-imagery.s3.ap-southeast-2.amazonaws.com/catalog.json",
                "type": "application/json",
            },
            {"rel": "self", "href": "./collection.json", "type": "application/json"},
            existing_item_link,
        ],
        "created": created_datetime_string,
        "updated": created_datetime_string,
    }
    existing_collection_path = tmp_path / "collection.json"
    existing_collection_path.write_text(json.dumps(existing_collection_content))

    item_to_add = {
        "type": "Feature",
        "id": "item_b",
        "links": [
            {"href": "./item_b.json", "rel": "self", "type": "application/geo+json"},
            {"href": "./collection.json", "rel": "collection", "type": "application/json"},
            {"href": "./collection.json", "rel": "parent", "type": "application/json"},
        ],
        "properties": {"start_datetime": "2024-09-02T12:00:00Z", "end_datetime": "2024-09-02T12:00:00Z"},
        "bbox": [171.8256487, -34.3559317, 172.090076, -34.0291036],
    }

    item_to_add_link = {
        "rel": "item",
        "href": "./item_b.json",
        "type": "application/geo+json",
        "file:checksum": "12203040c94dda3807c4430b312e9b400604188a639f22cc8067136084662fc2618d",
    }

    updated_datetime_string = any_epoch_datetime_string()

    collection = create_collection(
        collection_settings=fake_collection_settings,
        current_datetime=updated_datetime_string,
        stac_items=[item_to_add],
        item_polygons=[],
        uri="test",
        odr_url=tmp_path.as_posix(),
    )

    with subtests.test("created datetime"):
        assert collection.stac["created"] == existing_collection_content["created"]

    with subtests.test("updated datetime"):
        assert collection.stac["updated"] == updated_datetime_string

    with subtests.test("links"):
        assert item_to_add_link in collection.stac["links"]
        assert existing_item_link not in collection.stac["links"]

    with subtests.test("basemaps links"):
        basemaps_links = [link for link in collection.stac["links"] if ImageryCollection.is_basemaps_link(link)]
        assert len(basemaps_links) == 4


def test_create_collection_resupply_keep_desc_title(
    fake_collection_settings: RasterCollectionSettings,
    tmp_path: Path,
) -> None:
    created_datetime = any_epoch_datetime()
    created_datetime_string = format_rfc_3339_datetime_string(created_datetime)
    existing_collection_content = {
        "type": "Collection",
        "stac_version": STAC_VERSION,
        "id": fake_collection_settings.collection_id,
        "description": "existing description",
        "title": "existing title",
        "linz:slug": fake_collection_settings.linz_slug,
        "created": created_datetime_string,
        "updated": created_datetime_string,
        "links": [
            {
                "rel": "root",
                "href": "https://somewhere.s3.ap-southeast-2.amazonaws.com/catalog.json",
                "type": "application/json",
            },
            {"rel": "self", "href": "./collection.json", "type": "application/json"},
        ],
    }
    existing_collection_path = tmp_path / "collection.json"
    existing_collection_path.write_text(json.dumps(existing_collection_content))

    updated_datetime_string = format_rfc_3339_datetime_string(created_datetime + timedelta(days=1))

    fake_item = {
        "type": "Feature",
        "id": "fake_item",
        "properties": {"start_datetime": "2024-09-02T12:00:00Z", "end_datetime": "2024-09-02T12:00:00Z"},
        "links": [{"href": "./fake_item.json", "rel": "self", "type": "application/geo+json"}],
        "bbox": [174.5656855, -41.1625951, 174.8593132, -40.8342068],
    }

    fake_collection_settings.keep_description = True
    fake_collection_settings.keep_title = True
    collection = create_collection(
        collection_settings=fake_collection_settings,
        current_datetime=updated_datetime_string,
        stac_items=[fake_item],
        item_polygons=[],
        uri="test",
        odr_url=tmp_path.as_posix(),
    )

    assert collection.stac["description"] == existing_collection_content["description"]
    assert collection.stac["title"] == existing_collection_content["title"]


def test_create_collection_new_keep_desc_title(fake_collection_settings: RasterCollectionSettings) -> None:
    current_datetime = any_epoch_datetime_string()
    fake_item = {
        "type": "Feature",
        "id": "fake_item",
        "properties": {"start_datetime": "2024-09-02T12:00:00Z", "end_datetime": "2024-09-02T12:00:00Z"},
        "links": [{"href": "./fake_item.json", "rel": "self", "type": "application/geo+json"}],
        "bbox": [174.5656855, -41.1625951, 174.8593132, -40.8342068],
    }
    fake_collection_settings.keep_description = True
    fake_collection_settings.keep_title = True
    # create_collection without ODR URL
    collection = create_collection(
        collection_settings=fake_collection_settings,
        current_datetime=current_datetime,
        stac_items=[fake_item],
        item_polygons=[],
        uri="test",
    )

    assert collection.stac["description"]
    assert collection.stac["title"]


def test_merge_items_for_resupply(subtests: SubTests) -> None:
    published_items = [
        {"type": "Feature", "id": "item_a"},
        {"type": "Feature", "id": "item_b"},
        {"type": "Feature", "id": "item_c"},
    ]
    supplied_items: list[dict[str, Any]] = [
        {"type": "Feature", "id": "item_d"},
        {
            "type": "Feature",
            "id": "item_b",
            "properties": {"start_datetime": "2024-09-02T12:00:00Z", "end_datetime": "2024-09-02T12:00:00Z"},
        },
    ]

    merged_items = merge_items_for_resupply(published_items, supplied_items)

    with subtests.test("merged items"):
        assert merged_items == [
            {"type": "Feature", "id": "item_d"},
            {
                "type": "Feature",
                "id": "item_b",
                "properties": {"start_datetime": "2024-09-02T12:00:00Z", "end_datetime": "2024-09-02T12:00:00Z"},
            },
            {"type": "Feature", "id": "item_a"},
            {"type": "Feature", "id": "item_c"},
        ]
