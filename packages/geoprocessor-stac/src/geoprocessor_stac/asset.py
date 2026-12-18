from typing import NotRequired, TypedDict

AssetDict = TypedDict(
    "AssetDict",
    {
        "href": str,
        "type": str,
        "title": NotRequired[str],
        "description": NotRequired[str],
        "roles": NotRequired[list[str]],
        "file:checksum": NotRequired[str],
        "file:size": NotRequired[int],
        "created": NotRequired[str],
        "updated": NotRequired[str],
    },
)
"""A STAC Asset (https://github.com/radiantearth/stac-spec/blob/v1.0.0/item-spec/item-spec.md#asset-object),
with the `file:*` fields of the file extension. A product adds its own fields, e.g. `classification:classes`.
"""
