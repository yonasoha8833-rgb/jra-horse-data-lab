#!/usr/bin/env python3
"""Diagnostic-only OCR crops for the JRA individual-lap PDF.

Outputs raw OCR text and TSV confidence per approximate table cell.
Nothing is parsed into race records or imported into production data.
"""
from __future__ import annotations
import json
import subprocess
from pathlib import Path
from PIL import Image, ImageOps

IMAGE = Path("jra-lap-page-1.png")
OUT = Path("jra-lap-cell-diagnostics")
REFERENCE_WIDTH, REFERENCE_HEIGHT = 1464, 1035
# Approximate boundaries estimated from the 160-dpi preview, scaled to 600 dpi.
X_BOUNDS = [54, 79, 109, 207] + [round(207 + i * (709 / 12)) for i in range(1, 13)] + [975, 1032, 1089, 1146, 1204, 1261, 1318, 1394]
Y_TOP, Y_BOTTOM, ROWS = 220, 829, 18
FIELDS = ["finish_order", "horse_no", "horse_name"] + [f"lap_{i:02d}" for i in range(1, 13)] + [
    "finish_time", "first_3f", "passage_1000m", "last_4f",
    "official_last_3f", "last_2f", "front_max_speed", "back_max_speed"
]
# Manually transcribed from this one official PDF's visible horse-number tiles.
# This is a fixed diagnostic benchmark only, not a general race-data mapping.
BENCHMARK_HORSE_NUMBERS = [8, 9, 16, 6, 4, 17, 14, 1, 10, 12, 3, 7, 18, 11, 2, 5, 15, 13]

def run_ocr(path: Path, mode: str, language: str, whitelist: str | None = None) -> dict:
    cmd = ["tesseract", str(path), "stdout", "-l", language, "--psm", mode, "tsv"]
    if whitelist:
        cmd += ["-c", f"tessedit_char_whitelist={whitelist}"]
    result = subprocess.run(cmd, check=True, capture_output=True, text=True)
    lines, words = result.stdout.splitlines(), []
    for line in lines[1:]:
        parts = line.split("\t")
        if len(parts) >= 12 and parts[11].strip():
            try:
                confidence = float(parts[10])
            except ValueError:
                confidence = -1.0
            words.append({"text": parts[11], "confidence": confidence})
    return {"raw_tsv": result.stdout, "words": words}

def run_horse_number_ocr(path: Path) -> dict:
    """Enhance white digits on the colored JRA horse-number tile; diagnostic only."""
    image = ImageOps.grayscale(Image.open(path).convert("RGB"))
    image = image.resize((image.width * 5, image.height * 5))
    attempts = []
    for threshold in (70, 85, 100, 115, 130, 145):
        prepared = image.point(lambda value: 255 if value > threshold else 0)
        prepared_path = OUT / f"{path.stem}_horse_no_threshold_{threshold}.png"
        prepared.save(prepared_path)
        for psm in ("7", "10", "13"):
            result = run_ocr(prepared_path, psm, "eng", "0123456789")
            attempts.append({
                "threshold": threshold,
                "psm": psm,
                "ocr_words": result["words"],
                "raw_tsv": result["raw_tsv"],
            })
    return {"preprocessing": "grayscale, 5x upscale, thresholds 70/85/100/115/130/145, PSM 7/10/13",
            "attempts": attempts}

def run_color_aware_ocr(path: Path) -> list[dict]:
    """Try padded grayscale, red-channel, and low-saturation bright-ink crops."""
    source = Image.open(path).convert("RGB")
    pad = 4
    canvas = Image.new("RGB", (source.width + pad * 2, source.height + pad * 2), "white")
    canvas.paste(source, (pad, pad))
    canvas = canvas.resize((canvas.width * 8, canvas.height * 8))
    variants = {
        "padded_grayscale": ImageOps.grayscale(canvas),
        "padded_red_channel": canvas.getchannel("R"),
    }
    # White digits on saturated green tiles become bright, low-saturation pixels.
    mask = []
    for red, green, blue in canvas.getdata():
        maximum, minimum = max(red, green, blue), min(red, green, blue)
        mask.append(255 if maximum > 170 and maximum - minimum < 55 else 0)
    bright_ink = Image.new("L", canvas.size)
    bright_ink.putdata(mask)
    variants["low_saturation_bright"] = bright_ink

    attempts = []
    for variant_name, prepared in variants.items():
        prepared_path = OUT / f"{path.stem}_{variant_name}.png"
        prepared.save(prepared_path)
        for psm in ("7", "10", "13"):
            result = run_ocr(prepared_path, psm, "eng", "0123456789")
            attempts.append({
                "preprocessing": variant_name,
                "psm": psm,
                "ocr_words": result["words"],
                "raw_tsv": result["raw_tsv"],
            })
    return attempts


def main() -> None:
    if not IMAGE.exists():
        raise SystemExit(f"Missing rendered image: {IMAGE}")
    OUT.mkdir(exist_ok=True)
    image = Image.open(IMAGE).convert("RGB")
    sx, sy = image.width / REFERENCE_WIDTH, image.height / REFERENCE_HEIGHT
    xb = [round(x * sx) for x in X_BOUNDS]
    y0, y1 = round(Y_TOP * sy), round(Y_BOTTOM * sy)
    row_edges = [round(y0 + i * (y1 - y0) / ROWS) for i in range(ROWS + 1)]
    report = {
        "source_image": str(IMAGE), "image_size": list(image.size),
        "method": "approximate fixed-grid diagnostic crops; coordinates are not validated for general use",
        "production_import": False, "rows": []
    }
    for row_index in range(ROWS):
        top, bottom = row_edges[row_index], row_edges[row_index + 1]
        row_result = {"row_index": row_index + 1, "cells": []}
        for col_index, field in enumerate(FIELDS):
            left, right = xb[col_index], xb[col_index + 1]
            pad_x, pad_y = max(2, round(2 * sx)), max(2, round(2 * sy))
            crop = image.crop((max(0, left + pad_x), max(0, top + pad_y),
                               min(image.width, right - pad_x), min(image.height, bottom - pad_y)))
            crop_path = OUT / f"row_{row_index + 1:02d}_{field}.png"
            crop.save(crop_path)
            if field == "horse_no":
                ocr = run_horse_number_ocr(crop_path)
            elif field == "horse_name":
                ocr = run_ocr(crop_path, "7", "jpn+eng")
            else:
                ocr = run_ocr(crop_path, "7", "eng", "0123456789.")
            row_result["cells"].append({
                "field": field, "crop": str(crop_path),
                "ocr_words": ocr.get("words", []), "raw_tsv": ocr.get("raw_tsv", ""),
                **({"preprocessing": ocr["preprocessing"], "attempts": ocr["attempts"]}
                   if "attempts" in ocr else {}),
                **({"color_aware_attempts": run_color_aware_ocr(crop_path)}
                   if field == "horse_no" else {})
            })
        report["rows"].append(row_result)
    output = OUT / "cell_ocr_raw.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"DIAGNOSTIC_ROWS={len(report['rows'])}")
    print(f"DIAGNOSTIC_CELLS={sum(len(row['cells']) for row in report['rows'])}")
    print("IMPORT_PERFORMED=false")
    horse_cells = [cell for row in report["rows"] for cell in row["cells"] if cell["field"] == "horse_no"]
    all_attempts = lambda cell: cell.get("attempts", []) + cell.get("color_aware_attempts", [])
    detected = sum(any(attempt["ocr_words"] for attempt in all_attempts(cell)) for cell in horse_cells)
    high_confidence = sum(any(float(word["confidence"]) >= 85 for attempt in all_attempts(cell) for word in attempt["ocr_words"]) for cell in horse_cells)
    print(f"HORSE_NO_CELLS_WITH_ANY_OCR={detected}/{len(horse_cells)}")
    print(f"HORSE_NO_CELLS_WITH_CONFIDENCE_GE_85={high_confidence}/{len(horse_cells)}")
    if len(horse_cells) == len(BENCHMARK_HORSE_NUMBERS):
        best_match = 0
        any_match = 0
        for expected, cell in zip(BENCHMARK_HORSE_NUMBERS, horse_cells):
            candidates = []
            for attempt in all_attempts(cell):
                for word in attempt.get("ocr_words", []):
                    digits = "".join(ch for ch in word["text"] if ch.isdigit())
                    if digits:
                        candidates.append((digits, float(word["confidence"])))
            if candidates:
                best = max(candidates, key=lambda item: item[1])
                best_match += best[0] == str(expected)
            any_match += any(value == str(expected) for value, _ in candidates)
        print(f"HORSE_NO_BENCHMARK_BEST_CONFIDENCE_EXACT={best_match}/{len(horse_cells)}")
        print(f"HORSE_NO_BENCHMARK_ANY_ATTEMPT_EXACT={any_match}/{len(horse_cells)}")
    else:
        print("HORSE_NO_BENCHMARK=SKIPPED_ROW_COUNT_MISMATCH")
    print(f"OUTPUT={output}")

if __name__ == "__main__":
    main()
