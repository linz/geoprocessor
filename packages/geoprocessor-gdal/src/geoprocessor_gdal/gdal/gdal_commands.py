from __future__ import annotations

from decimal import Decimal

from geoprocessor_common.data_type import DataType
from geoprocessor_common.epsg import EpsgNumber
from geoprocessor_common.geometry import get_buffer_distance
from geoprocessor_gdal.gdal.gdal_bands import get_gdal_band_offset
from geoprocessor_gdal.gdal.gdal_presets import (
    BASE_COG,
    COMPRESS_LZW,
    COMPRESS_WEBP_LOSSLESS,
    COMPRESS_ZSTD,
    DEM_LERC,
    SCALE_254_ADD_NO_DATA,
    WEBP_OVERVIEWS,
    ZSTD_OVERVIEWS,
    CompressionPreset,
    HillshadePreset,
)
from geoprocessor_gdal.gdal.gdalinfo import GdalInfo
from geoprocessor_gdal.rescale_range import RescaleRange
from linz_logger import get_log

BIGTIFF_NO = "bigtiff=no"
BIGTIFF_YES = "bigtiff=yes"
RESCALE_RANGE_METADATA = "LINZ_RESCALE_RANGE"
RESCALE_GAMMA_METADATA = "LINZ_RESCALE_GAMMA"


def get_webp_rescaled(
    data_type: str, rescale_range: RescaleRange | None = None, band_count: int | None = None, rescale_gamma: float = 1.0
) -> list[str]:
    """Get GDAL args to scale 16-bit WEBP imagery down to 8-bit.

    Args:
        data_type: the data type of the source
        rescale_range: source ranges of the colour bands. Defaults to the full range of `data_type`.
        band_count: number of output bands, required with `rescale_range`
        rescale_gamma: gamma applied to the colour bands with `rescale_range`, 1 is linear

    Returns:
        a list of arguments for `gdal_translate`
    """
    src_max_by_type = {
        DataType.UINT16.value: "65535",
    }

    src_max = src_max_by_type.get(data_type)
    if src_max is None:
        raise ValueError(f"Unsupported data type for WEBP scaling: {data_type}")

    if rescale_range is None:
        if rescale_gamma != 1:
            raise ValueError(f"A gamma requires a rescale range, got gamma {rescale_gamma}")
        return [
            "-scale",
            "0",
            src_max,
            "0",
            "255",
            "-ot",
            "Byte",
            "-mo",
            f"{RESCALE_RANGE_METADATA}=0,{src_max}",
            "-mo",
            f"{RESCALE_GAMMA_METADATA}=1",
        ]

    if band_count is None:
        raise ValueError("A rescale range requires the output band count")
    if rescale_gamma <= 0:
        raise ValueError(f"Expected a positive gamma, got {rescale_gamma}")

    scale_args: list[str] = []
    for band in range(1, band_count + 1):
        # Bands after red, green and blue (alpha) keep the full range
        if band > 3:
            scale_args += [f"-scale_{band}", "0", src_max, "0", "255"]
            continue
        band_range = rescale_range.for_band(band)
        scale_args += [f"-scale_{band}", str(band_range.min), str(band_range.max), "0", "255"]
        if rescale_gamma != 1:
            scale_args += [f"-exponent_{band}", f"{1 / rescale_gamma:.6g}"]

    return scale_args + [
        "-ot",
        "Byte",
        "-mo",
        f"{RESCALE_RANGE_METADATA}={rescale_range}",
        "-mo",
        f"{RESCALE_GAMMA_METADATA}={rescale_gamma:g}",
    ]


def get_gdal_command(
    preset: str,
    epsg: int,
    data_type: str,
    *,
    rescale_range: RescaleRange | None = None,
    band_count: int | None = None,
    rescale_gamma: float = 1.0,
) -> list[str]:
    """Build a `gdal_translate` command based on the `preset`, `epsg` code, with conversion to 8bits if required.

    Args:
        preset: gdal preset to use. Defined in `gdal.gdal_presets.py`
        epsg: the EPSG code of the file
        data_type: the data type of the dataset. Defined in `gdal.gdal_presets.py`. Defaults to `uint8`.
                   RGBNIR_ZSTD `uint16` is written as a BIGTIFF as the tiffs may exceed 4GB.
        rescale_range: source ranges of the colour bands when rescaling to 8-bit
        band_count: number of output bands, required with `rescale_range`
        rescale_gamma: gamma applied to the colour bands with `rescale_range`, 1 is linear

    Returns:
        a list of arguments to run `gdal_translate`
    """
    get_log().info("gdal_preset_and_data_type", preset=preset, data_type=data_type)

    rescale_to_8bit = preset == CompressionPreset.WEBP.value and data_type != DataType.UINT8.value
    needs_bigtiff = preset == CompressionPreset.RGBNIR_ZSTD.value and data_type == DataType.UINT16.value

    if (rescale_range is not None or rescale_gamma != 1) and not rescale_to_8bit:
        raise ValueError(
            f"A rescale range or gamma is only supported when rescaling to 8-bit, preset: {preset}, data type: {data_type}"
        )

    base_command = [
        "gdal_translate",
        *BASE_COG,
        "-a_srs",
        f"EPSG:{epsg}",
    ]

    base_command += ["-co", BIGTIFF_YES if needs_bigtiff else BIGTIFF_NO]

    ZSTD_OPTIONS = COMPRESS_ZSTD + ZSTD_OVERVIEWS

    PRESET_OPTIONS: dict[str, list[str]] = {
        CompressionPreset.LZW.value: (SCALE_254_ADD_NO_DATA + COMPRESS_LZW + WEBP_OVERVIEWS),
        CompressionPreset.WEBP.value: (COMPRESS_WEBP_LOSSLESS + WEBP_OVERVIEWS),
        CompressionPreset.RGBNIR_ZSTD.value: ZSTD_OPTIONS,
        CompressionPreset.DEM_ZSTD.value: ZSTD_OPTIONS,
        CompressionPreset.DEM_LERC.value: DEM_LERC,
        CompressionPreset.INTENSITY_ZSTD.value: ZSTD_OPTIONS,
    }

    preset_options: list[str] | None = PRESET_OPTIONS.get(preset)

    if preset_options is None:
        raise ValueError(f"Unsupported compression preset: {preset}")

    if rescale_to_8bit:
        preset_options = get_webp_rescaled(data_type, rescale_range, band_count, rescale_gamma=rescale_gamma) + preset_options

    return base_command + preset_options


def get_cutline_command(cutline: str | None) -> list[str]:
    """Get a `gdalwarp` command to create a virtual file (`.vrt`) which has a cutline applied and alpha added.

    Args:
        cutline: path to the cutline

    Returns:
        a list of arguments to run `gdalwarp`
    """

    gdal_command = [
        "gdalwarp",
        # Outputting a VRT makes things faster as its not recomputing everything
        "-of",
        "VRT",
        # Ensure the target has a alpha channel
        "-dstalpha",
    ]

    # Apply the cutline
    if cutline:
        gdal_command += ["-cutline", cutline]

    return gdal_command


def get_build_vrt_command(
    files: list[str],
    output: str = "output.vrt",
    epsg: int = EpsgNumber.NZTM_2000,
    add_alpha: bool = False,
    resolution: list[Decimal] | None = None,
) -> list[str]:
    """Build a VRT from a list of tiff files.

    Args:
        files: list of tiffs to build the vrt from
        output: the name of the VRT generated. Defaults to "output.vrt".
        epsg: the EPSG code (projection) of the source dataset. Defaults to 2193 (NZTM).
        add_alpha: use `-addalpha`. Defaults to False.
        resolution: set user-defined resolution [xres, yres], e.g. [1, 1]. Defaults to None = no scaling.

    Returns:
        The GDAL command to build the VRT.
    """
    # `-allow_projection_difference` is passed to workaround different coordinate system descriptions within the same EPSG
    # Having the same EPSG code for all images is already checked by `linz/argo-tasks` `tile-index-validate`
    gdal_command = ["gdalbuildvrt", "-strict", "-allow_projection_difference", "-a_srs", f"EPSG:{epsg}"]
    if add_alpha:
        gdal_command.append("-addalpha")
    if resolution is not None:
        gdal_command.extend(["-resolution", "user", "-tr"])
        gdal_command.extend(str(xy) for xy in resolution)

    gdal_command.append(output)
    gdal_command += files

    return gdal_command


def get_alpha_command() -> list[str]:
    """Get a `gdalwarp` command to create a virtual file (.vrt) which has an alpha added.

    Returns:
        a list of arguments to run `gdalwarp`
    """

    return [
        "gdalwarp",
        # Outputting a VRT makes things faster as its not recomputing everything
        "-of",
        "VRT",
        # Ensure the target has a alpha channel
        "-dstalpha",
    ]


def get_relabel_colorinterp_command() -> list[str]:
    """Get a `gdal_edit` command to relabel RGBNIR Band 4 as NIR.

    Returns:
        a list of arguments to run `gdal_edit`
    """

    return ["gdal_edit", "-colorinterp_4", "NIR"]


def get_relabel_gray_undefined_rgbnir_command() -> list[str]:
    """Get a `gdal_edit` command to relabel Gray/Undefined RGBNIR bands as Red, Green, Blue and NIR.

    Returns:
        a list of arguments to run `gdal_edit`
    """
    return ["gdal_edit", "-colorinterp_1", "red", "-colorinterp_2", "green", "-colorinterp_3", "blue", "-colorinterp_4", "NIR"]


def get_transform_srs_command(source_epsg: int, target_epsg: int) -> list[str]:
    """Get a `gdalwarp` command to transform the srs.

    Args:
        source_epsg: the EPSG code of the source file
        target_epsg: the EPSG code for the output file

    Returns:
        a list of arguments to run `gdalwarp`
    """
    return [
        "gdalwarp",
        "-of",
        "VRT",
        "-multi",
        "-wo",
        "NUM_THREADS=ALL_CPUS",
        "-s_srs",
        f"EPSG:{source_epsg}",
        "-t_srs",
        f"EPSG:{target_epsg}",
        "-r",
        "bilinear",
    ]


# pylint: disable=too-many-positional-arguments
def get_thumbnail_command(
    format_: str,
    input_: str,
    output: str,
    xsize: str,
    ysize: str,
    extra_args: list[str] | None = None,
    gdalinfo_data: GdalInfo | None = None,
) -> list[str]:
    """Get a `gdal_translate` command to create thumbnails.

    Args:
        format_: output format.
        input_: input file path.
        output: target output file path.
        xsize: sets the x size of the output file in [%].
        ysize: sets the y size of the output file in [%].
        extra_args: List of extra arguments to add to the gdal command.
        gdalinfo_data: gdalinfo of the `input_` file. Defaults to None.

    Returns:
        a list of arguments to run `gdal_translate`.
    """
    if not extra_args:
        extra_args = []
    command = [
        "gdal_translate",
        "-of",
        format_,
        input_,
        output,
        "-outsize",
        xsize,
        ysize,
    ]
    command.extend(get_gdal_band_offset(input_, gdalinfo_data, None))
    command.extend(extra_args)

    return command


def get_ascii_translate_command() -> list[str]:
    """Get a `translate` command to transform the ascii files to tiff.

    Args:

    Returns:
        a list of arguments to run `gdal_translate`
    """
    return [
        "gdal_translate",
        "-of",
        "GTiff",
        # Ensure all CPUs are used for gdal translate
        "-co",
        "num_threads=all_cpus",
        "-co",
        "COMPRESS=lzw",
    ]


def get_hillshade_command(preset: str) -> list[str]:
    """Get a `gdaldem` command to create a hillshade based on the provided HillshadePreset.

    Args:
        preset: a HillshadePreset

    Returns:
        a `gdaldem` command
    """
    gdal_command: list[str] = [
        "gdaldem",
        "hillshade",
        "-compute_edges",
    ]

    if preset == HillshadePreset.DEFAULT.value:
        gdal_command.extend(["-az", "315", "-alt", "45"])
    elif preset == HillshadePreset.IGOR.value:
        gdal_command.extend(["-igor"])

    return gdal_command


def get_footprint_command(gsd: Decimal, preset: str) -> list[str]:
    gdal_footprint_command: list[str] = [
        "gdal_footprint",
        "-t_srs",
        f"EPSG:{EpsgNumber.WGS_1984}",
        "-max_points",
        "unlimited",
        "-lco",
        "COORDINATE_PRECISION=8",
        "-simplify",
        str(get_buffer_distance(gsd)),
    ]
    if preset == CompressionPreset.RGBNIR_ZSTD.value:
        gdal_footprint_command.extend(["-b", "5"])

    return gdal_footprint_command


def get_fillnodata_command() -> list[str]:
    """
    Get a `gdal_fillnodata` command to fill nodata values in a TIFF.
    """
    return ["gdal_fillnodata", "-md", "5", "-b", "1", "-of", "GTiff"]
