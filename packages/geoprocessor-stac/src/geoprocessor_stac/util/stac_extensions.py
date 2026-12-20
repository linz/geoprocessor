from enum import Enum


class StacExtensions(str, Enum):
    classification = "https://stac-extensions.github.io/classification/v2.0.0/schema.json"
    file = "https://stac-extensions.github.io/file/v2.0.0/schema.json"
    pointcloud = "https://stac-extensions.github.io/pointcloud/v2.0.0/schema.json"
    processing = "https://stac-extensions.github.io/processing/v1.2.0/schema.json"
    web_map_links = "https://stac-extensions.github.io/web-map-links/v1.3.0/schema.json"
