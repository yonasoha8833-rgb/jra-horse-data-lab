"""Layout profile for the 2026 Chukyo Champions Cup individual-lap PDF.

Coordinates are measured on a 1464x1035 reference raster. This profile is
diagnostic-only and must not be applied to other Chukyo PDFs without review.
"""
from __future__ import annotations

REFERENCE_WIDTH = 1464
REFERENCE_HEIGHT = 1035
Y_TOP = 222
Y_BOTTOM = 766
ROW_COUNT = 16

# (field, left, right, source_class). Blank gutter x=839..901 is excluded.
CHUKYO_COLUMNS = (
    ("finish_order", 54, 90, "official"),
    ("horse_no", 90, 126, "official"),
    ("horse_name", 126, 285, "official"),
    ("lap_01_200m", 285, 347, "tracking_reference"),
    ("lap_02_400m", 347, 409, "tracking_reference"),
    ("lap_03_600m", 409, 470, "tracking_reference"),
    ("lap_04_800m", 470, 532, "tracking_reference"),
    ("lap_05_1000m", 532, 594, "tracking_reference"),
    ("lap_06_1200m", 594, 655, "tracking_reference"),
    ("lap_07_1400m", 655, 716, "tracking_reference"),
    ("lap_08_1600m", 716, 777, "tracking_reference"),
    ("lap_09_1800m", 777, 839, "tracking_reference"),
    ("finish_time", 901, 960, "official"),
    ("first_3f", 960, 1019, "official"),
    ("passage_1000m", 1019, 1079, "tracking_reference"),
    ("last_4f", 1079, 1139, "tracking_reference"),
    ("official_last_3f", 1139, 1198, "official"),
    ("last_2f", 1198, 1258, "tracking_reference"),
    ("front_max_speed", 1258, 1324, "tracking_reference"),
    ("back_max_speed", 1324, 1393, "tracking_reference"),
)
EXCLUDED_GUTTERS = ((839, 901),)


def validate_chukyo_profile(*, image_width: int, image_height: int) -> dict:
    """Fail closed unless image geometry matches the calibrated page aspect."""
    if min(image_width, image_height) <= 0:
        raise ValueError("Image dimensions must be positive")
    sx = image_width / REFERENCE_WIDTH
    sy = image_height / REFERENCE_HEIGHT
    delta = abs(sx - sy) / max(sx, sy)
    if delta > 0.01:
        raise ValueError("Rendered page aspect ratio differs from Chukyo reference")
    previous_right = -1
    names = set()
    for name, left, right, source_class in CHUKYO_COLUMNS:
        if name in names or not name:
            raise ValueError("Column names must be non-empty and unique")
        names.add(name)
        if not (0 <= left < right <= REFERENCE_WIDTH):
            raise ValueError(f"Column {name} falls outside the reference page")
        if left < previous_right:
            raise ValueError("Column regions must be ordered and non-overlapping")
        if source_class not in {"official", "tracking_reference"}:
            raise ValueError(f"Unsupported source class for {name}")
        previous_right = right
    for left, right in EXCLUDED_GUTTERS:
        if not (0 <= left < right <= REFERENCE_WIDTH):
            raise ValueError("Excluded gutter falls outside the reference page")
        if any(left < col_right and right > col_left
               for _, col_left, col_right, _ in CHUKYO_COLUMNS):
            raise ValueError("Excluded gutter overlaps a field")
    return {
        "passed": True,
        "image_size": [image_width, image_height],
        "reference_size": [REFERENCE_WIDTH, REFERENCE_HEIGHT],
        "scale_x": sx, "scale_y": sy, "relative_scale_delta": delta,
        "row_count": ROW_COUNT, "lap_field_count": 9,
        "column_count": len(CHUKYO_COLUMNS),
        "excluded_gutters": [list(item) for item in EXCLUDED_GUTTERS],
        "coordinate_scope": "2026_chukyo_champions_cup_reference_only",
        "production_import": False,
    }
