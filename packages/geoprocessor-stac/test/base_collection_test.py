import json
import os

import pytest
from _pytest.capture import CaptureFixture
from geoprocessor_common.files.fs import NoSuchFileError
from geoprocessor_stac.base_collection import (
    NoItemsError,
    STACCollection,
    merge_items_for_resupply,
    read_items,
    warn_if_delete_existing_items_is_ignored,
)
from geoprocessor_stac.base_item import STACItem
from geoprocessor_stac.provider import ProviderRole
from geoprocessor_stac.util.stac_extensions import StacExtensions

NOW = "2026-12-10T00:00:00Z"


def make_item(id_: str, start: str, end: str, bbox: list[float]) -> dict[str, object]:
    item = STACItem(id_, NOW)
    item.update_datetime(start, end)
    stac: dict[str, object] = {**item.stac}
    stac["bbox"] = bbox
    return stac


def test_new_collection_is_blank_with_a_self_link() -> None:
    collection = STACCollection("01HQ", NOW)

    assert collection.stac == {
        "type": "Collection",
        "stac_version": "1.0.0",
        "stac_extensions": [],
        "id": "01HQ",
        "title": "",
        "description": "",
        "license": "CC-BY-4.0",
        "links": [{"href": "./collection.json", "rel": "self", "type": "application/json"}],
        "providers": [],
        "created": NOW,
        "updated": NOW,
    }


def test_add_item_links_it_with_a_checksum_and_adds_the_file_extension_once() -> None:
    collection = STACCollection("01HQ", NOW)

    collection.add_item(make_item("a", "2024-01-01T00:00:00Z", "2024-01-02T00:00:00Z", [174.0, -41.0, 175.0, -40.0]))
    collection.add_item(make_item("b", "2024-01-01T00:00:00Z", "2024-01-02T00:00:00Z", [174.0, -41.0, 175.0, -40.0]))

    item_links = [link for link in collection.stac["links"] if link["rel"] == "item"]
    assert [link["href"] for link in item_links] == ["./a.json", "./b.json"]
    assert all(link["type"] == "application/geo+json" and link["file:checksum"].startswith("1220") for link in item_links)
    assert collection.stac["stac_extensions"] == [StacExtensions.file.value]


def test_add_item_grows_the_extent_to_cover_every_item() -> None:
    collection = STACCollection("01HQ", NOW)

    collection.add_item(make_item("a", "2024-01-05T00:00:00Z", "2024-01-06T00:00:00Z", [174.0, -41.0, 175.0, -40.0]))
    collection.add_item(make_item("b", "2024-01-01T00:00:00Z", "2024-01-03T00:00:00Z", [173.5, -40.5, 174.5, -39.5]))

    assert collection.stac["extent"] == {
        "spatial": {"bbox": [[173.5, -41.0, 175.0, -39.5]]},
        "temporal": {"interval": [["2024-01-01T00:00:00Z", "2024-01-06T00:00:00Z"]]},
    }


def test_add_item_without_a_self_link_is_skipped() -> None:
    collection = STACCollection("01HQ", NOW)
    item = make_item("a", "2024-01-01T00:00:00Z", "2024-01-02T00:00:00Z", [174.0, -41.0, 175.0, -40.0])
    item["links"] = []

    collection.add_item(item)

    assert collection.stac["links"] == [{"href": "./collection.json", "rel": "self", "type": "application/json"}]
    assert "extent" not in collection.stac


def test_add_providers_sorts_roles() -> None:
    collection = STACCollection("01HQ", NOW)

    collection.add_providers([{"name": "LINZ", "roles": [ProviderRole.PROCESSOR, ProviderRole.HOST]}])

    assert collection.stac["providers"] == [{"name": "LINZ", "roles": [ProviderRole.HOST, ProviderRole.PROCESSOR]}]


def test_reset_items_and_extent_keep_the_rest() -> None:
    collection = STACCollection("01HQ", NOW)
    collection.add_item(make_item("a", "2024-01-01T00:00:00Z", "2024-01-02T00:00:00Z", [174.0, -41.0, 175.0, -40.0]))

    collection.reset_items()
    collection.reset_extent()

    assert collection.stac["links"] == [{"href": "./collection.json", "rel": "self", "type": "application/json"}]
    assert collection.stac["extent"] == {"spatial": {"bbox": None}, "temporal": {"interval": None}}


def test_write_then_from_file_keeps_id_and_reads_published_items(tmp_path: str) -> None:
    item = make_item("a", "2024-01-01T00:00:00Z", "2024-01-02T00:00:00Z", [174.0, -41.0, 175.0, -40.0])
    with open(os.path.join(tmp_path, "a.json"), "w", encoding="utf-8") as file:
        json.dump(item, file)
    collection = STACCollection("01HQ", NOW)
    collection.add_item(item)
    collection.write_to(os.path.join(tmp_path, "collection.json"))

    loaded = STACCollection.from_file(os.path.join(tmp_path, "collection.json"))

    assert loaded.stac["id"] == "01HQ"
    assert loaded.stac["created"] == NOW
    assert loaded.published_location == str(tmp_path)
    assert loaded.get_items_stac() == [item]


def test_get_items_stac_raises_if_an_item_is_missing(tmp_path: str) -> None:
    collection = STACCollection("01HQ", NOW)
    collection.add_item(make_item("a", "2024-01-01T00:00:00Z", "2024-01-02T00:00:00Z", [174.0, -41.0, 175.0, -40.0]))
    collection.write_to(os.path.join(tmp_path, "collection.json"))

    loaded = STACCollection.from_file(os.path.join(tmp_path, "collection.json"))

    with pytest.raises(NoSuchFileError):
        loaded.get_items_stac()


def test_get_items_stac_of_an_unpublished_collection_is_empty() -> None:
    assert not STACCollection("01HQ", NOW).get_items_stac()


def test_prepare_for_resupply_keeps_id_and_created(tmp_path: str) -> None:
    STACCollection("01HQ", NOW).write_to(os.path.join(tmp_path, "collection.json"))

    loaded = STACCollection.from_file(os.path.join(tmp_path, "collection.json"))
    loaded.prepare_for_resupply("01HQ", "2027-01-01T00:00:00Z")

    assert loaded.stac["id"] == "01HQ"
    assert loaded.stac["created"] == NOW
    assert loaded.stac["updated"] == "2027-01-01T00:00:00Z"


def test_prepare_for_resupply_rejects_another_id(tmp_path: str) -> None:
    STACCollection("01HQ", NOW).write_to(os.path.join(tmp_path, "collection.json"))
    loaded = STACCollection.from_file(os.path.join(tmp_path, "collection.json"))

    with pytest.raises(ValueError, match="input=OTHER != existing=01HQ"):
        loaded.prepare_for_resupply("OTHER", NOW)


def test_merge_items_for_resupply_replaces_items_with_the_same_id() -> None:
    published = [{"id": "a", "v": 1}, {"id": "b", "v": 1}]
    supplied = [{"id": "b", "v": 2}, {"id": "c", "v": 2}]

    assert merge_items_for_resupply(published, supplied) == [{"id": "a", "v": 1}, {"id": "b", "v": 2}, {"id": "c", "v": 2}]


def test_fields_go_before_created_and_updated() -> None:
    collection = STACCollection("01HQ", NOW, "2025-01-01T00:00:00Z", fields={"linz:slug": "x", "linz:region": "wellington"})
    keys = list(collection.stac)
    assert keys.index("linz:region") < keys.index("created") < keys.index("updated")
    assert collection.stac["updated"] == "2025-01-01T00:00:00Z"


def test_prepare_for_resupply_warns_on_slug_mismatch(tmp_path: str, capsys: CaptureFixture[str]) -> None:
    collection = STACCollection("01HQ", NOW, fields={"linz:slug": "published-slug"})
    collection.write_to(os.path.join(tmp_path, "collection.json"))

    loaded = STACCollection.from_file(os.path.join(tmp_path, "collection.json"))
    loaded.prepare_for_resupply("01HQ", NOW, linz_slug="other-slug")

    assert loaded.stac["linz:slug"] == "published-slug"
    assert "Collection LINZ slug mismatch" in capsys.readouterr().out


def test_warn_if_delete_existing_items_is_ignored(capsys: CaptureFixture[str]) -> None:
    warn_if_delete_existing_items_is_ignored(True, None)
    assert "--delete-all-existing-items is ignored" in capsys.readouterr().out

    warn_if_delete_existing_items_is_ignored(True, "s3://nz-imagery/wellington/dataset/")
    warn_if_delete_existing_items_is_ignored(False, None)
    assert "--delete-all-existing-items is ignored" not in capsys.readouterr().out


def write_item(path: str, id_: str, collection_id: str) -> None:
    item = make_item(id_, NOW, NOW, [174.0, -41.0, 175.0, -40.0])
    item["collection"] = collection_id
    with open(path, "w", encoding="utf-8") as file:
        json.dump(item, file)


def test_read_items_keeps_only_the_items_of_the_collection_sorted_by_id(tmp_path: str) -> None:
    write_item(os.path.join(tmp_path, "b.json"), "b", "01HQ")
    write_item(os.path.join(tmp_path, "a.json"), "a", "01HQ")
    write_item(os.path.join(tmp_path, "other.json"), "other", "OTHER")
    STACCollection("01HQ", NOW).write_to(os.path.join(tmp_path, "collection.json"))
    with open(os.path.join(tmp_path, "not-an-item.json"), "w", encoding="utf-8") as file:
        json.dump({"type": "FeatureCollection"}, file)

    items = read_items(str(tmp_path), "01HQ", concurrency=2)

    assert [item["id"] for item in items] == ["a", "b"]


def test_read_items_raises_when_no_item_belongs_to_the_collection(tmp_path: str) -> None:
    write_item(os.path.join(tmp_path, "other.json"), "other", "OTHER")

    with pytest.raises(NoItemsError):
        read_items(str(tmp_path), "01HQ", concurrency=1)
