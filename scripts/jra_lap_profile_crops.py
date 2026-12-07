"""Select a calibrated JRA lap PDF profile and create diagnostic cell crops.

This adapter connects the Tokyo and Chukyo geometry definitions to the shared
crop engine. It intentionally does not perform OCR or production import.
"""
from __future__ import annotations

from pathlib import Path
from PIL import Image

from jra_individual_lap_grid import (
    REFERENCE_COLUMNS, REFERENCE_HEIGHT as TOKYO_HEIGHT,
    REFERENCE_WIDTH as TOKYO_WIDTH, ROW_COUNT as TOKYO_ROWS,
    Y_BOTTOM as TOKYO_Y_BOTTOM, Y_TOP as TOKYO_Y_TOP,
)
from jra_chukyo_individual_lap_grid import (
    CHUKYO_COLUMNS, EXCLUDED_GUTTERS,
    REFERENCE_HEIGHT as CHUKYO_HEIGHT, REFERENCE_WIDTH as CHUKYO_WIDTH,
    ROW_COUNT as CHUKYO_ROWS, Y_BOTTOM as CHUKYO_Y_BOTTOM,
    Y_TOP as CHUKYO_Y_TOP, validate_chukyo_profile,
)
from jra_lap_cell_cropping import crop_profile_cells


def crop_jra_lap_page(image_path: Path, *, profile: str, output_dir: Path) -> list[dict]:
    """Crop a page with one explicitly selected, independently calibrated profile."""
    image_path = Path(image_path)
    with Image.open(image_path) as opened:
        image = opened.convert("RGB")
    if profile == "tokyo_japan_cup_2026":
        config = {
            "reference_width": TOKYO_WIDTH, "reference_height": TOKYO_HEIGHT,
            "y_top": TOKYO_Y_TOP, "y_bottom": TOKYO_Y_BOTTOM,
            "row_count": TOKYO_ROWS, "columns": REFERENCE_COLUMNS,
            "excluded_gutters": ((961, 975),),
        }
    elif profile == "chukyo_champions_cup_2026":
        validate_chukyo_profile(image_width=image.width, image_height=image.height)
        config = {
            "reference_width": CHUKYO_WIDTH, "reference_height": CHUKYO_HEIGHT,
            "y_top": CHUKYO_Y_TOP, "y_bottom": CHUKYO_Y_BOTTOM,
            "row_count": CHUKYO_ROWS, "columns": CHUKYO_COLUMNS,
            "excluded_gutters": EXCLUDED_GUTTERS,
        }
    else:
        raise ValueError(f"Unknown JRA lap PDF profile: {profile}")
    return crop_profile_cells(
        image, **config, output_dir=Path(output_dir), profile_name=profile,
    )
