#!/usr/bin/env python3
"""Diagnostic-only OCR over explicitly calibrated JRA lap PDF profiles."""
from __future__ import annotations
import argparse
import json
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from jra_lap_profile_crops import crop_jra_lap_page


def _parse_tsv(text: str) -> list[dict]:
    words = []
    for line in text.splitlines()[1:]:
        parts = line.split("\t")
        if len(parts) >= 12 and parts[11].strip():
            try:
                confidence = float(parts[10])
            except ValueError:
                confidence = -1.0
            words.append({"text": parts[11], "confidence": confidence})
    return words


def _run_tesseract(path: Path, lang: str, config: list[str]) -> dict:
    result = subprocess.run(
        ["tesseract", str(path), "stdout", "-l", lang, *config, "tsv"],
        check=True, capture_output=True, text=True,
    )
    return {"words": _parse_tsv(result.stdout), "raw_tsv": result.stdout}


def ocr_cell(path: Path, field: str) -> dict:
    """OCR each field by meaning; retain horse-number alternatives separately.

    Horse-number boxes have colored backgrounds and either dark or white digits.
    The raw crop remains the primary diagnostic. A grayscale 2x candidate is
    recorded separately; it is never selected, merged, or treated as truth.
    """
    numeric = field != "horse_name"
    lang = "eng" if numeric else "jpn+eng"
    config = ["--psm", "7"]
    if numeric:
        config += ["-c", "tessedit_char_whitelist=0123456789."]
    primary = _run_tesseract(path, lang, config)
    alternates = []

    if field == "horse_no":
        from PIL import Image, ImageOps

        with tempfile.TemporaryDirectory(prefix="jra-horse-no-") as temp_dir:
            with Image.open(path) as image:
                gray = ImageOps.grayscale(image.convert("RGB"))
                enlarged_size = (gray.width * 2, gray.height * 2)
                gray = gray.resize(enlarged_size, Image.Resampling.LANCZOS)
                enhanced = ImageOps.autocontrast(gray)
                histogram = enhanced.histogram()
                total = sum(histogram)
                weighted_total = sum(index * count for index, count in enumerate(histogram))
                background_weight = 0
                background_sum = 0
                best_variance = -1.0
                threshold = 127
                for level, count in enumerate(histogram):
                    background_weight += count
                    if background_weight == 0:
                        continue
                    foreground_weight = total - background_weight
                    if foreground_weight == 0:
                        break
                    background_sum += level * count
                    background_mean = background_sum / background_weight
                    foreground_mean = (weighted_total - background_sum) / foreground_weight
                    variance = background_weight * foreground_weight * (
                        background_mean - foreground_mean
                    ) ** 2
                    if variance > best_variance:
                        best_variance = variance
                        threshold = level

                binary = enhanced.point(
                    lambda value: 255 if value > threshold else 0, mode="1"
                ).convert("L")
                # A second threshold candidate removes the colored saddlecloth
                # background by working on the inner number area, not the full crop.
                # This is retained as a separate diagnostic candidate only.
                width, height = image.size
                inner = ImageOps.grayscale(image.convert("RGB")).crop((
                    int(width * 0.08), int(height * 0.08),
                    int(width * 0.94), int(height * 0.92),
                ))
                inner = inner.resize((
                    max(1, int(inner.width * 4)),
                    max(1, int(inner.height * 4)),
                ), Image.Resampling.LANCZOS)
                inner_histogram = inner.histogram()
                inner_total = sum(inner_histogram)
                inner_weighted_total = sum(
                    index * count for index, count in enumerate(inner_histogram)
                )
                inner_background_weight = 0
                inner_background_sum = 0
                inner_best_variance = -1.0
                inner_threshold = 127
                for level, count in enumerate(inner_histogram):
                    inner_background_weight += count
                    if inner_background_weight == 0:
                        continue
                    inner_foreground_weight = inner_total - inner_background_weight
                    if inner_foreground_weight == 0:
                        break
                    inner_background_sum += level * count
                    inner_background_mean = (
                        inner_background_sum / inner_background_weight
                    )
                    inner_foreground_mean = (
                        inner_weighted_total - inner_background_sum
                    ) / inner_foreground_weight
                    inner_variance = (
                        inner_background_weight * inner_foreground_weight
                        * (inner_background_mean - inner_foreground_mean) ** 2
                    )
                    if inner_variance > inner_best_variance:
                        inner_best_variance = inner_variance
                        inner_threshold = level
                inner_otsu = inner.point(
                    lambda value: 0 if value < inner_threshold else 255,
                    mode="1",
                ).convert("L")

                variants = [
                    ("grayscale_autocontrast_2x", enhanced),
                    ("otsu_black_on_white_2x", binary),
                    ("otsu_white_on_black_2x", ImageOps.invert(binary)),
                    ("inner_gray_otsu_4x_psm10", inner_otsu),
                ]
                for method, variant in variants:
                    alternate_path = Path(temp_dir) / f"{method}.png"
                    variant.save(alternate_path)
                    alternate_config = (
                        ["--psm", "10", "-c", "tessedit_char_whitelist=0123456789"]
                        if method == "inner_gray_otsu_4x_psm10" else config
                    )
                    alternate = _run_tesseract(alternate_path, lang, alternate_config)
                    alternates.append({
                        "method": method,
                        "words": alternate["words"],
                        "raw_tsv": alternate["raw_tsv"],
                    })

    return {
        "words": primary["words"],
        "raw_tsv": primary["raw_tsv"],
        "alternates": alternates,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--profile", required=True, choices=(
        "tokyo_japan_cup_2026", "chukyo_champions_cup_2026"))
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()

    crops = crop_jra_lap_page(args.image, profile=args.profile, output_dir=args.output_dir)
    cells = []
    for item in crops:
        crop_path = Path(item["crop"])
        recognized = ocr_cell(crop_path, item["field"])
        cells.append({**item, "ocr_words": recognized["words"],
                      "ocr_alternates": recognized["alternates"],
                      "raw_tsv": recognized["raw_tsv"], "human_review_status": "pending",
                      "production_eligible": False})
    summary = {
        "profile": args.profile, "source_image": str(args.image),
        "image_size": None, "cell_count": len(cells),
        "cells_with_candidates": sum(bool(cell["ocr_words"]) for cell in cells),
        "cells_without_candidates": sum(not cell["ocr_words"] for cell in cells),
        "field_counts": dict(Counter(cell["field"] for cell in cells)),
        "cells": cells,
        "policy": {"diagnostic_only": True, "production_import": False,
                   "auto_fill": False, "validation_relaxed": False,
                   "ocr_is_not_ground_truth": True,
                   "horse_no_alternates_are_not_auto_selected": True},
    }
    from PIL import Image
    with Image.open(args.image) as image:
        summary["image_size"] = list(image.size)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"PROFILE={args.profile}")
    print(f"CELLS={len(cells)}")
    print(f"CELLS_WITH_OCR={summary['cells_with_candidates']}")
    print(f"CELLS_WITHOUT_OCR={summary['cells_without_candidates']}")
    print("PRODUCTION_IMPORT=false")


if __name__ == "__main__":
    main()
