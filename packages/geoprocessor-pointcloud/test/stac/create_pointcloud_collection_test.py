import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from geoprocessor_pointcloud.collection_from_items import main
from geoprocessor_pointcloud.stac.classification import get_class_names, get_classification_classes
from geoprocessor_pointcloud.stac.collection import make_summaries
from geoprocessor_pointcloud.stac.collection_settings import PointCloudCollectionSettings
from geoprocessor_pointcloud.stac.create_collection import create_collection
from geoprocessor_pointcloud.stac.create_collection_from_items import create_collection_from_items
from geoprocessor_pointcloud.stac.title_description import make_title
from geoprocessor_stac.base_collection import NoItemsError, STACCollection, read_items
from geoprocessor_stac.base_item import STACItem
from geoprocessor_stac.util.stac_extensions import StacExtensions

NOW = "2026-12-14T00:00:00Z"
SETTINGS = PointCloudCollectionSettings(
    collection_id="01HQRJ",
    region="wellington",
    lifecycle="completed",
    linz_slug="wellington_2024",
    producers=["Aerial Surveys"],
    licensors=["Wellington City Council"],
)


def make_item(
    id_: str, count: int, classes: dict[int, int], collection_id: str = "01HQRJ", domain: str = "land"
) -> dict[str, Any]:
    item = STACItem(id_, NOW)
    item.update_properties({"pc:count": count, "pc:type": "lidar"})
    if classes:
        item.update_properties({"classification:classes": get_classification_classes(classes, get_class_names(domain))})
    item.update_datetime("2023-12-31T11:00:00Z", "2024-01-31T11:00:00Z")
    item.update_spatial({"type": "Polygon", "coordinates": []}, (174.7, -41.3, 174.8, -41.2))
    item.add_collection(collection_id)
    stac: dict[str, Any] = {**item.stac}
    stac["assets"]["data"] = {"href": f"./{id_}.copc.laz"}
    return stac


ITEMS = [make_item("BQ31_1000_0101", 300, {2: 200, 6: 100}), make_item("BQ31_1000_0102", 100, {2: 50, 9: 50})]


def test_collection_is_a_point_cloud_without_gsd() -> None:
    stac = create_collection(ITEMS, SETTINGS, NOW).stac

    assert stac["id"] == "01HQRJ"
    assert stac["linz:geospatial_category"] == "point-cloud"
    assert stac["linz:region"] == "wellington"
    assert stac["linz:lifecycle"] == "completed"
    assert stac["linz:slug"] == "wellington_2024"
    assert stac["linz:security_classification"] == "unclassified"
    assert "gsd" not in stac
    assert stac["title"] == "Wellington LiDAR Point Cloud (2024)"
    assert stac["description"] == "LiDAR point cloud within the Wellington region captured in 2024."


def test_collection_lists_the_providers() -> None:
    stac = create_collection(ITEMS, SETTINGS, NOW).stac

    assert [(p["name"], p["roles"]) for p in stac["providers"]] == [
        ("Toitū Te Whenua Land Information New Zealand", ["host", "processor"]),
        ("Aerial Surveys", ["producer"]),
        ("Wellington City Council", ["licensor"]),
    ]


def test_collection_links_every_item_and_covers_their_extent() -> None:
    stac = create_collection(ITEMS, SETTINGS, NOW).stac

    assert [link["href"] for link in stac["links"] if link["rel"] == "item"] == [
        "./BQ31_1000_0101.json",
        "./BQ31_1000_0102.json",
    ]
    assert stac["extent"]["temporal"]["interval"] == [["2023-12-31T11:00:00Z", "2024-01-31T11:00:00Z"]]


def test_collection_lists_its_extensions_without_a_capture_area() -> None:
    stac = create_collection(ITEMS, SETTINGS, NOW).stac

    assert "assets" not in stac
    assert stac["stac_extensions"] == [
        StacExtensions.file.value,
        StacExtensions.pointcloud.value,
        StacExtensions.classification.value,
    ]


def test_summaries_add_up_the_classes_of_every_item() -> None:
    assert make_summaries(ITEMS) == {
        "pc:type": ["lidar"],
        "pc:count": {"minimum": 100, "maximum": 300},
        "classification:classes": [
            {"value": 2, "name": "ground", "title": "Ground", "count": 250, "percentage": 62.5},
            {"value": 6, "name": "building", "title": "Building", "count": 100, "percentage": 25.0},
            {"value": 9, "name": "water", "title": "Water", "count": 50, "percentage": 12.5},
        ],
    }


def test_summaries_keep_the_class_names_of_the_items() -> None:
    items = [make_item("BQ31_1000_0101", 100, {2: 90, 64: 10}, domain="coastal")]

    assert make_summaries(items)["classification:classes"][1]["name"] == "submerged-aquatic-vegetation"


def test_no_classification_without_classes() -> None:
    items = [make_item("BQ31_1000_0101", 300, {})]

    stac = create_collection(items, SETTINGS, NOW).stac

    assert "classification:classes" not in stac["summaries"]
    assert StacExtensions.classification.value not in stac["stac_extensions"]


@pytest.mark.parametrize(
    "geographic_description,lifecycle,add_title_suffix,end,title",
    [
        ("Hutt City", "completed", True, "2024-01-31T11:00:00Z", "Wellington - Hutt City LiDAR Point Cloud (2024)"),
        ("Wellington City", "completed", True, "2024-01-31T11:00:00Z", "Wellington City LiDAR Point Cloud (2024)"),
        (None, "ongoing", True, "2024-01-31T11:00:00Z", "Wellington LiDAR Point Cloud (2024) - Draft"),
        (None, "ongoing", False, "2024-01-31T11:00:00Z", "Wellington LiDAR Point Cloud (2024)"),
        (None, "completed", True, "2025-01-31T11:00:00Z", "Wellington LiDAR Point Cloud (2024-2025)"),
    ],
)
def test_title(geographic_description: str | None, lifecycle: str, add_title_suffix: bool, end: str, title: str) -> None:
    collection = STACCollection("01HQRJ", NOW, fields={"linz:region": "wellington", "linz:lifecycle": lifecycle})
    collection.update_extent(interval=["2023-12-31T11:00:00Z", end])
    if geographic_description:
        collection.stac["linz:geographic_description"] = geographic_description

    assert make_title(collection.stac, add_title_suffix) == title


def write_json(path: Path, content: dict[str, Any]) -> None:
    path.write_text(json.dumps(content), encoding="utf-8")


def test_read_items_keeps_only_the_items_of_the_collection(tmp_path: Path) -> None:
    write_json(tmp_path / "b.json", ITEMS[1])
    write_json(tmp_path / "a.json", ITEMS[0])
    write_json(tmp_path / "other.json", make_item("other", 1, {}, collection_id="OTHER"))
    write_json(tmp_path / "collection.json", {"type": "Collection", "id": "01HQRJ"})
    write_json(tmp_path / "not-stac.json", {"type": "FeatureCollection"})
    (tmp_path / "not-an-object.json").write_text("[]")

    items = read_items(str(tmp_path), "01HQRJ", concurrency=2)

    assert [item["id"] for item in items] == ["BQ31_1000_0101", "BQ31_1000_0102"]


def test_no_items_no_collection(tmp_path: Path) -> None:
    write_json(tmp_path / "other.json", make_item("other", 1, {}, collection_id="OTHER"))

    with pytest.raises(NoItemsError):
        create_collection_from_items(str(tmp_path), SETTINGS, concurrency=1, current_datetime=NOW)

    assert not (tmp_path / "collection.json").exists()


def test_command_writes_the_collection_next_to_the_items(tmp_path: Path) -> None:
    for item in ITEMS:
        write_json(tmp_path / f"{item['id']}.json", item)

    main(
        [
            "--uri",
            str(tmp_path),
            "--collection-id",
            "01HQRJ",
            "--region",
            "wellington",
            "--lifecycle",
            "ongoing",
            "--linz-slug",
            "wellington_2024",
            "--producer",
            "Aerial Surveys",
            "--licensor-list",
            "Wellington City Council;Hutt City Council",
            "--current-datetime",
            NOW,
        ]
    )

    stac = json.loads((tmp_path / "collection.json").read_text(encoding="utf-8"))
    assert stac["title"] == "Wellington LiDAR Point Cloud (2024) - Draft"
    assert stac["created"] == NOW
    assert len([link for link in stac["links"] if link["rel"] == "item"]) == 2
    assert [p["name"] for p in stac["providers"] if "licensor" in p["roles"]] == [
        "Wellington City Council",
        "Hutt City Council",
    ]


def publish(folder: Path, items: list[dict[str, Any]], settings: PointCloudCollectionSettings = SETTINGS) -> None:
    """A published dataset: its Items and their Collection, created on 2025-01-01."""
    folder.mkdir()
    for item in items:
        write_json(folder / f"{item['id']}.json", item)
    create_collection(items, settings, "2025-01-01T00:00:00Z").write_to(str(folder / "collection.json"))


def test_resupply_keeps_the_collection_id_and_created_date(tmp_path: Path) -> None:
    publish(tmp_path / "published", ITEMS)
    new_item = make_item("BQ31_1000_0103", 50, {2: 50})

    stac = create_collection([new_item], SETTINGS, NOW, odr_url=str(tmp_path / "published")).stac

    assert stac["id"] == "01HQRJ"
    assert stac["created"] == "2025-01-01T00:00:00Z"
    assert stac["updated"] == NOW
    assert [link["href"] for link in stac["links"] if link["rel"] == "item"] == [
        "./BQ31_1000_0101.json",
        "./BQ31_1000_0102.json",
        "./BQ31_1000_0103.json",
    ]
    assert stac["summaries"]["pc:count"] == {"minimum": 50, "maximum": 300}


def test_resupply_replaces_a_published_item_with_the_same_id(tmp_path: Path) -> None:
    publish(tmp_path / "published", ITEMS)
    changed = make_item("BQ31_1000_0101", 999, {2: 999})

    stac = create_collection([changed], SETTINGS, NOW, odr_url=str(tmp_path / "published")).stac

    assert len([link for link in stac["links"] if link["rel"] == "item"]) == 2
    assert stac["summaries"]["pc:count"] == {"minimum": 100, "maximum": 999}


def test_resupply_recomputes_the_extent_and_updates_the_metadata(tmp_path: Path) -> None:
    publish(tmp_path / "published", ITEMS)
    later = make_item("BQ31_1000_0103", 50, {2: 50})
    later["properties"]["end_datetime"] = "2025-03-01T11:00:00Z"
    settings = replace(SETTINGS, lifecycle="ongoing", producers=["New Producer"], licensors=[])

    stac = create_collection([later], settings, NOW, odr_url=str(tmp_path / "published")).stac

    assert stac["extent"]["temporal"]["interval"] == [["2023-12-31T11:00:00Z", "2025-03-01T11:00:00Z"]]
    assert stac["title"] == "Wellington LiDAR Point Cloud (2024-2025) - Draft"
    assert [p["name"] for p in stac["providers"]] == ["Toitū Te Whenua Land Information New Zealand", "New Producer"]


def test_resupply_can_delete_the_published_items(tmp_path: Path) -> None:
    publish(tmp_path / "published", ITEMS)
    new_item = make_item("BQ31_1000_0103", 50, {2: 50})

    stac = create_collection(
        [new_item], replace(SETTINGS, delete_existing_items=True), NOW, odr_url=str(tmp_path / "published")
    ).stac

    assert stac["created"] == "2025-01-01T00:00:00Z"
    assert [link["href"] for link in stac["links"] if link["rel"] == "item"] == ["./BQ31_1000_0103.json"]
    assert stac["summaries"]["pc:count"] == {"minimum": 50, "maximum": 50}


def test_delete_existing_items_without_odr_url_is_ignored_with_a_warning(capsys: pytest.CaptureFixture[str]) -> None:
    stac = create_collection(ITEMS, replace(SETTINGS, delete_existing_items=True), NOW).stac

    assert len([link for link in stac["links"] if link["rel"] == "item"]) == len(ITEMS)
    assert "--delete-all-existing-items is ignored" in capsys.readouterr().out


def test_resupply_keeps_the_published_slug(tmp_path: Path) -> None:
    publish(tmp_path / "published", ITEMS)

    stac = create_collection(ITEMS, replace(SETTINGS, linz_slug="renamed"), NOW, odr_url=str(tmp_path / "published")).stac

    assert stac["linz:slug"] == "wellington_2024"


def test_resupply_without_geographic_description_removes_the_published_one(tmp_path: Path) -> None:
    publish(tmp_path / "published", ITEMS, replace(SETTINGS, geographic_description="Hutt City"))

    stac = create_collection(ITEMS, SETTINGS, NOW, odr_url=str(tmp_path / "published")).stac

    assert "linz:geographic_description" not in stac
    assert stac["title"] == "Wellington LiDAR Point Cloud (2024)"


def test_resupply_rejects_another_collection_id(tmp_path: Path) -> None:
    publish(tmp_path / "published", ITEMS)

    with pytest.raises(ValueError, match="Collection ID mismatch"):
        create_collection(ITEMS, replace(SETTINGS, collection_id="OTHER"), NOW, odr_url=str(tmp_path / "published"))


def test_command_resupplies_with_odr_url(tmp_path: Path) -> None:
    publish(tmp_path / "published", ITEMS)
    staging = tmp_path / "staging"
    staging.mkdir()
    new_item = make_item("BQ31_1000_0103", 50, {2: 50})
    write_json(staging / "BQ31_1000_0103.json", new_item)

    main(
        [
            "--uri",
            str(staging),
            "--collection-id",
            "01HQRJ",
            "--odr-url",
            str(tmp_path / "published"),
            "--delete-all-existing-items",
            "false",
            "--region",
            "wellington",
            "--lifecycle",
            "completed",
            "--linz-slug",
            "wellington_2024",
            "--current-datetime",
            NOW,
        ]
    )

    stac = json.loads((staging / "collection.json").read_text(encoding="utf-8"))
    assert stac["created"] == "2025-01-01T00:00:00Z"
    assert len([link for link in stac["links"] if link["rel"] == "item"]) == 3
