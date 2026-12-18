import json
import os
from decimal import Decimal
from typing import Any, NotRequired, TypedDict

import ulid
from geoprocessor_common.data_type import DataType
from geoprocessor_common.files import checksum
from geoprocessor_common.files.files_helper import ContentType
from geoprocessor_common.files.fs import exists, read, write
from geoprocessor_raster.stac.capture_area import generate_capture_area
from geoprocessor_raster.stac.collection_context import CollectionContext
from geoprocessor_raster.stac.constants import (
    ANCILLARY_NEAR_INFRARED_AERIAL_PHOTOS,
    BASEMAPS_API_KEY,
    BASEMAPS_LINK_URL,
    BASEMAPS_TILES_URL,
    INTENSITY,
    NEAR_INFRARED_AERIAL_PHOTOS,
    NEAR_INFRARED_SATELLITE_IMAGERY,
)
from geoprocessor_stac.asset import AssetDict
from geoprocessor_stac.base_collection import CollectionDict, LinzCollectionFields, STACCollection
from geoprocessor_stac.json_codec import dict_to_json_bytes
from geoprocessor_stac.link import LinkDict
from geoprocessor_stac.util.stac_extensions import StacExtensions
from linz_logger import get_log
from shapely import to_geojson
from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

NEAR_INFRARED_CATEGORIES = {
    ANCILLARY_NEAR_INFRARED_AERIAL_PHOTOS,
    NEAR_INFRARED_AERIAL_PHOTOS,
    NEAR_INFRARED_SATELLITE_IMAGERY,
}
UINT16_CATEGORIES = {*NEAR_INFRARED_CATEGORIES, INTENSITY}
CAPTURE_AREA_FILE_NAME = "capture-area.geojson"
CAPTURE_DATES_FILE_NAME = "capture-dates.geojson"
WARN_NO_PUBLISHED_CAPTURE_AREA = "no_published_capture_area"


class ImageryCollectionFields(
    LinzCollectionFields, total=False
):  # pylint: disable=inherit-non-class  # pylint does not see a TypedDict(...) call as a class
    """The fields an ImageryCollection gives `STACCollection`, to go before `created` and `updated`."""

    gsd: float


_ImageryLinzFields = TypedDict("_ImageryLinzFields", {"linz:event_name": str, "linz:historic_survey_number": str}, total=False)


class ImageryCollectionDict(
    CollectionDict, _ImageryLinzFields
):  # pylint: disable=inherit-non-class  # pylint does not see a TypedDict(...) call as a class
    """A raster Collection: the shared Collection fields, with `gsd`, the 16-bit `data_type` and the
    `linz:*` fields only raster has."""

    gsd: float
    data_type: NotRequired[str]


_WmtsFields = TypedDict("_WmtsFields", {"wmts:layer": str, "wmts:encoding": str})


class WmtsLinkDict(
    LinkDict, _WmtsFields
):  # pylint: disable=inherit-non-class,duplicate-bases  # pylint does not see a TypedDict(...) call as a class
    """A Basemaps WMTS link (https://github.com/stac-extensions/web-map-links)."""


class ImageryCollection(STACCollection):
    stac: ImageryCollectionDict
    gsd: Decimal
    capture_area: dict[str, Any] | None = None
    publish_capture_area = True

    def __init__(
        self,
        context: CollectionContext,
        created_datetime: str,
        updated_datetime: str,
    ) -> None:
        if not context.collection_id:
            context.collection_id = str(ulid.ULID())
        fields: ImageryCollectionFields = {
            "linz:lifecycle": context.lifecycle,
            "linz:geospatial_category": context.category,
            "linz:region": context.region,
            "linz:security_classification": "unclassified",
            "linz:slug": context.linz_slug,
            "gsd": float(context.gsd),
        }
        super().__init__(context.collection_id, created_datetime, updated_datetime, fields=fields)

        self.gsd = context.gsd

        # Only include data_type for `UINT16` categories that stay 16-bit (near-infrared imagery and intensity),
        # other `UINT16` sources are rescaled to 8-bit (WEBP)
        if context.data_type == DataType.UINT16 and context.category in UINT16_CATEGORIES:
            self.stac["data_type"] = context.data_type.value

        # Optional metadata - if not provided, the field will not be added to the Collection
        if event_name := context.event_name:
            self.stac["linz:event_name"] = event_name
        if geographic_description := context.geographic_description:
            self.stac["linz:geographic_description"] = geographic_description
        if historic_survey_number := context.historic_survey_number:
            self.stac["linz:historic_survey_number"] = historic_survey_number

        self.add_providers(context.providers)

    @classmethod
    def from_file(cls, path: str, load_capture_area: bool = True) -> "ImageryCollection":
        """Load an ImageryCollection object from a STAC Collection file.

        Args:
            path: The path to the STAC Collection file to load.
            load_capture_area: Whether to load the capture area from a separate file.

        Returns:
            The ImageryCollection loaded from the file.
        """
        collection = super().from_file(path)
        if load_capture_area:
            capture_area_path = os.path.join(os.path.dirname(path), CAPTURE_AREA_FILE_NAME)
            # Some published datasets may not have a capture-area.geojson file (TDE-988)
            if exists(capture_area_path):
                collection.capture_area = json.loads(read(capture_area_path))
            else:
                collection.publish_capture_area = False
        return collection

    def update(self, context: CollectionContext, updated_datetime: str) -> None:
        """Update the Collection with new metadata.

        Args:
            context: The context containing the updated metadata.
            updated_datetime: The updated datetime of the Collection.
        """
        self.stac["gsd"] = float(context.gsd)
        # Only include data_type for `UINT16` categories that stay 16-bit (near-infrared imagery and intensity),
        # other `UINT16` sources are rescaled to 8-bit (WEBP)
        if context.data_type == DataType.UINT16 and context.category in UINT16_CATEGORIES:
            self.stac["data_type"] = context.data_type.value
        else:
            self.stac.pop("data_type", None)
        self.stac["linz:security_classification"] = "unclassified"
        if context.lifecycle:
            self.stac["linz:lifecycle"] = context.lifecycle
        if context.category:
            self.stac["linz:geospatial_category"] = context.category
        if context.region:
            self.stac["linz:region"] = context.region
        if context.producers or context.licensors:
            self.stac["providers"] = []
            self.add_providers(context.providers)

        # Optional metadata - if not provided, the field will be removed from the Collection
        if context.geographic_description:
            self.stac["linz:geographic_description"] = context.geographic_description
        else:
            self.stac.pop("linz:geographic_description", None)
        if context.event_name:
            self.stac["linz:event_name"] = context.event_name
        else:
            self.stac.pop("linz:event_name", None)
        if context.historic_survey_number:
            self.stac["linz:historic_survey_number"] = context.historic_survey_number
        else:
            self.stac.pop("linz:historic_survey_number", None)

        self.stac["updated"] = updated_datetime
        self.gsd = context.gsd

    def add_capture_area(
        self, polygons: list[BaseGeometry], target: str, description: str, artifact_target: str = "/tmp"
    ) -> None:
        """Add the capture area of the Collection.
        If the Collection is an update of a published dataset, and the capture area has not been supplied,
        the existing capture area will be merged with the new one.
        The `href` or path of the capture-area.geojson is always set as the relative `./capture-area.geojson`

        Args:
            polygons: list of BaseGeometries
            target: location where the capture-area.geojson file will be saved
            description: description of the capture area
            artifact_target: location where the capture-area.geojson artifact file will be saved.
            This is useful for Argo Workflow in order to expose the file to the user for testing/validation purpose.
        """
        # If published dataset does not have a capture-area,
        # system should skip its creation as it may miss existing Item footprints
        if not self.publish_capture_area:
            get_log().warn(
                f"{WARN_NO_PUBLISHED_CAPTURE_AREA}: a new capture-area can't be generated.",
            )
            return
        # If published dataset with a capture-area update, merge the existing capture area with the new one
        if self.capture_area and self.capture_area.get("geometry"):
            polygons.append(shape(self.capture_area["geometry"]))
        # The GSD is measured in meters (e.g., `0.3m`)
        capture_area_document = generate_capture_area(polygons, self.gsd)
        capture_area_content: bytes = dict_to_json_bytes(capture_area_document)
        file_checksum = checksum.multihash_as_hex(capture_area_content)
        capture_area: AssetDict = {
            "href": f"./{CAPTURE_AREA_FILE_NAME}",
            "title": "Capture area",
            "description": description,
            "type": ContentType.GEOJSON,
            "roles": ["metadata"],
            "file:checksum": file_checksum,
            "file:size": len(capture_area_content),
        }
        self.stac.setdefault("assets", {})["capture_area"] = capture_area

        # Save `capture-area.geojson` in target
        write(
            os.path.join(target, CAPTURE_AREA_FILE_NAME),
            capture_area_content,
            content_type=ContentType.GEOJSON.value,
        )

        # Save `capture-area.geojson` as artifact for Argo UI
        write(os.path.join(artifact_target, CAPTURE_AREA_FILE_NAME), capture_area_content)

        self.add_extension(StacExtensions.file.value)

    def add_capture_dates(self, source_directory: str) -> None:
        """Add the capture dates metadata file for the National 1m DEM dataset.
        The `href` or path of capture-dates.geojson is always set as the relative `./capture-dates.geojson`

        Args:
            source_directory: the location of the capture-dates.geojson file to be linked
        """

        capture_dates_content = read(os.path.join(source_directory, CAPTURE_DATES_FILE_NAME))
        file_checksum = checksum.multihash_as_hex(capture_dates_content)
        capture_dates: AssetDict = {
            "href": f"./{CAPTURE_DATES_FILE_NAME}",
            "title": "Capture dates",
            "description": "Boundaries of individual surveys or flight runs that make up the overall collection with "
            "the data collection dates, data source links and other associated metadata, such as producers and licensors, "
            "where available. Excludes nodata areas in the source data. Geometries are simplified.",
            "type": ContentType.GEOJSON,
            "roles": ["metadata"],
            "file:checksum": file_checksum,
            "file:size": len(capture_dates_content),
        }
        self.stac.setdefault("assets", {})["capture_dates"] = capture_dates

    @staticmethod
    def is_basemaps_link(link: LinkDict) -> bool:
        """Return True if the link is one that add_basemaps_links() creates."""
        rel = link.get("rel")
        href = link.get("href", "")
        return rel in ("xyz", "wmts") or (rel == "related" and href.startswith(f"{BASEMAPS_LINK_URL}/"))

    def add_basemaps_links(self) -> None:
        """Add or update the Basemaps links and add the web-map-links extension if needed.

        All Basemaps links go straight after the root/self links, above the item links,
        so they're easy to find in the JSON: the viewer link first, then XYZ and WMTS.
        """
        layer = self.stac["linz:slug"].replace("_", "-")
        links = [link for link in self.stac["links"] if not self.is_basemaps_link(link)]

        insert_at = 0
        for index, link in enumerate(links):
            if link.get("rel") in ("root", "self"):
                insert_at = index + 1

        wmts_links: list[WmtsLinkDict] = [
            {
                "rel": "wmts",
                "type": "application/xml",
                "href": f"{BASEMAPS_TILES_URL}/{layer}/WebMercatorQuad/WMTSCapabilities.xml?api={BASEMAPS_API_KEY}",
                "wmts:layer": layer,
                "wmts:encoding": "rest",
                "title": "Basemaps WMTS (WebMercatorQuad)",
            },
            {
                "rel": "wmts",
                "type": "application/xml",
                "href": f"{BASEMAPS_TILES_URL}/{layer}/NZTM2000Quad/WMTSCapabilities.xml?api={BASEMAPS_API_KEY}",
                "wmts:layer": layer,
                "wmts:encoding": "rest",
                "title": "Basemaps WMTS (NZTM2000Quad)",
            },
        ]
        links[insert_at:insert_at] = [
            {
                "rel": "related",
                "href": f"{BASEMAPS_LINK_URL}/{layer}",
                "type": "text/html",
                "title": "View in LINZ Basemaps",
            },
            {
                "rel": "xyz",
                "href": f"{BASEMAPS_TILES_URL}/{layer}/WebMercatorQuad/{{z}}/{{x}}/{{y}}.webp?api={BASEMAPS_API_KEY}",
                "type": "image/webp",
                "title": "Basemaps XYZ (WebMercatorQuad)",
            },
            *wmts_links,
        ]
        self.stac["links"] = links

        self.add_extension(StacExtensions.web_map_links.value)

    def remove_item_geometry_from_capture_area(self, item: dict[str, Any]) -> None:
        """Remove the geometry of an Item from the capture area of the Collection.
        The Item's geometry, usually tile shape (covering total or more of the footprint),
        is removed from the capture area in case of the resupplied Item footprint is not covering the former Item's footprint.

        Args:
            item: an Item to remove from the capture area
        """
        if not self.capture_area:
            get_log().warn(
                WARN_NO_PUBLISHED_CAPTURE_AREA,
            )
            return
        item_geometry = shape(item["geometry"])
        capture_area_geometry = shape(self.capture_area["geometry"])
        updated_capture_area_geometry = capture_area_geometry.difference(item_geometry)
        self.capture_area["geometry"] = json.loads(to_geojson(updated_capture_area_geometry))
