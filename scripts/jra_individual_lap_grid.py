"""Fail-closed geometry checks for the one-PDF JRA lap diagnostic grid.

This validates image geometry against a fixed reference page. It does not
calibrate coordinates for other races, layouts, or PDF revisions.
"""
from __future__ import annotations


def validate_reference_grid(
    *,
    reference_width: int,
    reference_height: int,
    image_width: int,
    image_height: int,
    x_bounds: list[int],
    y_top: int,
    y_bottom: int,
    row_count: int,
    field_count: int,
) -> dict:
    """Validate fixed-grid dimensions and rendering aspect ratio before OCR."""
    if min(reference_width, reference_height, image_width, image_height) <= 0:
        raise ValueError("Grid dimensions must be positive")
    if row_count <= 0 or field_count <= 0:
        raise ValueError("Grid row and field counts must be positive")
    if len(x_bounds) != field_count + 1:
        raise ValueError("X boundary count must equal field count plus one")
    if any(left >= right for left, right in zip(x_bounds, x_bounds[1:])):
        raise ValueError("X boundaries must be strictly increasing")
    if x_bounds[0] < 0 or x_bounds[-1] > reference_width:
        raise ValueError("X boundaries fall outside the reference page")
    if not (0 <= y_top < y_bottom <= reference_height):
        raise ValueError("Y boundaries fall outside the reference page")

    scale_x = image_width / reference_width
    scale_y = image_height / reference_height
    relative_scale_delta = abs(scale_x - scale_y) / max(scale_x, scale_y)
    if relative_scale_delta > 0.01:
        raise ValueError("Rendered page aspect ratio differs from the calibrated reference")

    return {
        "passed": True,
        "reference_size": [reference_width, reference_height],
        "image_size": [image_width, image_height],
        "scale_x": scale_x,
        "scale_y": scale_y,
        "relative_scale_delta": relative_scale_delta,
        "row_count": row_count,
        "field_count": field_count,
        "coordinate_scope": "single_reference_pdf_only",
        "production_import": False,
    }
