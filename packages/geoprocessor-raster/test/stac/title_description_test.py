"""Tests for the raster Collection title and description wording."""

from decimal import Decimal

import pytest
from geoprocessor_common.data_type import DataType
from geoprocessor_raster.stac.collection import ImageryCollection
from geoprocessor_raster.stac.collection_settings import RasterCollectionSettings
from geoprocessor_raster.stac.title_description import MissingMetadataError, make_description, make_title
from geoprocessor_raster.testing.helpers import any_epoch_datetime_string, fake_linz_slug
from pytest import mark, param
from pytest_subtests import SubTests

# `make_title()` and `make_description()` TESTS


@mark.parametrize(
    "context,expected_title,expected_description",
    [
        param(
            RasterCollectionSettings(
                category="rural-aerial-photos",
                domain="land",
                region="hawkes-bay",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("0.3"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
            ),
            "Hawke's Bay 0.3m Rural Aerial Photos (2023)",
            "Orthophotography within the Hawke's Bay region captured in the 2023 flying season.",
            id="Aerial Imagery",
        ),
        param(
            RasterCollectionSettings(
                category="dem",
                domain="land",
                region="hawkes-bay",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("0.3"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
            ),
            "Hawke's Bay LiDAR 0.3m DEM (2023)",
            "Digital Elevation Model within the Hawke's Bay region captured in 2023.",
            id="DEM",
        ),
        param(
            RasterCollectionSettings(
                category="dsm",
                domain="land",
                region="hawkes-bay",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("0.3"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
            ),
            "Hawke's Bay LiDAR 0.3m DSM (2023)",
            "Digital Surface Model within the Hawke's Bay region captured in 2023.",
            id="DSM",
        ),
        param(
            RasterCollectionSettings(
                category="satellite-imagery",
                domain="land",
                region="hawkes-bay",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("0.3"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
            ),
            "Hawke's Bay 0.3m Satellite Imagery (2023)",
            "Satellite imagery within the Hawke's Bay region captured in 2023.",
            id="Satellite",
        ),
        param(
            RasterCollectionSettings(
                category="near-infrared-satellite-imagery",
                domain="land",
                region="hawkes-bay",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("0.3"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
            ),
            "Hawke's Bay 0.3m Near-Infrared Satellite Imagery (2023)",
            "Near-infrared satellite imagery within the Hawke's Bay region captured in 2023.",
            id="Near-Infrared Satellite",
        ),
        param(
            RasterCollectionSettings(
                category="near-infrared-aerial-photos",
                domain="land",
                region="hawkes-bay",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("0.3"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
            ),
            "Hawke's Bay 0.3m Near-Infrared Aerial Photos (2023)",
            "Near-infrared orthophotography within the Hawke's Bay region captured in the 2023 flying season.",
            id="Near-Infrared Aerial",
        ),
        param(
            RasterCollectionSettings(
                category="scanned-aerial-photos",
                domain="land",
                region="hawkes-bay",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("0.3"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
                historic_survey_number="SNC8844",
            ),
            "Hawke's Bay 0.3m SNC8844 (2023)",
            "Scanned aerial imagery within the Hawke's Bay region captured in 2023.",
            id="Historical imagery",
        ),
        param(
            RasterCollectionSettings(
                category="rural-aerial-photos",
                domain="land",
                region="hawkes-bay",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("0.3"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
                geographic_description="Ponsonby",
            ),
            "Ponsonby 0.3m Rural Aerial Photos (2023)",
            "Orthophotography within the Hawke's Bay region captured in the 2023 flying season.",
            id="Geographic description",
        ),
        param(
            RasterCollectionSettings(
                category="rural-aerial-photos",
                domain="land",
                region="hawkes-bay",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("0.3"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
                geographic_description="Hawke's Bay Cyclone Gabrielle",
                event_name="Cyclone Gabrielle",
            ),
            "Hawke's Bay Cyclone Gabrielle 0.3m Rural Aerial Photos (2023)",
            "Orthophotography within the Hawke's Bay region captured in the 2023 flying season, \
published as a record of the Cyclone Gabrielle event.",
            id="Event Imagery",
        ),
        param(
            RasterCollectionSettings(
                category="dsm",
                domain="land",
                region="hawkes-bay",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("0.3"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
                geographic_description="Hawke's Bay Cyclone Gabrielle",
                event_name="Cyclone Gabrielle",
            ),
            "Hawke's Bay Cyclone Gabrielle LiDAR 0.3m DSM (2023)",
            "Digital Surface Model within the Hawke's Bay region captured in 2023, "
            "published as a record of the Cyclone Gabrielle event.",
            id="Event Elevation",
        ),
        param(
            RasterCollectionSettings(
                category="satellite-imagery",
                domain="land",
                region="hawkes-bay",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("0.3"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
                geographic_description="Hawke's Bay Cyclone Gabrielle",
                event_name="Cyclone Gabrielle",
            ),
            "Hawke's Bay Cyclone Gabrielle 0.3m Satellite Imagery (2023)",
            "Satellite imagery within the Hawke's Bay region captured in 2023, "
            "published as a record of the Cyclone Gabrielle event.",
            id="Event Satellite",
        ),
        param(
            RasterCollectionSettings(
                category="dsm",
                domain="land",
                region="hawkes-bay",
                lifecycle="preview",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("0.3"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
            ),
            "Hawke's Bay LiDAR 0.3m DSM (2023) - Preview",
            "Digital Surface Model within the Hawke's Bay region captured in 2023.",
            id="Preview DSM",
        ),
        param(
            RasterCollectionSettings(
                category="rural-aerial-photos",
                domain="land",
                region="hawkes-bay",
                lifecycle="ongoing",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("0.3"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
            ),
            "Hawke's Bay 0.3m Rural Aerial Photos (2023) - Draft",
            "Orthophotography within the Hawke's Bay region captured in the 2023 flying season.",
            id="Draft",
        ),
        param(
            RasterCollectionSettings(
                category="rural-aerial-photos",
                domain="land",
                region="hawkes-bay",
                lifecycle="ongoing",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("0.3"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
                add_title_suffix=False,
            ),
            "Hawke's Bay 0.3m Rural Aerial Photos (2023)",
            "Orthophotography within the Hawke's Bay region captured in the 2023 flying season.",
            id="No title suffix",
        ),
        param(
            RasterCollectionSettings(
                category="rural-aerial-photos",
                domain="land",
                region="hawkes-bay",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("0.3"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
                geographic_description="",
                event_name="",
            ),
            "Hawke's Bay 0.3m Rural Aerial Photos (2023)",
            "Orthophotography within the Hawke's Bay region captured in the 2023 flying season.",
            id="Empty optional",
        ),
        param(
            RasterCollectionSettings(
                category="dem-hillshade",
                domain="land",
                region="new-zealand",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("8"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
                geographic_description="",
                event_name="",
            ),
            "New Zealand 8m DEM Hillshade",
            "Hillshade generated from the New Zealand Contour-Derived 8m DEM using GDAL’s "
            "default hillshading parameters of 315˚ azimuth and 45˚ elevation angle.",
            id="8m DEM Hillshade",
        ),
        param(
            RasterCollectionSettings(
                category="dem-hillshade-igor",
                domain="land",
                region="new-zealand",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("8"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
                geographic_description="",
                event_name="",
            ),
            "New Zealand 8m DEM Hillshade - Igor",
            "Hillshade generated from the New Zealand Contour-Derived 8m DEM using the -igor option in GDAL. "
            "This renders a softer hillshade that tries to minimize effects on other map features.",
            id="8m DEM Hillshade Igor",
        ),
        param(
            RasterCollectionSettings(
                category="dsm-hillshade",
                domain="land",
                region="new-zealand",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("1"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
                geographic_description="",
                event_name="",
            ),
            "New Zealand 1m DSM Hillshade",
            "Hillshade generated from the New Zealand LiDAR 1m DSM using GDAL’s "
            "default hillshading parameters of 315˚ azimuth and 45˚ elevation angle.",
            id="1m DSM Hillshade",
        ),
        param(
            RasterCollectionSettings(
                category="dsm-hillshade-igor",
                domain="land",
                region="new-zealand",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("1"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
                geographic_description="",
                event_name="",
            ),
            "New Zealand 1m DSM Hillshade - Igor",
            "Hillshade generated from the New Zealand LiDAR 1m DSM using the -igor option in GDAL. "
            "This renders a softer hillshade that tries to minimize effects on other map features.",
            id="1m DSM Hillshade Igor",
        ),
        param(
            RasterCollectionSettings(
                category="dem-hillshade",
                domain="land",
                region="new-zealand",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("1"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
                geographic_description="",
                event_name="",
            ),
            "New Zealand 1m DEM Hillshade",
            "Hillshade generated from the New Zealand LiDAR 1m DEM "
            "using GDAL’s default hillshading parameters of 315˚ azimuth and 45˚ elevation angle.",
            id="1m DEM Hillshade",
        ),
        param(
            RasterCollectionSettings(
                category="dem-hillshade-igor",
                domain="land",
                region="new-zealand",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("1"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
                geographic_description="",
                event_name="",
            ),
            "New Zealand 1m DEM Hillshade - Igor",
            "Hillshade generated from the New Zealand LiDAR 1m DEM "
            "using the -igor option in GDAL. This renders a softer hillshade that tries to "
            "minimize effects on other map features.",
            id="1m DEM Hillshade Igor",
        ),
        param(
            RasterCollectionSettings(
                category="dem-hillshade",
                domain="land",
                region="new-zealand",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("0.25"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
                geographic_description="",
                event_name="",
            ),
            "New Zealand 0.25m DEM Hillshade",
            "Hillshade generated from the New Zealand LiDAR 0.25m DEM "
            "using GDAL’s default hillshading parameters of 315˚ azimuth and 45˚ elevation angle.",
            id="0.25m DEM Hillshade",
        ),
        param(
            RasterCollectionSettings(
                category="dem",
                domain="coastal",
                region="bay-of-plenty",
                geographic_description="Tauranga",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("1"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
            ),
            "Bay of Plenty - Tauranga Coastal LiDAR 1m DEM (2023)",
            "Coastal Digital Elevation Model within the Bay of Plenty region captured in 2023.",
            id="Coastal DEM",
        ),
        param(
            RasterCollectionSettings(
                category="intensity",
                domain="coastal",
                region="bay-of-plenty",
                geographic_description="Tauranga",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("2"),
                data_type=DataType.UINT16,
                collection_id="a-random-collection-id",
            ),
            "Bay of Plenty - Tauranga Coastal LiDAR 2m Intensity (2023)",
            "Coastal Intensity Raster within the Bay of Plenty region captured in 2023.",
            id="Coastal Intensity",
        ),
        param(
            RasterCollectionSettings(
                category="dem-hillshade",
                domain="coastal",
                region="new-zealand",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("1"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
                geographic_description="",
                event_name="",
            ),
            "New Zealand Coastal 1m DEM Hillshade",
            "Coastal Hillshade generated from the New Zealand LiDAR 1m DEM "
            "using GDAL’s default hillshading parameters of 315˚ azimuth and 45˚ elevation angle.",
            id="Coastal 1m DEM Hillshade",
        ),
        param(
            RasterCollectionSettings(
                category="dem-hillshade-igor",
                domain="coastal",
                region="new-zealand",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("1"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
                geographic_description="",
                event_name="",
            ),
            "New Zealand Coastal 1m DEM Hillshade - Igor",
            "Coastal Hillshade generated from the New Zealand LiDAR 1m DEM "
            "using the -igor option in GDAL. This renders a softer hillshade that tries to "
            "minimize effects on other map features.",
            id="Coastal 1m DEM Hillshade Igor",
        ),
        param(
            RasterCollectionSettings(
                category="ancillary-aerial-photos",
                domain="land",
                region="hawkes-bay",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("0.3"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
            ),
            "Hawke's Bay 0.3m Ancillary Aerial Photos (2023)",
            "Ancillary orthophotography within the Hawke's Bay region captured in the 2023 flying season.",
            id="Ancillary Aerial Photos",
        ),
        param(
            RasterCollectionSettings(
                category="ancillary-near-infrared-aerial-photos",
                domain="land",
                region="hawkes-bay",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("0.3"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
            ),
            "Hawke's Bay 0.3m Ancillary Near-Infrared Aerial Photos (2023)",
            "Ancillary near-infrared orthophotography within the Hawke's Bay region captured in the 2023 flying season.",
            id="Ancillary Near-Infrared Aerial Photos",
        ),
        param(
            RasterCollectionSettings(
                category="ancillary-aerial-photos",
                domain="land",
                region="hawkes-bay",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("0.3"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
                event_name="Cyclone Gabrielle",
            ),
            "Hawke's Bay Cyclone Gabrielle 0.3m Aerial Photos (2023)",
            "Orthophotography within the Hawke's Bay region captured in the 2023 flying season, "
            "published as a record of the Cyclone Gabrielle event.",
            id="Ancillary Aerial Photos with Event",
        ),
        param(
            RasterCollectionSettings(
                category="ancillary-near-infrared-aerial-photos",
                domain="land",
                region="hawkes-bay",
                lifecycle="completed",
                linz_slug=fake_linz_slug(),
                gsd=Decimal("0.3"),
                data_type=DataType.UINT8,
                collection_id="a-random-collection-id",
                event_name="Cyclone Gabrielle",
            ),
            "Hawke's Bay Cyclone Gabrielle 0.3m Near-Infrared Aerial Photos (2023)",
            "Near-infrared orthophotography within the Hawke's Bay region captured in the 2023 flying season, "
            "published as a record of the Cyclone Gabrielle event.",
            id="Ancillary Near-Infrared Aerial Photos with Event",
        ),
    ],
)
def test_set_title_set_description(
    context: RasterCollectionSettings,
    expected_title: str,
    expected_description: str,
    subtests: SubTests,
) -> None:
    collection = ImageryCollection(context, any_epoch_datetime_string(), any_epoch_datetime_string())
    collection.update_extent(interval=["2022-12-31T11:00:00Z", "2023-12-30T11:00:00Z"])

    with subtests.test(msg="title"):
        collection.stac["title"] = make_title(collection.stac, context)
        assert collection.stac["title"] == expected_title
    with subtests.test(msg="description"):
        collection.stac["description"] = make_description(collection.stac, context)
        assert collection.stac["description"] == expected_description


def test_set_title_set_description_long_date(fake_collection_settings: RasterCollectionSettings, subtests: SubTests) -> None:
    fake_collection_settings.category = "rural-aerial-photos"
    fake_collection_settings.historic_survey_number = None
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    collection.update_extent(interval=["2022-12-31T11:00:00Z", "2024-12-30T11:00:00Z"])

    with subtests.test(msg="title"):
        collection.stac["title"] = make_title(collection.stac, fake_collection_settings)
        assert collection.stac["title"] == "Hawke's Bay 0.3m Rural Aerial Photos (2023-2024)"
    with subtests.test(msg="description"):
        collection.stac["description"] = make_description(collection.stac, fake_collection_settings)
        assert (
            collection.stac["description"]
            == "Orthophotography within the Hawke's Bay region captured in the 2023-2024 flying season."
        )


def test_get_title_historic_imagery_with_missing_number(fake_collection_settings: RasterCollectionSettings) -> None:
    fake_collection_settings.category = "scanned-aerial-photos"
    fake_collection_settings.historic_survey_number = None
    collection = ImageryCollection(fake_collection_settings, any_epoch_datetime_string(), any_epoch_datetime_string())
    collection.update_extent(interval=["2022-12-31T11:00:00Z", "2023-12-30T11:00:00Z"])
    with pytest.raises(MissingMetadataError) as excinfo:
        collection.stac["title"] = make_title(collection.stac, fake_collection_settings)

    assert "historic_survey_number" in str(excinfo.value)
