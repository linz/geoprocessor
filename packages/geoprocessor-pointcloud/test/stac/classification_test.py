from geoprocessor_pointcloud.stac.classification import (
    ASPRS_CLASSES,
    COASTAL_CLASSES,
    get_class_names,
    get_classification_classes,
)


def test_classes_are_sorted_by_code_with_their_point_count() -> None:
    assert [(c["value"], c["count"]) for c in get_classification_classes({18: 5, 2: 100, 7: 3})] == [
        (2, 100),
        (7, 3),
        (18, 5),
    ]


def test_percentage_is_the_share_of_all_points_rounded_to_2_decimals() -> None:
    assert [c["percentage"] for c in get_classification_classes({2: 225, 3: 142, 9: 10})] == [59.68, 37.67, 2.65]


def test_standard_classes_use_the_asprs_names() -> None:
    assert [c["name"] for c in get_classification_classes({2: 1, 7: 1, 9: 1, 18: 1})] == [
        "ground",
        "low-noise",
        "water",
        "high-noise",
    ]


def test_reserved_and_user_classes_get_a_generic_name() -> None:
    assert [(c["name"], c["title"]) for c in get_classification_classes({8: 1, 64: 1})] == [
        ("class-8", "Class 8"),
        ("class-64", "Class 64"),
    ]


def test_every_name_fits_the_classification_extension_pattern() -> None:
    # `name` must match ^[0-9A-Za-z-_]+$ in the classification extension v2.0.0
    allowed = set("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ-_")
    for name, _ in [*ASPRS_CLASSES.values(), *COASTAL_CLASSES.values()]:
        assert name and set(name) <= allowed, name


def test_no_counts_no_classes() -> None:
    assert not get_classification_classes({})


def test_coastal_classes_use_the_3d_coastal_mapping_names() -> None:
    classes = get_classification_classes({2: 1, 40: 1, 41: 1, 43: 1, 45: 1, 64: 1}, get_class_names("coastal"))

    assert [c["name"] for c in classes] == [
        "ground",
        "bathymetric-point",
        "water-surface",
        "submerged-object",
        "no-bottom-found",
        "submerged-aquatic-vegetation",
    ]


def test_land_does_not_use_the_coastal_names() -> None:
    # a land dataset may use 64 for something else than submerged aquatic vegetation
    classes = get_classification_classes({40: 1, 64: 1}, get_class_names("land"))

    assert [(c["name"], c["title"]) for c in classes] == [("class-40", "Class 40"), ("class-64", "Class 64")]
