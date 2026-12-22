from dataclasses import dataclass

from geoprocessor_stac.collection_settings import BaseCollectionSettings


@dataclass(kw_only=True)
class PointCloudCollectionSettings(BaseCollectionSettings):
    """What the user tells us about a point cloud dataset, to describe it in its Collection.

    Every field, `collection_id` included, comes from `BaseCollectionSettings`.
    """
