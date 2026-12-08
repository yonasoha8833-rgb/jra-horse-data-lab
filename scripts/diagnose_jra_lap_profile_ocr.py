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
            alternate_path = Path(temp_dir) / "horse_no_grayscale_2x.png"
            with Image.open(path) as image:
                gray = ImageOps.grayscale(image.convert("RGB"))
                gray = gray.resize(
                    (gray.width * 2, gray.height * 2), Image.Resampling.LANCZOS
                )
                gray.save(alternate_path)
            alternate = _run_tesseract(alternate_path, lang, config)
            alternates.append({
                "method": "grayscale_2x_psm7",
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
