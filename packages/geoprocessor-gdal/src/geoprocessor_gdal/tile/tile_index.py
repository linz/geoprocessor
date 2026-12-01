import re
from typing import NamedTuple

from geoprocessor_common.epsg import EpsgNumber
from geoprocessor_gdal.tile.util import charcodeat

SHEET_WIDTH = 24_000
""" Width of Topo 1:50k mapsheets (meters) """
SHEET_HEIGHT = 36_000
""" Height of Topo 1:50k mapsheets (meters) """
SHEET_ORIGIN_LEFT = 988_000
""" The NZTM x coordinate of the left edge of 1:50k mapsheets which would be at column position 00 """
SHEET_ORIGIN_TOP = 6_234_000
""" The NZTM y coordinate of the top edge of 1:50k mapsheets in row AS (the northernmost row) """
GRID_SIZE_MAX = 50_000
""" Base scale Topo 1:50k mapsheets (meters) """
CHAR_A = charcodeat("A", 0)
CHAR_S = charcodeat("S", 0)


class Point(NamedTuple):
    """Class that represents a point(x,y)"""

    x: int | float
    y: int | float


class Size(NamedTuple):
    width: int | float
    height: int | float


class Bounds(NamedTuple):
    point: Point
    size: Size


class LookupSheet(NamedTuple):
    """A map sheet in a lookup based grid (Chatham and offshore islands)"""

    origin: Point
    """Top left point of the sheet, in the grid's CRS"""
    scale: int = GRID_SIZE_MAX
    """Map scale of the sheet: 50_000 (Topo50, 24,000m x 36,000m) or 25_000 (Topo25, 12,000m x 18,000m)"""


# The six Chatham Islands Topo50 mapsheets (EPSG:3793, NZGD2000 / Chatham Islands TM 2000), laid
# out on the same 24,000m x 36,000m 1:50k grid as the mainland sheets, with a different origin
# and layout of sheet codes. The following sheet codes are used:
# +------+------+------+
# | CI01 | CI02 | CI03 |
# |      |      |      |
# +------+------+------+
#        | CI04 | CI05 |
#        |      |      |
#        +------+------+
#               | CI06 |
#               |      |
#               +------+
# Reference:
# https://data.linz.govt.nz/layer/50089-nz-chatham-island-linz-map-sheets-topo-150k/
CHATHAM_SHEETS: dict[str, LookupSheet] = {
    "CI01": LookupSheet(Point(x=3_458_000, y=5_176_000)),  # Point Somes
    "CI02": LookupSheet(Point(x=3_482_000, y=5_176_000)),  # Cape Young
    "CI03": LookupSheet(Point(x=3_506_000, y=5_176_000)),  # Kaingaroa
    "CI04": LookupSheet(Point(x=3_482_000, y=5_140_000)),  # Waitangi
    "CI05": LookupSheet(Point(x=3_506_000, y=5_140_000)),  # Owenga
    "CI06": LookupSheet(Point(x=3_506_000, y=5_104_000)),  # Pitt Island (Rangiauria)
}

# The four Auckland Islands Topo50 mapsheets (EPSG:3788, NZGD2000 / Auckland Islands TM 2000):
# +------+------+
# | AK01 | AK02 |
# +------+------+
# | AK03 | AK04 |
# +------+------+
# EPSG:3788 is shared with the Snares Islands / Tini Heke (`SNARES_ISLANDS_SHEETS`), so both go into one grid.
# Reference:
# https://data.linz.govt.nz/layer/50950-nz-auckland-island-topo-50-map-sheets/
AUCKLAND_ISLANDS_SHEETS: dict[str, LookupSheet] = {
    "AK01": LookupSheet(Point(x=3_485_000, y=4_418_000)),  # Disappointment Island
    "AK02": LookupSheet(Point(x=3_509_000, y=4_418_000)),  # Port Ross
    "AK03": LookupSheet(Point(x=3_485_000, y=4_382_000)),  # Carnley Harbour
    "AK04": LookupSheet(Point(x=3_509_000, y=4_382_000)),  # Cape Bennett
}

# The single Snares Islands / Tini Heke Topo25 mapsheet (EPSG:3788, NZGD2000 / Auckland Islands TM 2000),
# a 1:25k sheet (12,000m x 18,000m), sharing the Auckland Islands' projection and grid.
# Reference:
# https://data.linz.govt.nz/layer/50887-nz-snares-island-tini-heke-topo-25-map-sheets/
SNARES_ISLANDS_SHEETS: dict[str, LookupSheet] = {
    "SI01": LookupSheet(Point(x=3_536_000, y=4_686_000), scale=25_000),  # Snares Islands
}

# The single Campbell Island / Motu Ihupuku Topo50 mapsheet (EPSG:3789, NZGD2000 / Campbell Island TM 2000).
# Reference:
# https://data.linz.govt.nz/layer/50924-nz-campbell-is-motu-ihupuku-topo-50-map-sheets/
CAMPBELL_ISLAND_SHEETS: dict[str, LookupSheet] = {
    "CM01": LookupSheet(Point(x=3_497_000, y=4_195_000)),  # Campbell Island
}

# The Antipodes Island and Bounty Islands Topo25 mapsheets (EPSG:3790, NZGD2000 / Antipodes Islands TM 2000),
# 1:25k sheets (12,000m x 18,000m), far apart and not aligned to a common grid.
# Reference: NZ Antipodes and Bounty Is Topo 25 Map Sheets, https://data.linz.govt.nz/layer/50972-nz-antipodes-and-bounty-is-topo-25-map-sheets/
ANTIPODES_BOUNTY_ISLANDS_SHEETS: dict[str, LookupSheet] = {
    "AI01": LookupSheet(Point(x=3_478_000, y=4_503_000), scale=25_000),  # Antipodes Island
    "BI01": LookupSheet(Point(x=3_497_000, y=4_717_000), scale=25_000),  # Bounty Islands
}

# The five Kermadec Islands Topo25 mapsheets (EPSG:3791, NZGD2000 / Raoul Island TM 2000),
# 1:25k sheets (12,000m x 18,000m), scattered rather than on a regular grid.
# KI02 (Meyer Islands) overlaps KI01 (Raoul Island); LDS names it "KI02ptKI01" but tile names use "KI02".
# Reference:
# https://data.linz.govt.nz/layer/50899-nz-kermadec-is-topo-25-map-sheets/
KERMADEC_ISLANDS_SHEETS: dict[str, LookupSheet] = {
    "KI01": LookupSheet(Point(x=3_501_000, y=6_771_000), scale=25_000),  # Raoul Island
    "KI02": LookupSheet(Point(x=3_509_000, y=6_771_000), scale=25_000),  # Meyer Islands
    "KI03": LookupSheet(Point(x=3_454_000, y=6_664_000), scale=25_000),  # Macauley Island
    "KI04": LookupSheet(Point(x=3_442_000, y=6_628_000), scale=25_000),  # Curtis Island
    "KI05": LookupSheet(Point(x=3_411_000, y=6_542_000), scale=25_000),  # Esperance Rock
}

LOOKUP_GRIDS: dict[int, dict[str, LookupSheet]] = {
    EpsgNumber.CITM_2000: CHATHAM_SHEETS,
    EpsgNumber.AKTM_2000: {**AUCKLAND_ISLANDS_SHEETS, **SNARES_ISLANDS_SHEETS},
    EpsgNumber.CATM_2000: CAMPBELL_ISLAND_SHEETS,
    EpsgNumber.AITM_2000: ANTIPODES_BOUNTY_ISLANDS_SHEETS,
    EpsgNumber.RITM_2000: KERMADEC_ISLANDS_SHEETS,
}
"""Map sheets of the grids that are looked up rather than calculated, by EPSG code"""

# Ranges of valid sheet columns for each mainland Topo50 sheet row. Keys are the row letters, and
# values are ranges between which there are valid sheets. For example "AS": [(21, 22), (24, 24)]
# means the valid sheets in row AS are AS21, AS22, and AS24.
# "CI" is deliberately absent: it's one of the mainland grid's three missing row codes, reserved
# for the Chatham Islands map sheets (see `CHATHAM_SHEET_ORIGINS`).
SHEET_RANGES: dict[str, list[tuple[int, int]]] = {
    "AS": [(21, 22), (24, 24)],
    "AT": [(23, 26)],
    "AU": [(24, 29)],
    "AV": [(24, 30)],
    "AW": [(25, 32)],
    "AX": [(27, 33)],
    "AY": [(28, 35)],
    "AZ": [(28, 36)],
    "BA": [(29, 37)],
    "BB": [(30, 37)],
    "BC": [(30, 38), (40, 41)],
    "BD": [(31, 46)],
    "BE": [(31, 46)],
    "BF": [(30, 45)],
    "BG": [(29, 45)],
    "BH": [(28, 44)],
    "BJ": [(27, 43)],
    "BK": [(28, 40)],
    "BL": [(28, 40)],
    "BM": [(23, 25), (32, 39)],
    "BN": [(22, 29), (32, 38)],
    "BP": [(22, 37)],
    "BQ": [(21, 36)],
    "BR": [(19, 30), (32, 34)],
    "BS": [(19, 29)],
    "BT": [(18, 28)],
    "BU": [(16, 27)],
    "BV": [(15, 27)],
    "BW": [(14, 26)],
    "BX": [(12, 26)],
    "BY": [(10, 26)],
    "BZ": [(8, 23)],
    "CA": [(7, 22)],
    "CB": [(6, 20)],
    "CC": [(5, 20)],
    "CD": [(4, 19)],
    "CE": [(4, 18)],
    "CF": [(4, 17)],
    "CG": [(4, 16)],
    "CH": [(5, 14)],
    "CJ": [(7, 11)],
    "CK": [(7, 9)],
}


def is_known_mapsheet(sheet_code: str) -> bool:
    """Check whether a mainland Topo50 sheet code is within the known sheet ranges.

    Args:
        sheet_code: topo 50 map sheet code eg "CG10"

    Returns:
        True if `sheet_code` is a real mainland map sheet, False otherwise.

    See:
        `SHEET_RANGES`
    """
    row = sheet_code[:2]
    try:
        column = int(sheet_code[2:4])
    except ValueError:
        return False
    ranges = SHEET_RANGES.get(row)
    if ranges is None:
        return False
    return any(low <= column <= high for low, high in ranges)


def get_bounds_from_name(tile_name: str, target_epsg: int = EpsgNumber.NZTM_2000) -> Bounds:
    """Get the origin coordinates and size of the tile from its name.

    Args:
        tile_name: the tile name as `sheetCode_gridSize_tileId`
        target_epsg: EPSG code of the mapsheet grid for the tile, either
            `EpsgNumber.NZTM_2000` (2193) or one of the `LOOKUP_GRIDS` (Chatham and offshore islands)

    Returns:
        a `Bounds` object
    """
    sheet_code = tile_name.split("_")[0]

    if target_epsg == EpsgNumber.NZTM_2000:
        origin = get_mapsheet_offset(sheet_code)
        sheet_size = Size(SHEET_WIDTH, SHEET_HEIGHT)
    elif target_epsg in LOOKUP_GRIDS:
        sheet = get_lookup_sheet(sheet_code, target_epsg)
        origin = sheet.origin
        sheet_size = get_sheet_size(sheet)
    else:
        raise ValueError(
            f"Unsupported target EPSG:{target_epsg} for mapsheet lookup. "
            f"Supported: {EpsgNumber.NZTM_2000}, {', '.join(str(epsg) for epsg in LOOKUP_GRIDS)}"
        )

    # check for 50k imagery, ie the whole sheet
    if re.match(r"^[A-Z]{2}\d{2}$", tile_name):
        return Bounds(Point(x=origin.x, y=origin.y), sheet_size)

    name_parts = tile_name.split("_")
    # should be in [10_000, 5_000, 2_000, 1_000, 500]
    grid_size = int(name_parts[1])

    x = int(name_parts[2][-2:])
    y = int(name_parts[2][:2])
    if grid_size == 500:
        x = int(name_parts[2][-3:])
        y = int(name_parts[2][:3])

    tile_offset = get_tile_offset(grid_size=grid_size, x=x, y=y)
    return Bounds(
        Point(x=origin.x + tile_offset.point.x, y=origin.y - tile_offset.point.y),
        Size(tile_offset.size.width, tile_offset.size.height),
    )


def get_mapsheet_offset(sheet_code: str) -> Point:
    """Convert a mapsheet code into the origin point for the mapsheet

    Args:
        sheet_code: topo 50 map sheet code eg "CG10"

    Returns:
        Point: The top left point of the mapsheet

    Raises:
        ValueError: if `sheet_code` is not a known mainland map sheet.

    Example:
        >>> get_mapsheet_offset("CG10")
        Point(x=1228000, y=4866000)
    """
    if not is_known_mapsheet(sheet_code):
        raise ValueError(f"Unknown mainland map sheet: {sheet_code}")

    # from a mapsheet of "CG10", Y offset is "CG", X offset is 10
    # Y:"CG" x:"10"
    x = int(sheet_code[2:4])  # x = 10

    ms = sheet_code[:2]  # 'CG'
    # position difference of "S" and "A" as mapsheets start at "AS"
    base_y_offset = CHAR_S - CHAR_A
    # "C" -> C:67 - A:65 = 2 * 26 (Mapsheet codes A-Z)
    first_letter_offset = (charcodeat(ms, 0) - CHAR_A) * 26
    # "G" -> G:71 - A:65 = 6
    second_letter_offset = charcodeat(ms, 1) - CHAR_A

    y = first_letter_offset + second_letter_offset - base_y_offset

    # There are three missing map sheets
    if ms > "CI":
        y -= 3
    elif ms > "BO":
        y -= 2
    elif ms > "BI":
        y -= 1

    return Point(x=SHEET_WIDTH * x + SHEET_ORIGIN_LEFT, y=SHEET_ORIGIN_TOP - SHEET_HEIGHT * y)


def get_lookup_sheet(sheet_code: str, target_epsg: int) -> LookupSheet:
    """Look up a map sheet in one of the `LOOKUP_GRIDS` (Chatham and offshore islands).

    Args:
        sheet_code: map sheet code eg "CI06", only the first 4 characters are used
        target_epsg: EPSG code of the grid, eg `EpsgNumber.CITM_2000`

    Returns:
        the `LookupSheet`, with its top left point in the grid's CRS

    Raises:
        ValueError: if `sheet_code` is not a sheet of that grid.

    Example:
        >>> get_lookup_sheet("CI06", EpsgNumber.CITM_2000).origin
        Point(x=3506000, y=5104000)
    """
    sheets = LOOKUP_GRIDS[target_epsg]
    sheet = sheets.get(sheet_code[:4])
    if sheet is None:
        raise ValueError(f"Unknown map sheet {sheet_code} for EPSG:{target_epsg}. Known sheets: {sorted(sheets)}")
    return sheet


def get_sheet_size(sheet: LookupSheet) -> Size:
    """Get the size of a map sheet from its scale.

    Args:
        sheet: the map sheet

    Returns:
        24,000m x 36,000m for Topo50 (1:50k) sheets, 12,000m x 18,000m for Topo25 (1:25k) sheets

    Example:
        >>> get_sheet_size(LookupSheet(Point(0, 0), scale=25_000))
        Size(width=12000.0, height=18000.0)
    """
    scale = sheet.scale / GRID_SIZE_MAX
    return Size(width=SHEET_WIDTH * scale, height=SHEET_HEIGHT * scale)


def get_tile_offset(grid_size: int, x: int, y: int) -> Bounds:
    """Get the tile offset from its coordinate and the grid size

    Args:
        grid_size: a size in [10_000, 5_000, 2_000, 1_000, 500]
        x: upper left coordinate x
        y: upper left coordinate y

    Returns:
        a `Bounds` object
    """
    scale = grid_size / GRID_SIZE_MAX
    offset_x = SHEET_WIDTH * scale
    offset_y = SHEET_HEIGHT * scale
    return Bounds(Point(x=(x - 1) * offset_x, y=(y - 1) * offset_y), Size(width=offset_x, height=offset_y))
