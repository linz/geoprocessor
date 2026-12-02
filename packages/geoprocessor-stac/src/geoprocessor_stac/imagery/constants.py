# CATEGORIES
ANCILLARY_AERIAL_PHOTOS = "ancillary-aerial-photos"
ANCILLARY_NEAR_INFRARED_AERIAL_PHOTOS = "ancillary-near-infrared-aerial-photos"
SCANNED_AERIAL_PHOTOS = "scanned-aerial-photos"
RURAL_AERIAL_PHOTOS = "rural-aerial-photos"
NEAR_INFRARED_AERIAL_PHOTOS = "near-infrared-aerial-photos"
SATELLITE_IMAGERY = "satellite-imagery"
NEAR_INFRARED_SATELLITE_IMAGERY = "near-infrared-satellite-imagery"
URBAN_AERIAL_PHOTOS = "urban-aerial-photos"
DEM = "dem"
DSM = "dsm"
DEM_HILLSHADE = "dem-hillshade"
DEM_HILLSHADE_IGOR = "dem-hillshade-igor"
DSM_HILLSHADE = "dsm-hillshade"
DSM_HILLSHADE_IGOR = "dsm-hillshade-igor"
INTENSITY = "intensity"

# DOMAINS
LAND = "land"
COASTAL = "coastal"

# BASEMAPS
BASEMAPS_TILES_URL = "https://basemaps.linz.govt.nz/v1/tiles"
BASEMAPS_API_KEY = "<API_KEY>"  # TODO: replace with developer key from Basemaps team
# Categories that have an equivalent Basemaps service (RGB imagery only, no near-infrared)
# TODO: confirm scanned and ancillary
BASEMAPS_CATEGORIES = {
    URBAN_AERIAL_PHOTOS,
    RURAL_AERIAL_PHOTOS,
    SATELLITE_IMAGERY,
    SCANNED_AERIAL_PHOTOS,
    ANCILLARY_AERIAL_PHOTOS,
}

DATA_CATEGORIES = {
    ANCILLARY_AERIAL_PHOTOS: "Ancillary Aerial Photos",
    ANCILLARY_NEAR_INFRARED_AERIAL_PHOTOS: "Ancillary Near-Infrared Aerial Photos",
    SCANNED_AERIAL_PHOTOS: "Scanned Aerial Photos",
    RURAL_AERIAL_PHOTOS: "Rural Aerial Photos",
    NEAR_INFRARED_AERIAL_PHOTOS: "Near-Infrared Aerial Photos",
    SATELLITE_IMAGERY: "Satellite Imagery",
    NEAR_INFRARED_SATELLITE_IMAGERY: "Near-Infrared Satellite Imagery",
    URBAN_AERIAL_PHOTOS: "Urban Aerial Photos",
    DEM: "DEM",
    DSM: "DSM",
    DEM_HILLSHADE: "DEM Hillshade",
    DEM_HILLSHADE_IGOR: "DEM Hillshade - Igor",
    DSM_HILLSHADE: "DSM Hillshade",
    DSM_HILLSHADE_IGOR: "DSM Hillshade - Igor",
    INTENSITY: "Intensity",
}

DATA_DOMAINS = {
    LAND: "",
    COASTAL: "Coastal",
}

HUMAN_READABLE_REGIONS = {
    "antarctica": "Antarctica",
    "auckland": "Auckland",
    "bay-of-plenty": "Bay of Plenty",
    "canterbury": "Canterbury",
    "gisborne": "Gisborne",
    "global": "Global",
    "hawkes-bay": "Hawke's Bay",
    "manawatu-whanganui": "Manawatū-Whanganui",
    "marlborough": "Marlborough",
    "nelson": "Nelson",
    "new-zealand": "New Zealand",
    "northland": "Northland",
    "otago": "Otago",
    "pacific-islands": "Pacific Islands",
    "southland": "Southland",
    "taranaki": "Taranaki",
    "tasman": "Tasman",
    "waikato": "Waikato",
    "wellington": "Wellington",
    "west-coast": "West Coast",
    "chatham-islands": "Chatham Islands",
    "offshore-islands": "Offshore Islands",
}

LIFECYCLE_SUFFIXES = {
    "preview": "- Preview",
    "ongoing": "- Draft",
}
