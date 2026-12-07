#!/usr/bin/env python3
"""Diagnostic-only OCR over explicitly calibrated JRA lap PDF profiles."""
from __future__ import annotations
import argparse
import json
import subprocess
from collections import Counter
from pathlib import Path

from jra_lap_profile_crops import crop_jra_lap_page


def ocr_cell(path: Path, field: str) -> dict:
    """Choose OCR language from the field meaning, not its source provenance.

    Both official and tracking-reference columns contain numeric values; the
    horse-name column is Japanese text even though its source is official.
    """
    numeric = field != "horse_name"
    lang = "eng" if numeric else "jpn+eng"
    config = ["--psm", "7"]
    if numeric:
        config += ["-c", "tessedit_char_whitelist=0123456789."]
    result = subprocess.run(
        ["tesseract", str(path), "stdout", "-l", lang, *config, "tsv"],
        check=True, capture_output=True, text=True,
    )
    words = []
    for line in result.stdout.splitlines()[1:]:
        parts = line.split("\t")
        if len(parts) >= 12 and parts[11].strip():
            try:
                confidence = float(parts[10])
            except ValueError:
                confidence = -1.0
            words.append({"text": parts[11], "confidence": confidence})
    return {"words": words, "raw_tsv": result.stdout}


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
                      "raw_tsv": recognized["raw_tsv"], "human_review_status": "pending",
                      "production_eligible": False})
    by_field = {}
    for cell in cells:
        values = [word["text"] for word in cell["ocr_words"]]
        by_field.setdefault(cell["field"], []).append(values)
    summary = {
        "profile": args.profile, "source_image": str(args.image),
        "image_size": None, "cell_count": len(cells),
        "cells_with_candidates": sum(bool(cell["ocr_words"]) for cell in cells),
        "cells_without_candidates": sum(not cell["ocr_words"] for cell in cells),
        "field_counts": dict(Counter(cell["field"] for cell in cells)),
        "cells": cells,
        "policy": {"diagnostic_only": True, "production_import": False,
                   "auto_fill": False, "validation_relaxed": False,
                   "ocr_is_not_ground_truth": True},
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
