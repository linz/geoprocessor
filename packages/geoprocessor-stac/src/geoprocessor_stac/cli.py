from datetime import datetime, timezone

from geoprocessor_common.cli.cli_helper import str_to_bool
from geoprocessor_common.cli.common_args import CommonArgumentParser
from geoprocessor_common.datetimes import RFC_3339_DATETIME_FORMAT
from geoprocessor_stac.linz_wording import HUMAN_READABLE_REGIONS, LIFECYCLES


def add_collection_arguments(parser: CommonArgumentParser) -> None:
    """Add the collection-from-items arguments shared by raster and point cloud.

    topo-workflows passes these by name, so keep their names and defaults as they are.
    """
    parser.add_argument(
        "--uri", dest="uri", required=True, help="Folder (S3 or local) of the Items, where the Collection is written."
    )
    parser.add_argument("--collection-id", dest="collection_id", required=True, help="ID of the STAC Collection.")
    parser.add_argument(
        "--odr-url",
        dest="odr_url",
        required=False,
        help=(
            "Folder of the published dataset, to re-supply it. "
            "Example: 's3://nz-imagery/wellington/porirua_2024_0.1m/rgb/2193/'"
        ),
    )
    parser.add_argument(
        "--region", dest="region", required=True, choices=HUMAN_READABLE_REGIONS.keys(), help="Region of the dataset."
    )
    parser.add_argument("--lifecycle", dest="lifecycle", required=True, choices=LIFECYCLES, help="Status of the dataset.")
    parser.add_argument(
        "--linz-slug", dest="linz_slug", required=True, help="linz:slug of the dataset, e.g. bay-of-plenty_2018-2019_0.1m."
    )
    parser.add_argument(
        "--geographic-description",
        dest="geographic_description",
        required=False,
        help="Optional geographic description of the dataset, e.g. Hutt City.",
    )
    parser.add_argument("--producer", dest="producer", help="Producer. Ignored if --producer-list is given.")
    parser.add_argument("--producer-list", dest="producer_list", help="Semicolon delimited list of producers.")
    parser.add_argument("--licensor", dest="licensor", help="Licensor. Ignored if --licensor-list is given.")
    parser.add_argument("--licensor-list", dest="licensor_list", help="Semicolon delimited list of licensors.")
    parser.add_argument(
        "--delete-all-existing-items",
        dest="delete_all_existing_items",
        type=str_to_bool,
        required=False,
        help="Delete all existing Items in the collection before adding new Items. "
        "To use in the case of re-creating an existing dataset.",
    )
    parser.add_argument(
        "--current-datetime",
        dest="current_datetime",
        required=False,
        default=datetime.now(timezone.utc).strftime(RFC_3339_DATETIME_FORMAT),
        help="The datetime used as current datetime in the metadata. Format: RFC 3339 UTC, YYYY-MM-DDThh:mm:ssZ.",
    )
