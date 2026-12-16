import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TypedDict

from geoprocessor_common.files.fs import read
from geoprocessor_stac.base_item import STACItem
from geoprocessor_stac.util.stac_extensions import StacExtensions

STACAsset = TypedDict("STACAsset", {"href": str, "file:checksum": str, "created": str, "updated": str})

STACProcessingSoftwareGdal = TypedDict(
    "STACProcessingSoftwareGdal", {"gdal": str, "geoprocessor-raster": str, "linz/geoprocessor": str}
)
"""STAC Processing extension LINZ specific fields for a raster asset produced by GDAL"""

STACProcessingSoftwarePdal = TypedDict(
    "STACProcessingSoftwarePdal", {"pdal": str, "geoprocessor-pointcloud": str, "linz/geoprocessor": str}
)
"""STAC Processing extension LINZ specific fields for a point cloud asset produced by PDAL"""

type STACProcessingSoftware = STACProcessingSoftwareGdal | STACProcessingSoftwarePdal
"""An Item names the one software that produced its asset, so these are alternatives rather than
optional fields: a raster Item carries `gdal` and a point cloud Item carries `pdal`, never both
and never neither.
"""


@dataclass(frozen=True)
class STACProcessingPackage(ABC):
    """The software that produced an asset, and the geoprocessor package that ran it."""

    software_version: str
    """version of the external software used by geoprocessor"""
    package_version: str
    """version of the geoprocessor package that ran the software"""

    @abstractmethod
    def to_stac_software(self, commit_url: str) -> STACProcessingSoftware:
        """The `processing:software` fields, with `commit_url` as the `linz/geoprocessor` version."""


STACProcessing = TypedDict(
    "STACProcessing",
    {
        "processing:datetime": str,
        "processing:software": STACProcessingSoftware,
        "processing:version": str,
    },
)
"""Some of the STAC processing extension fields are not declared in this TypedDict 
(https://github.com/stac-extensions/processing?tab=readme-ov-file#fields)
"""


class ImageryItem(STACItem):
    def __init__(self, id_: str, stac_asset: STACAsset, stac_processing: STACProcessing) -> None:
        super().__init__(id_, stac_asset["created"])
        self.stac["properties"]["updated"] = stac_asset["updated"]
        self.add_asset("visual", {**stac_asset, "type": "image/tiff; application=geotiff; profile=cloud-optimized"})
        self.update_processing(stac_processing)

    @classmethod
    def from_file(cls, file_name: str) -> "ImageryItem":
        """Load a published ImageryItem, e.g. to re-supply it. Its content is kept as it is in the file.

        Args:
            file_name: The s3 URL or local path of the file to load.

        Returns:
            ImageryItem: The new ImageryItem.
        """
        file_content = read(file_name)
        stac_from_file = json.loads(file_content.decode("UTF-8"))
        if (bbox := stac_from_file.get("bbox")) is not None:
            stac_from_file["bbox"] = tuple(bbox)
        new_item = cls.__new__(cls)
        new_item.stac = stac_from_file
        return new_item

    def update_checksum_related_metadata(self, file_content_checksum: str, stac_processing_data: STACProcessing) -> None:
        """Set the assets.visual.file:checksum attribute if it has changed.
        If the checksum has changed, this also updates the following attributes:
            assets.visual.updated
            properties.updated
            properties.processing:datetime
            properties.processing:software
            properties.processing:version

        Also adds the Processing Extension reference to stac_extensions if missing.

        Args:
            file_content_checksum (str): the new checksum
            stac_processing_data (STACProcessing): new data for the STAC processing extension attributes for this asset/item
        """
        if file_content_checksum != self.stac["assets"]["visual"]["file:checksum"]:
            self.stac["assets"]["visual"]["file:checksum"] = file_content_checksum
            self.stac["assets"]["visual"]["updated"] = stac_processing_data["processing:datetime"]
            self.update_properties({**stac_processing_data, "updated": stac_processing_data["processing:datetime"]})

        if (
            any(key.startswith("processing:") for key in self.stac["properties"])
            and StacExtensions.processing.value not in self.stac["stac_extensions"]
        ):
            # update the item updated date
            self.add_extension(StacExtensions.processing.value)
            self.stac["properties"]["updated"] = stac_processing_data["processing:datetime"]
