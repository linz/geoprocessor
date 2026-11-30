import pytest
from geoprocessor_common.epsg import EpsgNumber
from geoprocessor_gdal.tile.tile_index import (
    Bounds,
    Point,
    Size,
    get_bounds_from_name,
    get_lookup_sheet,
    get_mapsheet_offset,
    get_tile_offset,
)
from pytest_subtests import SubTests
from tile_index_data import CHATHAM_SHEET_DATA, MAP_SHEET_DATA


def test_get_bounds_from_name() -> None:
    expected_bounds = Bounds(Point(x=1236640, y=4837560), Size(width=240, height=360))
    bounds = get_bounds_from_name("CG10_500_080037")
    assert expected_bounds == bounds


def test_get_bounds_from_50k_name() -> None:
    expected_bounds = Bounds(Point(x=1180000, y=4758000), Size(width=24_000, height=36_000))
    bounds = get_bounds_from_name("CK08")
    assert expected_bounds == bounds


def test_get_bounds_from_name_chatham() -> None:
    # Regression test for failing tile: mainland arithmetic previously produced
    # EXTENT=1144000.0,4772400.0,1146400.0,4776000.0 for this tile, not the
    # tile's real EPSG:3793 location, causing gdal_translate to fail with
    # "Failed to compute statistics, no valid pixels found in sampling".
    expected_bounds = Bounds(Point(x=3518000, y=5086000), Size(width=2400, height=3600))
    bounds = get_bounds_from_name("CI06_5000_0606", target_epsg=EpsgNumber.CITM_2000)
    assert expected_bounds == bounds


def test_get_bounds_from_name_defaults_to_mainland() -> None:
    assert get_bounds_from_name("CK08") == get_bounds_from_name("CK08", target_epsg=EpsgNumber.NZTM_2000)


def test_get_bounds_from_50k_name_chatham() -> None:
    expected_bounds = Bounds(Point(x=3506000, y=5104000), Size(width=24_000, height=36_000))
    bounds = get_bounds_from_name("CI06", target_epsg=EpsgNumber.CITM_2000)
    assert expected_bounds == bounds


def test_get_bounds_from_name_chatham_without_target_epsg_fails_loudly() -> None:
    # Omitting target_epsg for a Chatham tile name must not silently default to mainland
    # arithmetic (see the regression test above) - it should fail loudly instead.
    with pytest.raises(ValueError, match="Unknown mainland map sheet"):
        get_bounds_from_name("CI06_5000_0606")


def test_get_bounds_from_name_unsupported_epsg() -> None:
    with pytest.raises(ValueError, match="Unsupported target EPSG"):
        get_bounds_from_name("CI06_5000_0606", target_epsg=2194)


@pytest.mark.dependency()
def test_get_tile_offset() -> None:
    expected_bounds = Bounds(Point(x=8640, y=28440), Size(width=240, height=360))
    bounds = get_tile_offset(grid_size=500, x=37, y=80)
    assert expected_bounds == bounds


@pytest.mark.dependency(depends=["test_get_tile_offset"])
def test_get_mapsheet_offset(subtests: SubTests) -> None:
    # Point(x=SHEET_WIDTH * x + SHEET_ORIGIN_LEFT, y=SHEET_ORIGIN_TOP - SHEET_HEIGHT * y)
    for sheet_data in MAP_SHEET_DATA:
        sheet_code = sheet_data["code"]
        map_sheet_offset = get_mapsheet_offset(sheet_code)
        origin = Point(x=sheet_data["origin"]["x"], y=sheet_data["origin"]["y"])
        with subtests.test(msg=sheet_code):
            assert map_sheet_offset == origin


def test_get_chatham_mapsheet_offset(subtests: SubTests) -> None:
    for sheet_data in CHATHAM_SHEET_DATA:
        sheet_code = sheet_data["code"]
        chatham_sheet_offset = get_lookup_sheet(sheet_code, EpsgNumber.CITM_2000).origin
        origin = Point(x=sheet_data["origin"]["x"], y=sheet_data["origin"]["y"])
        with subtests.test(msg=sheet_code):
            assert chatham_sheet_offset == origin


def test_get_chatham_mapsheet_offset_unknown_sheet() -> None:
    with pytest.raises(ValueError, match="Unknown map sheet CI99 for EPSG:3793"):
        get_lookup_sheet("CI99", EpsgNumber.CITM_2000)


def test_get_mapsheet_offset_unknown_sheet(subtests: SubTests) -> None:
    # "CI" is reserved for the Chatham Islands and out of range for the mainland grid; "AS23" is a
    # real row with a gap that skips column 23 (see SHEET_RANGES["AS"] = [(21, 22), (24, 24)]).
    for sheet_code in ["CI05", "CI22", "AS23"]:
        with subtests.test(msg=sheet_code):
            with pytest.raises(ValueError, match="Unknown mainland map sheet"):
                get_mapsheet_offset(sheet_code)


OFFSHORE_ISLAND_BOUNDS: list[tuple[str, int, Bounds]] = [
    # Whole sheets - values from the LDS Topo50/Topo25 map sheet layers, same as argo-tasks' tests
    ("CM01", EpsgNumber.CATM_2000, Bounds(Point(x=3_497_000, y=4_195_000), Size(width=24_000, height=36_000))),
    ("AK01", EpsgNumber.AKTM_2000, Bounds(Point(x=3_485_000, y=4_418_000), Size(width=24_000, height=36_000))),
    ("SI01", EpsgNumber.AKTM_2000, Bounds(Point(x=3_536_000, y=4_686_000), Size(width=12_000, height=18_000))),
    ("AI01", EpsgNumber.AITM_2000, Bounds(Point(x=3_478_000, y=4_503_000), Size(width=12_000, height=18_000))),
    ("BI01", EpsgNumber.AITM_2000, Bounds(Point(x=3_497_000, y=4_717_000), Size(width=12_000, height=18_000))),
    ("KI01", EpsgNumber.RITM_2000, Bounds(Point(x=3_501_000, y=6_771_000), Size(width=12_000, height=18_000))),
    # Sub-tiles are the same size on every sheet: 1:5k tiles are 2,400m x 3,600m, 5 x 5 on a Topo25 sheet
    ("CM01_5000_0101", EpsgNumber.CATM_2000, Bounds(Point(x=3_497_000, y=4_195_000), Size(width=2_400, height=3_600))),
    ("SI01_5000_0505", EpsgNumber.AKTM_2000, Bounds(Point(x=3_545_600, y=4_671_600), Size(width=2_400, height=3_600))),
    ("KI02_5000_0102", EpsgNumber.RITM_2000, Bounds(Point(x=3_511_400, y=6_771_000), Size(width=2_400, height=3_600))),
]


def test_get_bounds_from_name_offshore_islands(subtests: SubTests) -> None:
    for tile_name, target_epsg, expected in OFFSHORE_ISLAND_BOUNDS:
        with subtests.test(msg=tile_name):
            assert get_bounds_from_name(tile_name, target_epsg) == expected


def test_get_lookup_sheet_wrong_grid() -> None:
    # A real Campbell Island sheet, but not in the Auckland Islands grid
    with pytest.raises(ValueError, match="Unknown map sheet CM01 for EPSG:3788"):
        get_lookup_sheet("CM01", EpsgNumber.AKTM_2000)
