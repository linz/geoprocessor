from dataclasses import dataclass
from decimal import Decimal

from geoprocessor_common.data_type import DataType
from geoprocessor_stac.collection_settings import BaseCollectionSettings


@dataclass(kw_only=True)
class CollectionContext(BaseCollectionSettings):  # pylint: disable=too-many-instance-attributes
    """Contextual data and options used to create or update a raster STAC Collection.

    The fields shared with point cloud (region, lifecycle, linz_slug, producers, licensors,
    geographic_description, add_title_suffix, delete_existing_items) and `providers` come from
    `BaseCollectionSettings`.
    """

    category: str
    domain: str
    gsd: Decimal
    data_type: DataType
    collection_id: str | None = None
    event_name: str | None = None
    historic_survey_number: str | None = None
    keep_description: bool = False
    keep_title: bool = False
    add_capture_dates: bool = False
