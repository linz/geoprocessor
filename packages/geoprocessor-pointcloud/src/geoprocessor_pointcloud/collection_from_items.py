from geoprocessor_common.cli.cli_helper import coalesce_multi_single, str_to_bool, str_to_positive_int
from geoprocessor_common.cli.common_args import CommonArgumentParser
from geoprocessor_pointcloud.stac.collection_settings import PointCloudCollectionSettings
from geoprocessor_pointcloud.stac.create_collection_from_items import create_collection_from_items
from geoprocessor_stac.cli import add_collection_arguments


def get_args_parser() -> CommonArgumentParser:
    parser = CommonArgumentParser(
        description="Create the STAC Collection of a point cloud dataset from the STAC Items in a folder."
    )
    add_collection_arguments(parser)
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
    return parser


def main(args: list[str] | None = None) -> None:
    arguments = get_args_parser().parse_args(args)
    settings = PointCloudCollectionSettings(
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
