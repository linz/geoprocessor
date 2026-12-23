import pytest
from geoprocessor_stac.base_item import (
    STACItem,
    STACProcessingSoftwarePdal,
    create_asset,
    create_processing,
    get_commit_url,
)
from geoprocessor_stac.link import Link, Relation
from geoprocessor_stac.util.media_type import StacMediaType
from geoprocessor_stac.util.stac_extensions import StacExtensions

NOW = "2026-12-09T00:00:00Z"
PDAL_SOFTWARE: STACProcessingSoftwarePdal = {
    "pdal": "pdal 2.10.2",
    "geoprocessor-pointcloud": "1.1.0",
    "linz/geoprocessor": "https://github.com/linz/geoprocessor/commit/abc123",
}


def test_new_item_is_a_blank_feature_with_a_self_link() -> None:
    item = STACItem("BY16_5000_0410", NOW)

    assert item.stac == {
        "type": "Feature",
        "stac_version": "1.0.0",
        "stac_extensions": [],
        "id": "BY16_5000_0410",
        "links": [{"href": "./BY16_5000_0410.json", "rel": "self", "type": "application/geo+json"}],
        "assets": {},
        "properties": {"created": NOW, "updated": NOW},
    }


def test_add_asset_with_a_checksum_adds_the_file_extension_once() -> None:
    item = STACItem("a", NOW)
    asset = create_asset("/tmp/a.copc.laz", "application/vnd.laszip+copc", "1220ab", NOW, roles=["data"])

    item.add_asset("data", asset)
    item.add_asset("data", asset)

    assert item.stac["assets"]["data"] == {
        "href": "./a.copc.laz",
        "type": "application/vnd.laszip+copc",
        "roles": ["data"],
        "file:checksum": "1220ab",
        "created": NOW,
        "updated": NOW,
    }
    assert item.stac["stac_extensions"] == [StacExtensions.file.value]


def test_add_asset_without_a_file_field_adds_no_extension() -> None:
    item = STACItem("a", NOW)

    item.add_asset("thumbnail", {"href": "./a.png", "type": "image/png"})

    assert item.stac["assets"]["thumbnail"] == {"href": "./a.png", "type": "image/png"}
    assert not item.stac["stac_extensions"]


def test_create_processing_has_the_software_and_the_geoprocessor_version(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_HASH", "abc123")
    monkeypatch.setenv("GIT_VERSION", "v11.3.0")

    processing = create_processing({**PDAL_SOFTWARE, "linz/geoprocessor": get_commit_url()}, NOW)

    assert processing == {
        "processing:datetime": NOW,
        "processing:software": PDAL_SOFTWARE,
        "processing:version": "v11.3.0",
    }


def test_create_processing_without_git_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GIT_HASH", raising=False)
    monkeypatch.delenv("GIT_VERSION", raising=False)

    processing = create_processing(PDAL_SOFTWARE, NOW)

    assert get_commit_url() == "GIT_HASH not specified"
    assert processing["processing:version"] == "GIT_VERSION not specified"


def test_update_processing_adds_the_processing_extension() -> None:
    item = STACItem("a", NOW)

    item.update_processing(create_processing(PDAL_SOFTWARE, NOW))

    assert item.stac["properties"]["processing:datetime"] == NOW
    assert item.stac["stac_extensions"] == [StacExtensions.processing.value]


def test_update_datetime_sets_datetime_to_null() -> None:
    item = STACItem("a", NOW)

    item.update_datetime("2024-01-01T00:00:00Z", "2024-02-01T00:00:00Z")

    assert item.stac["properties"]["start_datetime"] == "2024-01-01T00:00:00Z"
    assert item.stac["properties"]["end_datetime"] == "2024-02-01T00:00:00Z"
    assert item.stac["properties"]["datetime"] is None


def test_update_spatial_sets_geometry_and_bbox() -> None:
    item = STACItem("a", NOW)

    item.update_spatial({"type": "Polygon", "coordinates": [[[0, 0], [0, 1], [1, 1], [1, 0], [0, 0]]]}, (0, 0, 1, 1))

    assert item.stac["geometry"]["type"] == "Polygon"
    assert item.stac["bbox"] == (0, 0, 1, 1)


def test_add_collection_links_collection_and_parent_once() -> None:
    item = STACItem("a", NOW)

    item.add_collection("01HQRJ")
    item.add_collection("01HQRJ")

    assert item.stac["collection"] == "01HQRJ"
    assert [link["rel"] for link in item.stac["links"]] == ["self", "collection", "parent"]


def test_add_link_keeps_several_derived_from_links() -> None:
    item = STACItem("a", NOW)

    item.add_link(Link(path="./b.json", rel=Relation.DERIVED_FROM, media_type=StacMediaType.GEOJSON))
    item.add_link(Link(path="./c.json", rel=Relation.DERIVED_FROM, media_type=StacMediaType.GEOJSON))

    assert [link["href"] for link in item.stac["links"]] == ["./a.json", "./b.json", "./c.json"]
