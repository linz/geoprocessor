from datetime import datetime, timezone

from geoprocessor_common.cli.cli_helper import coalesce_multi_single, str_to_bool, str_to_positive_int
from geoprocessor_common.cli.common_args import CommonArgumentParser
from geoprocessor_common.datetimes import RFC_3339_DATETIME_FORMAT
from geoprocessor_pointcloud.create_collection import LIFECYCLES, CollectionSettings, create_collection_from_items
from geoprocessor_stac.linz_wording import HUMAN_READABLE_REGIONS


def get_args_parser() -> CommonArgumentParser:
    parser = CommonArgumentParser(
        description="Create the STAC Collection of a point cloud dataset from the STAC Items in a folder."
    )
    parser.add_argument(
        "--uri", dest="uri", required=True, help="Folder (S3 or local) of the Items, where the Collection is written."
    )
    parser.add_argument("--collection-id", dest="collection_id", required=True, help="ID of the STAC Collection.")
    parser.add_argument(
        "--odr-url",
        dest="odr_url",
        required=False,
        help="Folder (S3 or local) of the published dataset, to re-supply it. Its Collection keeps its ID.",
    )
    parser.add_argument(
        "--delete-all-existing-items",
        dest="delete_all_existing_items",
        help="Delete all existing Items in the collection before adding new Items. "
        "To use in the case of re-creating an existing dataset.",
        type=str_to_bool,
        required=False,
    )
    parser.add_argument(
        "--region", dest="region", required=True, choices=HUMAN_READABLE_REGIONS.keys(), help="Region of the dataset."
    )
    parser.add_argument("--lifecycle", dest="lifecycle", required=True, choices=LIFECYCLES, help="Status of the dataset.")
    parser.add_argument(
        "--linz-slug", dest="linz_slug", required=True, help="linz:slug of the dataset, e.g. wellington_2013-2014."
    )
    parser.add_argument(
        "--geographic-description",
        dest="geographic_description",
        required=False,
        help="Optional geographic description of the dataset, e.g. Hutt City. "
        "On a re-supply, leaving it out removes the published one.",
    )
    parser.add_argument("--producer", dest="producer", help="Producer. Ignored if --producer-list is given.")
    parser.add_argument("--producer-list", dest="producer_list", help="Semicolon delimited list of producers.")
    parser.add_argument("--licensor", dest="licensor", help="Licensor. Ignored if --licensor-list is given.")
    parser.add_argument("--licensor-list", dest="licensor_list", help="Semicolon delimited list of licensors.")
    parser.add_argument(
        "--add-title-suffix",
        dest="add_title_suffix",
        type=str_to_bool,
        default=True,
        help="Add the lifecycle to the title, e.g. '- Draft'. Defaults to true.",
    )
    parser.add_argument(
        "--concurrency",
        dest="concurrency",
        type=str_to_positive_int,
        default=4,
        help="Number of Item files to read at the same time. Defaults to 4.",
    )
    parser.add_argument(
        "--current-datetime",
        dest="current_datetime",
        default=datetime.now(timezone.utc).strftime(RFC_3339_DATETIME_FORMAT),
        help="The datetime used as current datetime in the metadata. Format: RFC 3339 UTC, YYYY-MM-DDThh:mm:ssZ.",
    )
    return parser


def main(args: list[str] | None = None) -> None:
    arguments = get_args_parser().parse_args(args)
    settings = CollectionSettings(
        collection_id=arguments.collection_id,
        region=arguments.region,
        lifecycle=arguments.lifecycle,
        linz_slug=arguments.linz_slug,
        producers=coalesce_multi_single(arguments.producer_list, arguments.producer),
        licensors=coalesce_multi_single(arguments.licensor_list, arguments.licensor),
        geographic_description=arguments.geographic_description,
        add_title_suffix=arguments.add_title_suffix,
        delete_existing_items=bool(arguments.delete_all_existing_items),
    )
    create_collection_from_items(
        arguments.uri, settings, arguments.concurrency, arguments.current_datetime, odr_url=arguments.odr_url
    )


if __name__ == "__main__":
    main()
