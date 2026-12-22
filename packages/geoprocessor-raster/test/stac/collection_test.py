import json
import os
import tempfile
from decimal import Decimal
from pathlib import Path
from shutil import rmtree
from tempfile import mkdtemp
from typing import Literal

import shapely.geometry
from geoprocessor_common.data_type import DataType
from geoprocessor_common.files.files_helper import ContentType
from geoprocessor_common.files.fs import read, write
from geoprocessor_common.geometry import GeojsonPolygon
from geoprocessor_raster.stac.collection import WARN_NO_PUBLISHED_CAPTURE_AREA, ImageryCollection
from geoprocessor_raster.stac.collection_settings import RasterCollectionSettings
from geoprocessor_raster.stac.constants import BASEMAPS_API_KEY
from geoprocessor_raster.stac.item import ImageryItem, STACAsset
from geoprocessor_raster.stac.title_description import make_description, make_title
from geoprocessor_raster.testing.generators import any_stac_processing
from geoprocessor_raster.testing.helpers import any_epoch_datetime_string, fake_linz_slug
from geoprocessor_stac.link import LinkDict
from geoprocessor_stac.provider import ProviderRole
from geoprocessor_stac.util.STAC_VERSION import STAC_VERSION
from geoprocessor_stac.util.stac_extensions import StacExtensions
from pytest import CaptureFixture
from pytest_subtests import SubTests


def test_metadata_initialised(fake_collection_settings: RasterCollectionSettings, subtests: SubTests) -> None:
    fake_collection_settings.event_name = "Cyclone Gabrielle"
    fake_collection_settings.geographic_description = "Hawke's Bay Cyclone Gabrielle"
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())

    with subtests.test():
        assert collection.stac["id"]

    with subtests.test():
        assert collection.stac["linz:region"] == "hawkes-bay"

    with subtests.test():
        assert collection.stac["linz:geographic_description"] == "Hawke's Bay Cyclone Gabrielle"

    with subtests.test():
        assert collection.stac["linz:event_name"] == "Cyclone Gabrielle"

    with subtests.test():
        assert collection.stac["linz:lifecycle"] == "completed"

    with subtests.test():
        assert collection.stac["linz:geospatial_category"] == "rural-aerial-photos"

    with subtests.test():
        assert collection.stac["linz:security_classification"] == "unclassified"

    with subtests.test():
        assert collection.stac["gsd"] == 0.3


def test_set_gsd(
    fake_collection_settings: RasterCollectionSettings,
) -> None:
    fake_collection_settings.gsd = Decimal("123.456")
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    assert collection.stac["gsd"] == 123.456


def test_id_parsed_on_init(fake_collection_settings: RasterCollectionSettings) -> None:
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    assert collection.stac["id"] == fake_collection_settings.collection_id


def test_bbox_updated_from_none(fake_collection_settings: RasterCollectionSettings) -> None:
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    bbox = [1799667.5, 5814986.0, 1800422.5, 5815977.0]
    collection.update_spatial_extent(bbox)
    assert collection.stac["extent"]["spatial"]["bbox"] == [bbox]


def test_bbox_updated_from_existing(fake_collection_settings: RasterCollectionSettings) -> None:
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    # init bbox
    bbox = [174.889641, -41.217532, 174.902344, -41.203521]
    collection.update_spatial_extent(bbox)
    # update bbox
    bbox = [174.917643, -41.211157, 174.922965, -41.205490]
    collection.update_spatial_extent(bbox)

    assert collection.stac["extent"]["spatial"]["bbox"] == [[174.889641, -41.217532, 174.922965, -41.203521]]


def test_interval_updated_from_none(fake_collection_settings: RasterCollectionSettings) -> None:
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    start_datetime = "2021-01-27T00:00:00Z"
    end_datetime = "2021-01-27T00:00:00Z"
    collection.update_temporal_extent(start_datetime, end_datetime)
    assert collection.stac["extent"]["temporal"]["interval"] == [[start_datetime, end_datetime]]


def test_interval_updated_from_existing(fake_collection_settings: RasterCollectionSettings) -> None:
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    # init interval
    start_datetime = "2021-01-27T00:00:00Z"
    end_datetime = "2021-01-27T00:00:00Z"
    collection.update_temporal_extent(start_datetime, end_datetime)
    # update interval
    start_datetime = "2021-02-01T00:00:00Z"
    end_datetime = "2021-02-20T00:00:00Z"
    collection.update_temporal_extent(start_datetime, end_datetime)

    assert collection.stac["extent"]["temporal"]["interval"] == [["2021-01-27T00:00:00Z", "2021-02-20T00:00:00Z"]]


def test_add_item(fake_collection_settings: RasterCollectionSettings, subtests: SubTests) -> None:
    now_string = any_epoch_datetime_string()
    collection = ImageryCollection(fake_collection_settings, now_string, now_string)
    asset_datetimes = {
        "created": any_epoch_datetime_string(),
        "updated": any_epoch_datetime_string(),
    }
    item = ImageryItem(
        "BR34_5000_0304",
        STACAsset(
            **{
                "href": "any href",
                "file:checksum": "any checksum",
                "created": asset_datetimes["created"],
                "updated": asset_datetimes["updated"],
            }
        ),
        any_stac_processing(),
    )
    geometry: GeojsonPolygon = {
        "type": "Polygon",
        "coordinates": [[[1799667.5, 5815977.0], [1800422.5, 5815977.0], [1800422.5, 5814986.0], [1799667.5, 5814986.0]]],
    }
    bbox = (1799667.5, 5814986.0, 1800422.5, 5815977.0)
    start_datetime = "2021-01-27T00:00:00Z"
    end_datetime = "2021-01-27T00:00:00Z"
    item.update_spatial(geometry, bbox)
    item.update_datetime(start_datetime, end_datetime)

    collection.add_item(item.stac)

    links = collection.stac["links"].copy()

    with subtests.test(msg="File checksum heuristic"):
        # The checksum changes based on the contents
        assert links[1].pop("file:checksum").startswith("1220")

    with subtests.test(msg="Main links content"):
        assert [
            {"href": "./collection.json", "rel": "self", "type": "application/json"},
            {"rel": "item", "href": "./BR34_5000_0304.json", "type": "application/geo+json"},
        ] == links

    with subtests.test():
        assert collection.stac["extent"]["temporal"]["interval"] == [[start_datetime, end_datetime]]

    with subtests.test():
        assert collection.stac["extent"]["spatial"]["bbox"] == [bbox]

    property_names: list[Literal["created", "updated"]] = ["created", "updated"]
    for property_name in property_names:
        with subtests.test(msg=f"collection {property_name}"):
            assert collection.stac[property_name] == now_string

        with subtests.test(msg=f"item properties.{property_name}"):
            assert item.stac["properties"][property_name] == asset_datetimes[property_name]

        with subtests.test(msg=f"item assets.visual.{property_name}"):
            assert item.stac["assets"]["visual"][property_name] == asset_datetimes[property_name]


def test_write_collection(fake_collection_settings: RasterCollectionSettings) -> None:
    target = mkdtemp()
    collectionObj = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    collection_target = os.path.join(target, "collection.json")
    collectionObj.write_to(collection_target)
    collection = json.loads(read(collection_target))
    rmtree(target)

    assert collection["title"] == collectionObj.stac["title"]
    assert collection["gsd"] == collectionObj.stac["gsd"]


def test_write_collection_special_chars(fake_collection_settings: RasterCollectionSettings) -> None:
    target = mkdtemp()
    title = "Manawatū-Whanganui"
    collectionObj = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    collectionObj.stac["title"] = title
    collection_target = os.path.join(target, "collection.json")
    collectionObj.write_to(collection_target)
    collection = json.loads(read(collection_target))
    rmtree(target)

    assert collection["title"] == title


def test_capture_area_added(fake_collection_settings: RasterCollectionSettings, subtests: SubTests) -> None:
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    file_name = "capture-area.geojson"

    polygons = []
    polygons.append(
        shapely.geometry.shape(
            {
                "type": "MultiPolygon",
                "coordinates": [
                    [
                        [
                            [178.259659571653, -38.40831927359251],
                            [178.26012930415902, -38.41478071250544],
                            [178.26560430668172, -38.41453416326152],
                            [178.26513409076952, -38.40807278109057],
                            [178.259659571653, -38.40831927359251],
                        ]
                    ]
                ],
            }
        )
    )
    polygons.append(
        shapely.geometry.shape(
            {
                "type": "MultiPolygon",
                "coordinates": [
                    [
                        [
                            [178.25418498567294, -38.40856551170436],
                            [178.25465423474975, -38.41502700730107],
                            [178.26012930415902, -38.41478071250544],
                            [178.259659571653, -38.40831927359251],
                            [178.25418498567294, -38.40856551170436],
                        ]
                    ]
                ],
            }
        )
    )
    with tempfile.TemporaryDirectory() as tmp_path:
        artifact_path = os.path.join(tmp_path, "tmp")
        capture_area_description = "test description"
        collection.add_capture_area(polygons, tmp_path, capture_area_description, artifact_path)
        file_target = os.path.join(tmp_path, file_name)
        file_artifact = os.path.join(artifact_path, file_name)
        with subtests.test():
            assert os.path.isfile(file_target)

        with subtests.test():
            assert os.path.isfile(file_artifact)

    with subtests.test():
        assert collection.stac["assets"]["capture_area"]["href"] == f"./{file_name}"

    with subtests.test():
        assert collection.stac["assets"]["capture_area"]["title"] == "Capture area"

    with subtests.test():
        assert collection.stac["assets"]["capture_area"]["description"] == capture_area_description

    with subtests.test():
        assert collection.stac["assets"]["capture_area"]["type"] == "application/geo+json"

    with subtests.test():
        assert collection.stac["assets"]["capture_area"]["roles"] == ["metadata"]

    with subtests.test():
        assert StacExtensions.file.value in collection.stac["stac_extensions"]

    with subtests.test():
        assert "file:checksum" in collection.stac["assets"]["capture_area"]

    with subtests.test():
        assert (
            collection.stac["assets"]["capture_area"]["file:checksum"]
            == "122024fd55ea5f9812e80748ee78055893ad7bddbe2b5101dec1cc1b949edc295f51"
        )

    with subtests.test():
        assert "file:size" in collection.stac["assets"]["capture_area"]

    with subtests.test():
        assert collection.stac["assets"]["capture_area"]["file:size"] == 239


def test_supplied_capture_area_with_existing_capture_area(fake_collection_settings: RasterCollectionSettings) -> None:
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    collection.capture_area = {
        "geometry": {
            "type": "Polygon",
            "coordinates": [
                [
                    [175.33070754, -38.23087459],
                    [175.34114274, -38.55504694],
                    [175.61631903, -38.54921714],
                    [175.60466049, -38.22511173],
                    [175.33070754, -38.23087459],
                ]
            ],
        },
        "type": "Feature",
        "properties": {},
    }

    polygons = []
    polygons.append(
        shapely.geometry.shape(
            {
                "type": "MultiPolygon",
                "coordinates": [
                    [
                        [
                            [175.0566807, -38.23599854],
                            [175.06589127, -38.56023041],
                            [175.34114274, -38.55504694],
                            [175.33070754, -38.23087459],
                            [175.0566807, -38.23599854],
                        ]
                    ]
                ],
            }
        )
    )
    with tempfile.TemporaryDirectory() as tmp_path:
        artifact_path = os.path.join(tmp_path, "tmp")
        collection.add_capture_area(polygons, tmp_path, "", artifact_path)
        capture_area_file = json.loads(read(f"{tmp_path}/capture-area.geojson"))

    assert capture_area_file["geometry"] == {
        "type": "Polygon",
        "coordinates": [
            [
                [175.33070754, -38.23087459],
                [175.0566807, -38.23599854],
                [175.06589127, -38.56023041],
                [175.34114274, -38.55504694],
                [175.61631903, -38.54921714],
                [175.60466049, -38.22511173],
                [175.33070754, -38.23087459],
            ]
        ],
    }


def test_should_not_add_capture_area(
    fake_collection_settings: RasterCollectionSettings,
    subtests: SubTests,
    capsys: CaptureFixture[str],
) -> None:
    """Verify that if an already published dataset does not have a capture-area
    (older datasets haven't been processed with this feature),
    the capture-area is not created as it may miss existing Item footprints.
    """
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    file_name = "capture-area.geojson"

    polygons = [
        shapely.geometry.shape(
            {
                "type": "MultiPolygon",
                "coordinates": [
                    [
                        [
                            [178.259659571653, -38.40831927359251],
                            [178.26012930415902, -38.41478071250544],
                            [178.26560430668172, -38.41453416326152],
                            [178.26513409076952, -38.40807278109057],
                            [178.259659571653, -38.40831927359251],
                        ]
                    ]
                ],
            }
        )
    ]

    with tempfile.TemporaryDirectory() as tmp_path:
        artifact_path = os.path.join(tmp_path, "tmp")
        collection.published_location = "s3://bucket/dataset/collection.json"
        collection.publish_capture_area = False
        collection.add_capture_area(polygons, tmp_path, "", artifact_path)
        logs = json.loads(capsys.readouterr().out)
        assert WARN_NO_PUBLISHED_CAPTURE_AREA in logs["msg"]
        file_target = os.path.join(tmp_path, file_name)
        file_artifact = os.path.join(artifact_path, file_name)
        with subtests.test():
            assert not os.path.isfile(file_target)

        with subtests.test():
            assert not os.path.isfile(file_artifact)

    with subtests.test():
        assert "capture_area" not in collection.stac.get("assets", {})


def test_event_name_is_present(fake_collection_settings: RasterCollectionSettings) -> None:
    fake_collection_settings.event_name = "Cyclone Gabrielle"
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    assert "Cyclone Gabrielle" == collection.stac["linz:event_name"]


def test_geographic_description_is_present(fake_collection_settings: RasterCollectionSettings) -> None:
    fake_collection_settings.geographic_description = "Hawke's Bay Cyclone Gabrielle"
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    assert "Hawke's Bay Cyclone Gabrielle" == collection.stac["linz:geographic_description"]


def test_linz_slug_is_present(fake_collection_settings: RasterCollectionSettings) -> None:
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    assert fake_collection_settings.linz_slug == collection.stac["linz:slug"]


def _expected_christchurch_basemaps_links() -> list[dict[str, str]]:
    """Real Basemaps links for christchurch_2025_0.075m, checked against the live service."""
    return [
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


def test_basemaps_links_added(fake_collection_settings: RasterCollectionSettings) -> None:
    fake_collection_settings.linz_slug = "christchurch_2025_0.075m"
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    collection.add_basemaps_links()

    basemaps_links = [link for link in collection.stac["links"] if ImageryCollection.is_basemaps_link(link)]

    assert basemaps_links == _expected_christchurch_basemaps_links()


def test_basemaps_links_added_twice(fake_collection_settings: RasterCollectionSettings, subtests: SubTests) -> None:
    fake_collection_settings.linz_slug = "christchurch_2025_0.075m"
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    collection.add_basemaps_links()
    collection.add_basemaps_links()

    links = collection.stac["links"]
    basemaps_links = [link for link in links if ImageryCollection.is_basemaps_link(link)]

    with subtests.test(msg="links not duplicated"):
        assert basemaps_links == _expected_christchurch_basemaps_links()

    with subtests.test(msg="extension added once"):
        assert collection.stac["stac_extensions"].count(StacExtensions.web_map_links.value) == 1

    with subtests.test(msg="other links kept"):
        assert len(links) == 5
        assert any(link["rel"] == "self" for link in links)


def test_basemaps_links_keep_other_related_links(fake_collection_settings: RasterCollectionSettings) -> None:
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    other_link: LinkDict = {"rel": "related", "href": "https://example.com/something", "type": "text/html"}
    collection.stac["links"].append(other_link)

    collection.add_basemaps_links()

    assert other_link in collection.stac["links"]


def test_basemaps_viewer_link_after_root_and_self(fake_collection_settings: RasterCollectionSettings) -> None:
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    collection.stac["links"] = [
        {"rel": "root", "href": "https://nz-imagery.s3.ap-southeast-2.amazonaws.com/catalog.json", "type": "application/json"},
        {"rel": "self", "href": "./collection.json", "type": "application/json"},
        {"rel": "item", "href": "./item_a.json", "type": "application/geo+json"},
        {"rel": "item", "href": "./item_b.json", "type": "application/geo+json"},
    ]

    collection.add_basemaps_links()

    assert [link["rel"] for link in collection.stac["links"]] == [
        "root",
        "self",
        "related",
        "xyz",
        "wmts",
        "wmts",
        "item",
        "item",
    ]


def test_capture_dates_added(fake_collection_settings: RasterCollectionSettings) -> None:
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    with tempfile.TemporaryDirectory() as tmp_path:
        write(os.path.join(tmp_path, "capture-dates.geojson"), b"")
        collection.add_capture_dates(tmp_path)
    assert collection.stac["assets"]["capture_dates"] == {
        "href": "./capture-dates.geojson",
        "title": "Capture dates",
        "description": "Boundaries of individual surveys or flight runs that make up the overall collection with the "
        "data collection dates, data source links and other associated metadata, such as producers and licensors, "
        "where available. Excludes nodata areas in the source data. Geometries are simplified.",
        "type": ContentType.GEOJSON,
        "roles": ["metadata"],
        "file:checksum": "1220e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "file:size": 0,
    }


def test_reset_extent(fake_collection_settings: RasterCollectionSettings) -> None:
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    collection.update_temporal_extent("2021-01-27T00:00:00Z", "2021-01-27T00:00:00Z")
    collection.update_spatial_extent([1799667.5, 5814986.0, 1800422.5, 5815977.0])
    collection.reset_extent()
    assert collection.stac["extent"]["spatial"]["bbox"] is None
    assert collection.stac["extent"]["temporal"]["interval"] is None


def test_get_items_from_collection(tmp_path: Path, fake_collection_settings: RasterCollectionSettings) -> None:
    created_datetime = any_epoch_datetime_string()

    existing_item_path = tmp_path / "item_a.json"
    existing_item = {
        "type": "Feature",
        "id": "item_a",
    }
    existing_item_path.write_text(json.dumps(existing_item))
    existing_item_link = {
        "rel": "item",
        "href": "./item_a.json",
        "type": "application/geo+json",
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
        "created": created_datetime,
        "updated": created_datetime,
    }
    existing_collection_path = tmp_path / "collection.json"
    existing_collection_path.write_text(json.dumps(existing_collection_content))

    collection = ImageryCollection.from_file(existing_collection_path.as_posix())
    collection_items = collection.get_items_stac()
    assert len(collection_items) == 1
    assert collection_items[0] == existing_item


def test_reset_items_in_collection(fake_collection_settings: RasterCollectionSettings) -> None:
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    links: list[LinkDict] = [
        {"rel": "item", "href": "./item_a.json", "type": "application/geo+json"},
        {"rel": "item", "href": "./item_b.json", "type": "application/geo+json"},
        {"rel": "item", "href": "./item_c.json", "type": "application/geo+json"},
    ]
    collection.stac["links"] = links
    collection.reset_items()
    assert [link for link in collection.stac["links"] if link.get("rel") == "item"] == []


def test_remove_item_geometry_from_capture_area(fake_collection_settings: RasterCollectionSettings) -> None:
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    collection.capture_area = {
        "geometry": {
            "type": "Polygon",
            "coordinates": [
                [
                    [174.8593132, -41.1583333],
                    [174.5733776, -41.1625951],
                    [174.5811963, -41.4867503],
                    [174.8685509, -41.4824399],
                    [175.1558379, -41.4774122],
                    [175.1451823, -41.1533623],
                    [174.8593132, -41.1583333],
                ]
            ],
        },
        "type": "Feature",
        "properties": {},
    }

    item_to_remove = {
        "type": "Feature",
        "id": "item_a",
        "geometry": {
            "type": "Polygon",
            "coordinates": [
                [
                    [174.5733776, -41.1625951],
                    [174.5811963, -41.4867503],
                    [174.8685509, -41.4824399],
                    [174.8593132, -41.1583333],
                    [174.5733776, -41.1625951],
                ]
            ],
        },
    }

    collection.remove_item_geometry_from_capture_area(item_to_remove)

    assert collection.capture_area["geometry"] == {
        "coordinates": [
            [
                [175.1451823, -41.1533623],
                [175.1558379, -41.4774122],
                [174.8685509, -41.4824399],
                [174.8593132, -41.1583333],
                [175.1451823, -41.1533623],
            ]
        ],
        "type": "Polygon",
    }


def test_add_providers_roles_order_sorted(fake_collection_settings: RasterCollectionSettings) -> None:
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    collection.add_providers([{"name": "Maxar", "roles": [ProviderRole.PRODUCER, ProviderRole.LICENSOR]}])
    assert {"name": "Maxar", "roles": [ProviderRole.LICENSOR, ProviderRole.PRODUCER]} in collection.stac["providers"]


def test_update_metadata(fake_collection_settings: RasterCollectionSettings, subtests: SubTests) -> None:
    fake_collection_settings.event_name = "Cyclone Gabrielle"
    fake_collection_settings.geographic_description = "Hawke's Bay Cyclone Gabrielle"
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    old_slug = collection.stac["linz:slug"]
    new_metadata = RasterCollectionSettings(
        category="rural-aerial-photos",
        domain="land",
        region="hawkes-bay",
        gsd=Decimal("0.3"),
        data_type=DataType.UINT8,
        lifecycle="ongoing",
        linz_slug=fake_linz_slug(),
        collection_id="a-random-collection-id",
        producers=["Maxar"],
        licensors=["Maxar"],
    )
    collection.update(new_metadata, "2025-01-01T00:00:00Z")
    collection.update_extent(interval=["2024-12-31T11:00:00Z", "2025-12-30T11:00:00Z"])
    collection.stac["title"] = make_title(collection.stac, new_metadata)
    collection.stac["description"] = make_description(collection.stac, new_metadata)
    with subtests.test(msg="Metadata should be updated"):
        assert collection.stac["linz:lifecycle"] == "ongoing"
        assert collection.stac["providers"] == [
            {"name": "Toitū Te Whenua Land Information New Zealand", "roles": [ProviderRole.HOST, ProviderRole.PROCESSOR]},
            {"name": "Maxar", "roles": [ProviderRole.LICENSOR, ProviderRole.PRODUCER]},
        ]
        assert collection.stac["title"] == "Hawke's Bay 0.3m Rural Aerial Photos (2025) - Draft"
        assert (
            collection.stac["description"]
            == "Orthophotography within the Hawke's Bay region captured in the 2025 flying season."
        )
        assert collection.stac["linz:security_classification"] == "unclassified"
        assert collection.stac["gsd"] == 0.3

    with subtests.test(msg="Slug should remain the same"):
        assert collection.stac["linz:slug"] == old_slug
    with subtests.test(msg="Optional metadata should be removed if not passed"):
        assert collection.stac.get("linz:event_name") is None
        assert collection.stac.get("linz:geographic_description") is None


def test_update_data_type_uint16_included(fake_collection_settings: RasterCollectionSettings, subtests: SubTests) -> None:
    """Verify that updating a Collection to a category that stays 16-bit records uint16 in STAC JSON."""
    for category, domain in [("near-infrared-aerial-photos", "land"), ("intensity", "coastal")]:
        with subtests.test(msg=category):
            collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
            new_metadata = RasterCollectionSettings(
                category=category,
                domain=domain,
                region="hawkes-bay",
                gsd=Decimal("1.0"),
                data_type=DataType.UINT16,
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                collection_id="a-random-collection-id",
            )

            collection.update(new_metadata, "2025-01-01T00:00:00Z")

            assert collection.stac["data_type"] == "uint16"


def test_data_type_uint16_included_in_stac(subtests: SubTests) -> None:
    """Verify that uint16 is included in STAC JSON output for categories that stay 16-bit."""
    for category, domain in [("near-infrared-aerial-photos", "land"), ("intensity", "coastal")]:
        with subtests.test(msg=category):
            context = RasterCollectionSettings(
                category=category,
                domain=domain,
                region="hawkes-bay",
                gsd=Decimal("1.0"),
                data_type=DataType.UINT16,
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                collection_id="a-random-collection-id",
            )
            collection = ImageryCollection(context, any_epoch_datetime_string(), any_epoch_datetime_string())

            assert collection.stac["data_type"] == "uint16"


def test_data_type_omitted_from_stac(subtests: SubTests) -> None:
    """Verify that data_type is omitted from STAC JSON output unless the output stays 16-bit."""
    for msg, category, data_type in [
        ("uint8 imagery", "rural-aerial-photos", DataType.UINT8),
        ("float32 DEM", "dem", DataType.FLOAT32),
        ("uint16 RGB imagery rescaled to 8-bit", "rural-aerial-photos", DataType.UINT16),
    ]:
        with subtests.test(msg=msg):
            context = RasterCollectionSettings(
                category=category,
                domain="land",
                region="hawkes-bay",
                gsd=Decimal("0.3"),
                data_type=data_type,
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                collection_id="a-random-collection-id",
            )
            collection = ImageryCollection(context, any_epoch_datetime_string(), any_epoch_datetime_string())

            assert "data_type" not in collection.stac
