from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from decimal import Decimal
from functools import partial
from multiprocessing import Pool

from geoprocessor_common.aws.aws_helper import is_s3
from geoprocessor_common.cli.cli_helper import TileFiles
from geoprocessor_common.data_type import DataType
from geoprocessor_common.epsg import EpsgNumber
from geoprocessor_common.files.files_helper import SUFFIX_FOOTPRINT, ContentType, is_tiff
from geoprocessor_common.files.fs import copy, exists, write_all, write_sidecars
from geoprocessor_common.log.time_helper import time_in_ms
from geoprocessor_gdal.gdal.gdal_bands import get_gdal_band_offset
from geoprocessor_gdal.gdal.gdal_commands import (
    get_alpha_command,
    get_build_vrt_command,
    get_cutline_command,
    get_fillnodata_command,
    get_gdal_command,
    get_relabel_colorinterp_command,
    get_relabel_gray_undefined_rgbnir_command,
    get_transform_srs_command,
)
from geoprocessor_gdal.gdal.gdal_footprint import create_footprint
from geoprocessor_gdal.gdal.gdal_helper import gdal_info, run_gdal
from geoprocessor_gdal.gdal.gdal_presets import CompressionPreset
from geoprocessor_gdal.gdal.gdalinfo import GdalInfoBand
from geoprocessor_gdal.rescale_range import RescaleRange
from geoprocessor_gdal.tiff.file_tiff import FileTiff, FileTiffType
from geoprocessor_gdal.tile.tile_index import Bounds, get_bounds_from_name
from linz_logger import get_log
from tifffile import TiffFile

UINT16_SUPPORTED_PRESETS = (
    CompressionPreset.RGBNIR_ZSTD.value,
    CompressionPreset.INTENSITY_ZSTD.value,
    CompressionPreset.WEBP.value,
)


@dataclass
class StandardisingConfig:
    # pylint: disable=too-many-instance-attributes
    # FIXME: https://github.com/pylint-dev/pylint/issues/9058
    """Standardising configuration.
    gdal_preset: gdal preset to use. See `gdal.gdal_presets.py`
    source_epsg: current EPSG code of the source file
    target_epsg: desired EPSG code of the output file
    gsd: expected Ground Sample Distance in meters
    create_footprints: whether to create footprints for each tile
    simplify_footprints: whether to simplify footprints for each tile using gdal_fillnodata
    cutline: path to the cutline file. Must be `.fgb` or `.geojson`
    data_type: data type of the dataset. See `gdal.gdal_presets.py`.
    scale_to_resolution: scale TIFFs to the specified x,y resolution. Defaults to None = no scaling.
    rescale_range: source ranges of the colour bands to scale 16-bit to 8-bit. Defaults to None = full range.
    rescale_gamma: gamma applied with `rescale_range`. Defaults to 1 = linear.
    force: overwrite existing output file. Defaults to False.
    """

    gdal_preset: str
    source_epsg: int
    target_epsg: int
    gsd: Decimal
    create_footprints: bool
    simplify_footprints: bool
    cutline: str | None
    data_type: str
    scale_to_resolution: list[Decimal] | None = None
    rescale_range: RescaleRange | None = None
    rescale_gamma: float = 1.0
    force: bool = False

    def __post_init__(self) -> None:
        if self.cutline and not self.cutline.endswith((".fgb", ".geojson")):
            raise ValueError(f"Only .fgb or .geojson cutlines are supported: {self.cutline}")
        if self.scale_to_resolution is not None and len(self.scale_to_resolution) != 2:
            raise ValueError(f"scale_to_resolution must be exactly two items [xres, yres]: {self.scale_to_resolution}")
        if self.data_type not in [data_type.value for data_type in DataType]:
            raise ValueError(f"Unsupported data type: {self.data_type}")

        if self.data_type == DataType.UINT16.value and self.gdal_preset not in UINT16_SUPPORTED_PRESETS:
            raise ValueError(
                f"Data type {self.data_type} is only supported with the "
                f"{' or '.join(UINT16_SUPPORTED_PRESETS)} presets, "
                f"preset supplied was {self.gdal_preset}"
            )

        if (
            self.rescale_range is None
            and self.data_type == DataType.UINT16.value
            and self.gdal_preset == CompressionPreset.WEBP.value
        ):
            get_log().warning("webp_rescale_full_range", dataType=self.data_type)


def get_rgbnir_relabel_command(bands: list[GdalInfoBand]) -> list[str] | None:
    """Get the `gdal_edit` command needed to fix a mislabelled RGBNIR TIFF, if any.

    Args:
        bands: the bands of the TIFF from `gdalinfo`

    Returns:
        the relabel command, or None if the bands don't need relabelling
    """
    labels = [band.get("colorInterpretation") for band in bands]
    if len(labels) != 4:
        return None
    # Some RGBNIR files have band 4 (NIR) mislabelled as Alpha
    if labels[3] == "Alpha":
        return get_relabel_colorinterp_command()
    # The satellite mosaics arrive labelled Gray/Undefined/Undefined + Undefined/NIR instead of Red/Green/Blue/NIR
    if labels[:3] == ["Gray", "Undefined", "Undefined"] and labels[3] in ["Undefined", "NIR"]:
        return get_relabel_gray_undefined_rgbnir_command()
    return None


def run_standardising(
    tiles_to_process: list[TileFiles],
    standardising_config: StandardisingConfig,
    concurrency: int,
    gdal_version: str,
    target_output: str = "/tmp/",
) -> list[FileTiff]:
    """Run `standardising()` in parallel (`concurrency`).

    Args:
        tiles_to_process: list of `TileFiles` (tile name and input files) to standardise
        standardising_config: a `StandardisingConfig`
        concurrency: number of concurrent files to process
        gdal_version: version of GDAL used for standardising
        target_output: output directory path. Defaults to "/tmp/"


    Returns:
        a list of `FileTiff` wrapper
    """
    # pylint: disable=too-many-arguments
    start_time = time_in_ms()

    get_log().info("standardising_start", gdalVersion=gdal_version, fileCount=len(tiles_to_process))

    with Pool(concurrency) as p:
        standardized_tiffs = [
            entry
            for entry in p.map(
                partial(
                    standardising,
                    config=standardising_config,
                    target_output=target_output,
                ),
                tiles_to_process,
            )
            if entry is not None
        ]
        p.close()
        p.join()

    get_log().info("standardising_end", duration=time_in_ms() - start_time, fileCount=len(standardized_tiffs))

    return standardized_tiffs


def standardising(
    files: TileFiles,
    config: StandardisingConfig,
    target_output: str = "/tmp/",
) -> FileTiff | None:
    """Standardise geospatial TIFF files using GDAL.
    Optionally create a footprint sidecar file.

    Args:
        files: a TileFiles named tuple, containing
            output: name of the output tile to be created
            input: list of input files for the creation of the output tile
            includeDerived: whether STAC should include derived_from links
        config: a StandardisingConfig data class, containing
            gdal_preset: gdal preset to use. See `gdal.gdal_presets.py`
            source_epsg: current EPSG code of the source file
            target_epsg: desired EPSG code of the output file
            gsd: expected Ground Sample Distance in meters
            cutline: path to the cutline file. Must be `.fgb` or `.geojson`
            data_type: data type of the dataset. See `gdal.gdal_presets.py`.
            scale_to_resolution: scale TIFFs to the specified x,y resolution. Defaults to None = no scaling.
        target_output: output directory path. Defaults to "/tmp/". Not to be confused with `tmp_path`.

    Raises:
        Exception: if cutline is not a .fgb or .geojson file

    Returns:
        a FileTiff wrapper
    """
    standardised_file_path = os.path.join(target_output, f"{files.output}.tiff")
    tiff = FileTiff(files.inputs, config.gdal_preset, files.includeDerived)
    tiff.set_path_standardised(standardised_file_path)

    # Skip processing if output file already exists
    if not config.force and exists(standardised_file_path):
        get_log().info("standardised_tiff_already_exists", path=standardised_file_path)
        return tiff

    # Download any needed file from S3 ["/foo/bar.tiff", "s3://foo"] => "/tmp/bar.tiff", "/tmp/foo.tiff"
    with tempfile.TemporaryDirectory() as tmp_path:

        # Copy source TIFFs and any .prj or .tfw sidecar files to tmp_path
        get_prj_tfw_sidecars(tiff, f"{tmp_path}/source/")
        source_files = write_all(tiff.get_paths_original(), f"{tmp_path}/source/")

        # Determine if VRT needs alpha
        vrt_add_alpha = check_vrt_alpha(source_files, config.gdal_preset)

        # Relabel mislabelled RGBNIR bands (e.g. band 4 as Alpha, or Gray/Undefined) so the bands are picked correctly
        if config.gdal_preset == "rgbnir_zstd":
            for source_file in source_files:
                if is_tiff(source_file):
                    relabel_command = get_rgbnir_relabel_command(gdal_info(source_file)["bands"])
                    if relabel_command:
                        get_log().info("Relabelling RGBNIR bands", path=source_file, command=relabel_command)
                        run_gdal(relabel_command, source_file, None)

        # Create base VRT file
        current_working_file = create_vrt(
            [source_file for source_file in source_files if is_tiff(source_file)],
            tmp_path,
            epsg=config.source_epsg,
            add_alpha=vrt_add_alpha,
            resolution=config.scale_to_resolution,
        )

        # Apply cutline if needed
        current_working_file = apply_cutline(current_working_file, config, tmp_path)

        # Add alpha band to imagery
        current_working_file = add_alpha_to_imagery(current_working_file, tiff, tmp_path)

        # Reproject if needed
        current_working_file = reproject_if_needed(current_working_file, config, tmp_path)

        # Generate output using GDAL
        current_working_file = apply_gdal_transformation(current_working_file, config, tmp_path, tile_name=files.output)

        # Update GDAL info
        tiff.get_gdalinfo(current_working_file)

        # Validate output and create footprints
        if check_tiff_empty(current_working_file):
            return None

        if config.create_footprints:
            tiff_for_footprint = current_working_file
            if config.simplify_footprints:
                # Create a temporary TIFF with nodata filled to generate a simpler footprint
                fillnodata_tiff_path = os.path.join(tmp_path, files.output + "_fillnodata.tiff")
                tiff_for_footprint = create_fillnodata_tiff(current_working_file, fillnodata_tiff_path)
            temp_footprint = create_footprint(tiff_for_footprint, tmp_path, config.gsd, config.gdal_preset)
            footprint_file_path = os.path.join(target_output, f"{files.output}{SUFFIX_FOOTPRINT}")
            copy(temp_footprint, footprint_file_path, content_type=ContentType.GEOJSON.value)

        # Copy the final version of the working / temp file to the desired destination
        tiff.set_checksum(copy(current_working_file, standardised_file_path, content_type=ContentType.GEOTIFF.value))

    return tiff


def create_vrt(
    source_tiffs: list[str],
    target_path: str,
    epsg: int = EpsgNumber.NZTM_2000,
    add_alpha: bool = False,
    resolution: list[Decimal] | None = None,
) -> str:
    """Create a VRT from a list of tiffs files

    Args:
        source_tiffs: list of tiffs to create the VRT from
        target_path: path of the generated VRT
        epsg: the EPSG code (projection) of the source dataset. Defaults to 2193 (NZTM).
        add_alpha: add alpha band to the VRT. Defaults to False.
        resolution: set user-defined resolution [xres, yres], e.g. [1, 1]. Defaults to None = no scaling.

    Returns:
        the path to the VRT created
    """
    # Create the `vrt` file
    vrt_path = os.path.join(target_path, "source.vrt")
    run_gdal(
        command=get_build_vrt_command(
            files=source_tiffs, output=vrt_path, epsg=epsg, add_alpha=add_alpha, resolution=resolution
        )
    )
    return vrt_path


def get_prj_tfw_sidecars(tiff: FileTiff, target_path: str) -> list[str]:
    """Get any .prj and .tfw sidecar files that have the same basename as the TIFF file."""
    sidecars = [
        f"{os.path.splitext(file_input)[0]}{extension}"
        for extension in [".prj", ".tfw"]
        for file_input in tiff.get_paths_original()
    ]
    write_sidecars(sidecars, target_path)
    return sidecars


def detect_mislabelled_rgbnir_bands(source_files: list[str]) -> bool:
    """Check if RGBNIR bands need color_interpretation relabelling."""
    for file in source_files:
        if is_tiff(file):
            bands = gdal_info(file)["bands"]
            # Check if the 4th band is labelled 'Alpha'
            if bands[3].get("colorInterpretation", "") == "Alpha":
                return True
    return False


def detect_gray_undefined_rgbnir_bands(source_files: list[str]) -> bool:
    """Check if RGBNIR bands are labelled Gray, Undefined, Undefined, then Undefined or NIR."""
    for file in source_files:
        if is_tiff(file):
            bands = gdal_info(file)["bands"]
            labels = [band.get("colorInterpretation") for band in bands]
            # The satellite mosaics arrive with this labelling instead of Red, Green, Blue, NIR
            if len(labels) == 4 and labels[:3] == ["Gray", "Undefined", "Undefined"] and labels[3] in ["Undefined", "NIR"]:
                return True
    return False


def check_vrt_alpha(source_files: list[str], preset: str) -> bool:
    """Check if alpha is needed in the VRT."""
    for file in source_files:
        if is_tiff(file):
            bands = gdal_info(file)["bands"]
            has_alpha = (
                len(bands) == 4
                and bands[3].get("colorInterpretation") == "Alpha"
                and preset != CompressionPreset.RGBNIR_ZSTD.value
            ) or (len(bands) == 5 and bands[4].get("colorInterpretation") == "Alpha")
            is_gray = len(bands) == 1 and bands[0].get("colorInterpretation") == "Gray"
            if has_alpha or is_gray:
                return False
    return True


def apply_cutline(input_file: str, config: StandardisingConfig, tmp_path: str) -> str:
    """Apply a cutline to the input VRT if a cutline is provided."""
    if config.cutline:
        if not config.cutline.endswith((".fgb", ".geojson")):
            raise ValueError(f"Only .fgb or .geojson cutlines are supported: {config.cutline}")

        input_cutline_path = config.cutline
        if is_s3(config.cutline):
            input_cutline_path = os.path.join(tmp_path, "cutline" + os.path.splitext(config.cutline)[1])
            copy(config.cutline, input_cutline_path)

        target_vrt = os.path.join(tmp_path, "cutline.vrt")
        run_gdal(get_cutline_command(input_cutline_path), input_file=input_file, output_file=target_vrt)
        return target_vrt

    return input_file


def add_alpha_to_imagery(input_file: str, tiff: FileTiff, tmp_path: str) -> str:
    """Add alpha band to all imagery for consistency allowing GDAL to run correctly (TDE-804)."""
    if tiff.get_tiff_type() == FileTiffType.IMAGERY:
        target_vrt = os.path.join(tmp_path, "target.vrt")
        get_log().info("Adding alpha band to TIFF", path=input_file, existingTiffBands=gdal_info(input_file)["bands"])
        run_gdal(get_alpha_command(), input_file=input_file, output_file=target_vrt)
        return target_vrt

    return input_file


def reproject_if_needed(input_file: str, config: StandardisingConfig, tmp_path: str) -> str:
    """Reproject the VRT file if source EPSG differs from target EPSG."""
    if config.source_epsg != config.target_epsg:
        target_vrt = os.path.join(tmp_path, "reproject.vrt")
        get_log().info("Reprojecting TIFF", path=input_file, sourceEPSG=config.source_epsg, targetEPSG=config.target_epsg)
        run_gdal(
            get_transform_srs_command(config.source_epsg, config.target_epsg), input_file=input_file, output_file=target_vrt
        )
        return target_vrt
    return input_file


def apply_gdal_transformation(input_file: str, config: StandardisingConfig, tmp_path: str, tile_name: str) -> str:
    """Generate output using GDAL command."""
    target_file = os.path.join(tmp_path, f"{tile_name}.tiff")

    band_args = get_gdal_band_offset(input_file, gdal_info(input_file), config.gdal_preset)
    command = get_gdal_command(
        config.gdal_preset,
        epsg=config.target_epsg,
        data_type=config.data_type,
        rescale_range=config.rescale_range,
        rescale_gamma=config.rescale_gamma,
        band_count=band_args.count("-b"),
    )
    command.extend(band_args)

    # Specify the extent to get the right boundaries in case of the tiff got no data on its edges
    output_bounds: Bounds = get_bounds_from_name(tile_name, target_epsg=config.target_epsg)
    min_x = output_bounds.point.x
    max_y = output_bounds.point.y
    min_y = max_y - output_bounds.size.height
    max_x = min_x + output_bounds.size.width
    command.extend(["-co", f"TARGET_SRS=EPSG:{config.target_epsg}", "-co", f"EXTENT={min_x},{min_y},{max_x},{max_y}"])

    get_log().info("Running GDAL", command=command, input_file=input_file, output_file=target_file)

    # Need GDAL to write to temporary location so no broken files end up in the done folder.
    run_gdal(command, input_file=input_file, output_file=target_file)

    return target_file


def check_tiff_empty(current_working_file: str) -> bool:
    """Check whether the TIFF output is empty."""
    with TiffFile(current_working_file) as file_handle:
        return all(tile_byte_count == 0 for tile_byte_count in file_handle.pages.first.tags["TileByteCounts"].value)


def create_fillnodata_tiff(
    source_tiff: str,
    target_tiff: str,
) -> str:
    """Create a TIFF using gdal_fillnodata.

    Args:
        source_tiff: path to the source TIFF
        target_tiff: path to the output TIFF of gdal_fillnodata

    Returns:
        path to the fillnodata output TIFF
    """
    command = get_fillnodata_command()
    command.extend(
        [
            source_tiff,
            target_tiff,
        ]
    )

    get_log().info("Running GDAL", command=command, input_file=source_tiff, output_file=target_tiff)

    run_gdal(command)

    return target_tiff
