import json
import os
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import partial
from multiprocessing import Pool

from geoprocessor_common.aws.aws_helper import is_s3
from geoprocessor_common.cli.cli_helper import (
    InputParameterError,
    TileFiles,
    load_input_files,
    str_to_positive_int,
    valid_date,
)
from geoprocessor_common.cli.common_args import CommonArgumentParser
from geoprocessor_common.datetimes import RFC_3339_DATETIME_FORMAT, format_rfc_3339_nz_midnight_datetime_string
from geoprocessor_common.files.checksum import multihash_from_path
from geoprocessor_common.files.files_helper import ContentType
from geoprocessor_common.files.fs import copy, exists, write
from geoprocessor_common.log.time_helper import time_in_ms
from geoprocessor_pdal.pdal_commands import PDALExecutionException, get_pdal_version, pdal_merge_copc
from geoprocessor_pdal.pdal_stats import get_pdal_stats
from geoprocessor_pointcloud.stac.constants import DATA_DOMAINS, LAND
from geoprocessor_pointcloud.stac.create_item import create_item
from geoprocessor_stac.json_codec import dict_to_json_bytes
from linz_logger import get_log


@dataclass(frozen=True)
class ItemSettings:
    """What every STAC Item of a run shares."""

    collection_id: str
    start_datetime: str
    """start of the capture, RFC 3339 UTC, e.g. "2023-12-31T11:00:00Z" """
    end_datetime: str
    """end of the capture, RFC 3339 UTC"""
    current_datetime: str
    """when the run started, used for every `created`, `updated` and `processing:datetime`"""
    pdal_version: str
    domain: str = LAND
    """the dataset domain, `land` or `coastal`, which decides the class names"""


def get_args_parser() -> CommonArgumentParser:
    parser = CommonArgumentParser(
        description="Merge the LAS/LAZ files of each tile into one Cloud Optimized Point Cloud (COPC) file "
        "with consistent CRS information."
    )

    parser.add_argument(
        "--force",
        dest="force",
        help="Overwrite output files that already exist. Defaults to False.",
        action="store_true",
    )
    parser.add_argument(
        "--from-file",
        dest="from_file",
        required=True,
        help="JSON file listing each tile and the files to merge into it.",
    )
    parser.add_argument(
        "--target",
        dest="target",
        required=False,
        default="/tmp/",
        help="Path where the output files will be saved to. Defaults to '/tmp/'.",
    )
    parser.add_argument(
        "--source-crs",
        dest="source_crs",
        required=False,
        default="",
        help='CRS of the source point clouds, e.g. "EPSG:2193+7839". Defaults to NZTM2000 + NZVD2016 if empty.',
    )
    parser.add_argument("--collection-id", dest="collection_id", required=True, help="ID of the STAC Collection.")
    parser.add_argument(
        "--start-datetime",
        dest="start_datetime",
        required=True,
        type=valid_date,
        help="Start date of the capture, in format YYYY-MM-DD.",
    )
    parser.add_argument(
        "--end-datetime",
        dest="end_datetime",
        required=True,
        type=valid_date,
        help="End date of the capture, in format YYYY-MM-DD.",
    )
    parser.add_argument(
        "--domain",
        dest="domain",
        help="Dataset domain. Coastal datasets also name the 3D Coastal Mapping point classes.",
        default=LAND,
        choices=DATA_DOMAINS.keys(),
    )
    parser.add_argument(
        "--concurrency",
        dest="concurrency",
        type=str_to_positive_int,
        required=False,
        default=1,
        help="Number of concurrent processes to use. Defaults to 1.",
    )

    return parser


def is_same_file(path_a: str, path_b: str) -> bool:
    """Check whether two paths are the same file. Local paths are resolved first, so `./a.laz` and `a.laz` are the same
    file. S3 paths are compared as they are, because S3 keys are not resolved: `a//b.laz` and `a/b.laz` are different
    objects.

    Args:
        path_a: /path/to/a/file (S3 or local).
        path_b: /path/to/a/file (S3 or local).

    Returns:
        True if both paths are the same file.
    """
    if is_s3(path_a) or is_s3(path_b):
        return path_a == path_b
    return os.path.realpath(path_a) == os.path.realpath(path_b)


def write_item(
    copc_file: str, tile_name: str, item_file: str, settings: ItemSettings, local_copc_file: str | None = None
) -> None:
    """Write the STAC Item of a COPC file.

    Args:
        copc_file: path of the COPC file in its final place (S3 or local), which the Item `href` points to
        tile_name: the tile name, used as the Item id
        item_file: path of the Item JSON file to write
        settings: what every Item of the run shares
        local_copc_file: a local copy of the COPC file, read instead of `copc_file` so it is not downloaded again
    """
    read_from = local_copc_file or copc_file
    item = create_item(
        copc_file,
        tile_name,
        get_pdal_stats(read_from),
        settings.start_datetime,
        settings.end_datetime,
        settings.collection_id,
        settings.pdal_version,
        settings.current_datetime,
        asset_checksum=multihash_from_path(local_copc_file) if local_copc_file else None,
        domain=settings.domain,
    )
    write(item_file, dict_to_json_bytes(item.stac), content_type=ContentType.GEOJSON.value)
    get_log().info("stac_saved", path=item_file)


def pdal_standardise_copc(  # pylint: disable=too-many-locals
    tile: TileFiles,
    settings: ItemSettings,
    target: str = "/tmp/",
    force: bool = False,
    source_crs: str | None = None,
) -> str:
    """Merge the LAS/LAZ files of a tile into one COPC file (LAS 1.4) named after the tile, replacing their CRS with
    `source_crs` without reprojecting, and write its STAC Item (`<tile>.json`) next to it.

    The COPC file keeps every point of the source files and their extra dimensions. Its header keeps the global encoding
    (GPS time type), scale and offsets of the source files where they all have the same value (the writer's defaults
    otherwise), and the VLRs of every source file. The rest of the header describes the COPC file: the system ID is
    `TRANSFORMATION`, the software ID is the PDAL version, the creation date is the day of the conversion, and the File
    Source ID and Project ID are unassigned (zero). See `COPC_WRITER_OPTIONS`.

    Args:
        tile: the tile name (`output`) and the files to merge into it (`inputs`, S3 or local).
        settings: what every STAC Item of the run shares.
        target: path where the output files need to be saved to. Defaults to "/tmp/".
        force: overwrite existing output file. Defaults to False.
        source_crs: CRS of the source files, e.g. "EPSG:2193+7839". Defaults to NZTM2000 + NZVD2016.

    Raises:
        ValueError: if the COPC file would overwrite one of the source files.
        PDALExecutionException: if PDAL fails, or writes no COPC file, which happens when the source files have no
            points.

    Returns:
        The path of the COPC file, for example `<target>/BY16_5000_0410.copc.laz` for the tile `BY16_5000_0410`.
    """
    copc_file_name = f"{tile.output}.copc.laz"
    target_file = os.path.join(target, copc_file_name)
    item_file = os.path.join(target, f"{tile.output}.json")

    for source_file in tile.inputs:
        if is_same_file(source_file, target_file):
            error_message = f"The output file would overwrite a source file, use a different target: {source_file}"
            get_log().error(error_message, target=target)
            raise ValueError(error_message)

    # Already processed can skip processing
    if exists(target_file):
        if not force:
            get_log().info("Skipping: Output file already exists.", path=target_file)
            # e.g. the COPC file was written by a run before STAC Items were added
            if not exists(item_file):
                with tempfile.TemporaryDirectory() as tmp_path:
                    # download it once, for both the stats and the checksum
                    local_copc_file = os.path.join(tmp_path, copc_file_name)
                    copy(source=target_file, target=local_copc_file)
                    write_item(target_file, tile.output, item_file, settings, local_copc_file=local_copc_file)
            return target_file
        get_log().info("Overwriting: Output file already exists.", path=target_file)

    with tempfile.TemporaryDirectory() as tmp_path:  # pdal needs local files
        local_inputs = []
        for index, source_file in enumerate(tile.inputs):
            # The index keeps inputs with the same file name from different directories apart.
            local_file = os.path.join(tmp_path, f"in_{index}_{source_file.split('/')[-1]}")
            copy(source=source_file, target=local_file)
            local_inputs.append(local_file)

        tmp_file_out = os.path.join(tmp_path, copc_file_name)
        pdal_merge_copc(local_inputs, tmp_file_out, source_crs)

        # `writers.copc` writes no file when there are no points ("skipping empty point view") and still exits 0
        if not os.path.exists(tmp_file_out):
            source_files = ", ".join(tile.inputs)
            error_message = f"PDAL wrote no COPC file for {tile.output}, its source files may have no points: {source_files}"
            get_log().error(error_message, target=target_file)
            raise PDALExecutionException(error_message)

        # copy back to target location (S3 or local)
        copy(source=tmp_file_out, target=target_file, content_type=ContentType.COPC.value)
        # after the upload, so the Item never points to a COPC file that is not there
        write_item(target_file, tile.output, item_file, settings, local_copc_file=tmp_file_out)

    return target_file


def run_pdal_standardise_copc(
    tiles: list[TileFiles],
    settings: ItemSettings,
    *,
    concurrency: int,
    target: str = "/tmp/",
    force: bool = False,
    source_crs: str | None = None,
) -> list[str]:
    """Run `pdal_standardise_copc()` in parallel (see `concurrency`).

    Args:
        tiles: the tiles to create, each with the files to merge into it
        settings: what every STAC Item of the run shares
        concurrency: number of tiles to process at the same time
        target: output directory path. Defaults to "/tmp/"
        force: overwrite existing files. Defaults to False.
        source_crs: CRS of the source files, e.g. "EPSG:2193+7839". Defaults to NZTM2000 + NZVD2016.

    Returns:
        the list of COPC file paths, in the same order as `tiles`.
    """
    with Pool(concurrency) as p:
        results = list(
            p.map(
                partial(pdal_standardise_copc, settings=settings, target=target, force=force, source_crs=source_crs),
                tiles,
            )
        )
        p.close()
        p.join()

    return results


def main() -> None:
    start_time = time_in_ms()
    current_datetime = datetime.now(timezone.utc).strftime(RFC_3339_DATETIME_FORMAT)
    arguments_parser = get_args_parser()
    arguments = arguments_parser.parse_args()
    source_crs = arguments.source_crs.strip() or None

    try:
        tiles = load_input_files(arguments.from_file)
    except InputParameterError as e:
        get_log().error("An error occurred when loading the input file.", error=str(e))
        sys.exit(1)

    if arguments.start_datetime is None or arguments.end_datetime is None:
        get_log().error("--start-datetime and --end-datetime cannot be empty.")
        sys.exit(1)

    if len(tiles) == 0:
        get_log().info("no_tiles_to_process", action="pdal_standardise_copc", reason="skipped")
        return

    pdal_version = get_pdal_version()

    get_log().info("pdal_standardise_copc_start", pdalVersion=pdal_version, tileCount=len(tiles), sourceCrs=source_crs)

    settings = ItemSettings(
        collection_id=arguments.collection_id,
        start_datetime=format_rfc_3339_nz_midnight_datetime_string(arguments.start_datetime),
        end_datetime=format_rfc_3339_nz_midnight_datetime_string(arguments.end_datetime),
        current_datetime=current_datetime,
        pdal_version=pdal_version,
        domain=arguments.domain,
    )
    output_files = run_pdal_standardise_copc(
        tiles,
        settings,
        concurrency=arguments.concurrency,
        target=arguments.target,
        force=arguments.force,
        source_crs=source_crs,
    )
    write("/tmp/processed.json", bytes(json.dumps(output_files, indent=0), "UTF-8"), content_type=ContentType.JSON)

    get_log().info("pdal_standardise_copc_end", duration=time_in_ms() - start_time, outputFileCount=len(output_files))


if __name__ == "__main__":
    main()
