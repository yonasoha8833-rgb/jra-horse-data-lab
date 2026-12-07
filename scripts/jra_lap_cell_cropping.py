"""Shared, fail-closed cell cropping for calibrated JRA lap PDF layouts.

This module only creates diagnostic image crops and metadata. It does not run
OCR, infer values, validate race results, or authorize production imports.
"""
from __future__ import annotations

from pathlib import Path
from PIL import Image


def crop_profile_cells(
    image: Image.Image,
    *,
    reference_width: int,
    reference_height: int,
    y_top: int,
    y_bottom: int,
    row_count: int,
    columns: tuple[tuple, ...],
    output_dir: Path,
    profile_name: str,
    excluded_gutters: tuple[tuple[int, int], ...] = (),
    aspect_tolerance: float = 0.01,
) -> list[dict]:
    """Crop every named cell using one independently calibrated page profile."""
    if min(reference_width, reference_height, image.width, image.height, row_count) <= 0:
        raise ValueError("Image, reference, and row dimensions must be positive")
    if not (0 <= y_top < y_bottom <= reference_height):
        raise ValueError("Row boundaries fall outside the reference page")
    sx, sy = image.width / reference_width, image.height / reference_height
    delta = abs(sx - sy) / max(sx, sy)
    if delta > aspect_tolerance:
        raise ValueError("Rendered page aspect ratio differs from calibrated profile")
    previous_right = -1
    names = set()
    for item in columns:
        if len(item) not in (3, 4):
            raise ValueError("Each column must contain name, left, right, and optional source class")
        name, left, right = item[:3]
        if not name or name in names:
            raise ValueError("Column names must be non-empty and unique")
        names.add(name)
        if not (0 <= left < right <= reference_width) or left < previous_right:
            raise ValueError("Column regions must be in-bounds, ordered, and non-overlapping")
        previous_right = right
    for left, right in excluded_gutters:
        if not (0 <= left < right <= reference_width):
            raise ValueError("Excluded gutter falls outside the reference page")
        if any(left < item[2] and right > item[1] for item in columns):
            raise ValueError("Excluded gutter overlaps a field")

    output_dir.mkdir(parents=True, exist_ok=True)
    y0, y1 = round(y_top * sy), round(y_bottom * sy)
    row_edges = [round(y0 + index * (y1 - y0) / row_count)
                 for index in range(row_count + 1)]
    crops = []
    for row_index in range(row_count):
        top, bottom = row_edges[row_index], row_edges[row_index + 1]
        for item in columns:
            field, left_ref, right_ref = item[:3]
            source_class = item[3] if len(item) == 4 else "unspecified"
            left, right = round(left_ref * sx), round(right_ref * sx)
            pad_x, pad_y = max(1, round(2 * sx)), max(1, round(2 * sy))
            bounds = (max(0, left + pad_x), max(0, top + pad_y),
                      min(image.width, right - pad_x), min(image.height, bottom - pad_y))
            if bounds[0] >= bounds[2] or bounds[1] >= bounds[3]:
                raise ValueError(f"Cell crop is empty: row {row_index + 1}, {field}")
            crop_path = output_dir / f"row_{row_index + 1:02d}_{field}.png"
            image.crop(bounds).save(crop_path)
            crops.append({
                "profile": profile_name, "row_index": row_index + 1,
                "field": field, "source_class": source_class,
                "crop": str(crop_path), "bounds": list(bounds),
                "production_eligible": False,
            })
    return crops
