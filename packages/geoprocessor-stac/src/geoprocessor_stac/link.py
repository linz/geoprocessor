from enum import Enum
from typing import NotRequired, TypedDict

from geoprocessor_common.files import checksum
from geoprocessor_stac.util.media_type import StacMediaType


class Relation(str, Enum):
    """https://github.com/radiantearth/stac-spec/blob/master/commons/links.md#hierarchical-relations"""

    SELF = "self"
    ROOT = "root"
    PARENT = "parent"
    COLLECTION = "collection"
    ITEM = "item"
    DERIVED_FROM = "derived_from"
    """ https://github.com/radiantearth/stac-spec/blob/master/best-practices.md#derived-from-relation-derived_from"""

    def __str__(self) -> str:
        return self.value


LinkDict = TypedDict(
    "LinkDict",
    {"href": str, "rel": str, "type": str, "title": NotRequired[str], "file:checksum": NotRequired[str]},
)
"""A STAC Link Object. A product adds its own fields, e.g. `wmts:layer` on a raster Basemaps link."""


# pylint: disable=too-few-public-methods
class Link:
    """Represents a STAC Link Object (https://github.com/radiantearth/stac-spec/blob/master/commons/links.md#link-object).

    Attributes:
        path: A string that represents the actual link in the format of an URL.
        rel: `Relation` that represents the relationship that the link has to the object it will be added to.
        media_type: `StacMediaType` of the link file.
        file_content: Optional. The content of the file that will be used to store the checksum in `file:checksum`.
        It assumes using the STAC `file` extension.
    """

    stac: LinkDict

    def __init__(self, path: str, rel: Relation, media_type: StacMediaType, file_content: bytes | None = None) -> None:
        self.stac = {
            "href": path,
            "rel": str(rel),
            "type": str(media_type),
        }

        if file_content:
            self.stac["file:checksum"] = checksum.multihash_as_hex(file_content)
