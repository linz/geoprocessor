import argparse

from geoprocessor_common.cli.cli_helper import coalesce_multi_single, empty_str_to_false, str_to_bool, str_to_gsd
from geoprocessor_common.cli.common_args import CommonArgumentParser
from geoprocessor_common.data_type import DataType
from geoprocessor_raster.stac.collection_settings import RasterCollectionSettings
from geoprocessor_raster.stac.constants import DATA_CATEGORIES
from geoprocessor_raster.stac.create_collection_from_items import create_collection_from_items
from geoprocessor_stac.cli import add_collection_arguments
from geoprocessor_stac.linz_wording import DATA_DOMAINS, LAND


def get_args_parser() -> CommonArgumentParser:
    parser = CommonArgumentParser(
        description=(
            "Create a STAC Collection from existing STAC Items in a given S3 URI. "
            "Generate a capture-area file if footprint files are present."
        )
    )
    add_collection_arguments(parser)
    parser.add_argument(
        "--category",
        dest="category",
        help="Dataset category",
        required=True,
        choices=DATA_CATEGORIES.keys(),
    )
    parser.add_argument(
        "--domain",
        dest="domain",
        help="Dataset domain",
        default=LAND,
        choices=DATA_DOMAINS.keys(),
    )
    parser.add_argument("--gsd", dest="gsd", help="GSD of imagery Dataset, for example 0.3", type=str_to_gsd, required=True)
    parser.add_argument(
        "--data-type",
        dest="data_type",
        help="Dataset data type",
        choices=[dt.value for dt in DataType],
        type=str,
        required=True,
    )
    parser.add_argument("--event", dest="event", help="Event name if applicable", type=str, required=False)
    parser.add_argument(
        "--historic-survey-number",
        dest="historic_survey_number",
        help="Historic Survey Number if Applicable. E.g. SCN8844",
        type=str,
        required=False,
    )
    parser.add_argument(
        "--concurrency", dest="concurrency", help="The number of files to limit concurrent reads", required=True, type=int
    )
    parser.add_argument(
        "--add-title-suffix",
        dest="add_title_suffix",
        help="Add a title suffix to the Collection title based on the lifecycle. For example, '[TITLE] - Preview'",
        type=str_to_bool,
        required=False,
    )
    parser.add_argument(
        "--keep-description",
        dest="keep_description",
        help="Keep the description of the existing Collection as is.",
        type=str_to_bool,
        required=False,
    )
    parser.add_argument(
        "--keep-title",
        dest="keep_title",
        help="Keep the title of the existing Collection as is.",
        type=str_to_bool,
        required=False,
    )
    parser.add_argument(
        "--supplied-capture-area",
        dest="supplied_capture_area",
        help="S3 path to optional externally supplied EPSG:4326 capture area",
        required=False,
        default=False,
        const=False,
        nargs="?",
        type=empty_str_to_false,
    )
    parser.add_argument(
        "--simplified-capture-area",
        dest="simplified_capture_area",
        help="Whether the individual item footprints have been simplified.",
        required=False,
        default=False,
        type=str_to_bool,
    )
    parser.add_argument(
        "--capture-dates",
        dest="capture_dates",
        help="Add a capture-dates.geojson.gz file to the Collection assets",
        required=False,
        default=False,
        type=str_to_bool,
    )

    return parser


def main(args: list[str] | None = None) -> None:
    parser = get_args_parser()
    arguments = parser.parse_args(args)

    enabled_arguments = [
        name
        for name, value in [
            ("--supplied-capture-area", arguments.supplied_capture_area),
            ("--simplified-capture-area", arguments.simplified_capture_area),
            ("--capture-dates", arguments.capture_dates),
        ]
        if value
    ]

    if len(enabled_arguments) > 1:
        parser.error(f"{' and '.join(enabled_arguments)} cannot be used together")

    uri = arguments.uri

    if not uri.startswith("s3://"):
        msg = f"uri is not a s3 path: {uri}"
        raise argparse.ArgumentTypeError(msg)

    collection_settings = RasterCollectionSettings(
        category=arguments.category,
        domain=arguments.domain,
        region=arguments.region,
        gsd=arguments.gsd,
        data_type=DataType(arguments.data_type),
        lifecycle=arguments.lifecycle,
        linz_slug=arguments.linz_slug,
        collection_id=arguments.collection_id,
        geographic_description=arguments.geographic_description,
        event_name=arguments.event,
        historic_survey_number=arguments.historic_survey_number,
        producers=coalesce_multi_single(arguments.producer_list, arguments.producer),
        licensors=coalesce_multi_single(arguments.licensor_list, arguments.licensor),
        add_title_suffix=arguments.add_title_suffix,
        add_capture_dates=arguments.capture_dates,
        delete_existing_items=arguments.delete_all_existing_items,
        keep_description=arguments.keep_description,
        keep_title=arguments.keep_title,
    )

    create_collection_from_items(
        collection_settings=collection_settings,
        uri=uri,
        concurrency=arguments.concurrency,
        current_datetime=arguments.current_datetime,
        odr_url=arguments.odr_url,
        supplied_capture_area=arguments.supplied_capture_area or None,
        simplified_capture_area=arguments.simplified_capture_area,
    )


if __name__ == "__main__":
    main()
