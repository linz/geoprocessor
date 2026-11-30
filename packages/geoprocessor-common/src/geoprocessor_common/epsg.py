from enum import IntEnum


class EpsgNumber(IntEnum):
    NZTM_2000 = 2193
    """New Zealand Transverse Mercator 2000"""
    WGS_1984 = 4326
    """World Geodetic System 1984"""
    CITM_2000 = 3793
    """Chatham Islands Transverse Mercator 2000"""
    NZVD_2016 = 7839
    """New Zealand Vertical Datum 2016"""
    AKTM_2000 = 3788
    """Auckland Islands Transverse Mercator 2000, also used for the Snares Islands"""
    CATM_2000 = 3789
    """Campbell Island Transverse Mercator 2000"""
    AITM_2000 = 3790
    """Antipodes Islands Transverse Mercator 2000, also used for the Bounty Islands"""
    RITM_2000 = 3791
    """Raoul Island Transverse Mercator 2000, used for the Kermadec Islands"""
