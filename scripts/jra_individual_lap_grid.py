"""Fail-closed geometry checks for the one-PDF JRA lap diagnostic grid.

This validates image geometry against a fixed reference page. It does not
calibrate coordinates for other races, layouts, or PDF revisions.
"""
from __future__ import annotations

REFERENCE_WIDTH = 1464
REFERENCE_HEIGHT = 1035
Y_TOP = 220
Y_BOTTOM = 829
ROW_COUNT = 18

# Pixel regions measured from the rendered first page of the reference PDF.
# The narrow blank gutter between the 2400m split and official summary columns
# (x=961..975) is intentionally excluded rather than assigned to a field.
REFERENCE_COLUMNS = (
    ("finish_order", 55, 79),
    ("horse_no", 79, 109),
    ("horse_name", 109, 207),
    ("lap_01", 207, 266),
    ("lap_02", 266, 325),
    ("lap_03", 325, 384),
    ("lap_04", 384, 443),
    ("lap_05", 443, 502),
    ("lap_06", 502, 562),
    ("lap_07", 562, 621),
    ("lap_08", 621, 680),
    ("lap_09", 680, 739),
    ("lap_10", 739, 798),
    ("lap_11", 798, 857),
    ("lap_12", 857, 916),
    ("finish_time", 975, 1032),
    ("first_3f", 1032, 1089),
    ("passage_1000m", 1089, 1146),
    ("last_4f", 1146, 1204),
    ("official_last_3f", 1204, 1261),
    ("last_2f", 1261, 1318),
    ("front_max_speed", 1318, 1360),
    ("back_max_speed", 1360, 1404),
)


def _validate_dimensions(reference_width, reference_height, image_width, image_height,
                         y_top, y_bottom, row_count):
    if min(reference_width, reference_height, image_width, image_height) <= 0:
        raise ValueError("Grid dimensions must be positive")
    if row_count <= 0:
        raise ValueError("Grid row count must be positive")
    if not (0 <= y_top < y_bottom <= reference_height):
        raise ValueError("Y boundaries fall outside the reference page")
    scale_x = image_width / reference_width
    scale_y = image_height / reference_height
    relative_scale_delta = abs(scale_x - scale_y) / max(scale_x, scale_y)
    if relative_scale_delta > 0.01:
        raise ValueError("Rendered page aspect ratio differs from the calibrated reference")
    return scale_x, scale_y, relative_scale_delta


def validate_reference_grid(
    *, reference_width: int, reference_height: int, image_width: int, image_height: int,
    x_bounds: list[int], y_top: int, y_bottom: int, row_count: int, field_count: int,
) -> dict:
    """Validate a contiguous fixed grid; retained for existing callers/tests."""
    if row_count <= 0 or field_count <= 0:
        raise ValueError("Grid row and field counts must be positive")
    if len(x_bounds) != field_count + 1:
        raise ValueError("X boundary count must equal field count plus one")
    if any(left >= right for left, right in zip(x_bounds, x_bounds[1:])):
        raise ValueError("X boundaries must be strictly increasing")
    if x_bounds[0] < 0 or x_bounds[-1] > reference_width:
        raise ValueError("X boundaries fall outside the reference page")
    scale_x, scale_y, relative_scale_delta = _validate_dimensions(
        reference_width, reference_height, image_width, image_height,
        y_top, y_bottom, row_count,
    )
    return {
        "passed": True, "reference_size": [reference_width, reference_height],
        "image_size": [image_width, image_height], "scale_x": scale_x,
        "scale_y": scale_y, "relative_scale_delta": relative_scale_delta,
        "row_count": row_count, "field_count": field_count,
        "coordinate_scope": "single_reference_pdf_only", "production_import": False,
    }


def validate_reference_columns(
    *, reference_width: int, reference_height: int, image_width: int, image_height: int,
    column_regions: tuple[tuple[str, int, int], ...], y_top: int, y_bottom: int,
    row_count: int, field_count: int,
) -> dict:
    """Validate explicit field rectangles while allowing intentional blank gutters."""
    if field_count <= 0 or len(column_regions) != field_count:
        raise ValueError("Column region count must equal field count")
    names = [region[0] for region in column_regions]
    if any(not name for name in names) or len(set(names)) != len(names):
        raise ValueError("Column field names must be non-empty and unique")
    previous_right = -1
    for name, left, right in column_regions:
        if not (0 <= left < right <= reference_width):
            raise ValueError(f"Column {name} falls outside the reference page or has invalid width")
        if left < previous_right:
            raise ValueError("Column regions must be ordered and non-overlapping")
        previous_right = right
    scale_x, scale_y, relative_scale_delta = _validate_dimensions(
        reference_width, reference_height, image_width, image_height,
        y_top, y_bottom, row_count,
    )
    return {
        "passed": True, "reference_size": [reference_width, reference_height],
        "image_size": [image_width, image_height], "scale_x": scale_x,
        "scale_y": scale_y, "relative_scale_delta": relative_scale_delta,
        "row_count": row_count, "field_count": field_count,
        "coordinate_scope": "single_reference_pdf_only", "production_import": False,
        "column_layout": "explicit_regions_with_excluded_gutters",
    }
