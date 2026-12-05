#!/usr/bin/env python3
"""Diagnostic-only OCR crops for the JRA individual-lap PDF.

Outputs raw OCR text and TSV confidence per approximate table cell.
Nothing is parsed into race records or imported into production data.
"""
from __future__ import annotations
import json
import re
import subprocess
from pathlib import Path
from PIL import Image, ImageOps
from jra_individual_lap_grid import validate_reference_grid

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


def run_lap_cell_ocr(path: Path) -> list[dict]:
    """Read the complete split cell with conservative PSM 7 variants; diagnostic only."""
    source = Image.open(path).convert("RGB")
    # Keep the full numeral and decimal point. Earlier border trimming cut into
    # some glyphs and made colored row bands produce false extra digits.
    gray = ImageOps.grayscale(source).resize((source.width * 4, source.height * 4))
    attempts = []
    for threshold in (None, 95, 120, 145, 170, 195):
        prepared = gray if threshold is None else gray.point(
            lambda value, cutoff=threshold: 255 if value > cutoff else 0
        )
        label = "grayscale" if threshold is None else f"threshold_{threshold}"
        prepared_path = OUT / f"{path.stem}_lap_full_{label}.png"
        prepared.save(prepared_path)
        result = run_ocr(prepared_path, "7", "eng", "0123456789.")
        candidates = []
        for word in result["words"]:
            value = "".join(ch for ch in str(word["text"]) if ch.isdigit() or ch == ".")
            if value:
                candidates.append({"value": value, "confidence": word["confidence"]})
        attempts.append({"preprocessing": label, "psm": "7", "candidates": candidates,
                         "raw_tsv": result["raw_tsv"]})
    return attempts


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


def run_interior_tile_ocr(path: Path) -> list[dict]:
    """OCR the numeral area after removing colored tile borders and row bands."""
    source = Image.open(path).convert("RGB")
    width, height = source.size
    # Keep the full numeral height while excluding the top header stripe,
    # left border, and bottom table rule included by approximate grid crops.
    source = source.crop((round(width * 0.12), round(height * 0.17),
                         round(width * 0.96), round(height * 0.98)))
    source = source.resize((source.width * 8, source.height * 8))
    variants = {
        "grayscale": ImageOps.grayscale(source),
        "red_channel": source.getchannel("R"),
        "green_channel": source.getchannel("G"),
        "blue_channel": source.getchannel("B"),
    }
    attempts = []
    for variant_name, image in variants.items():
        for threshold in (100, 140, 170, 200, 220):
            prepared = image.point(lambda value: 255 if value > threshold else 0)
            prepared_path = OUT / f"{path.stem}_interior_{variant_name}_{threshold}.png"
            prepared.save(prepared_path)
            for psm in ("7", "10"):
                result = run_ocr(prepared_path, psm, "eng", "0123456789")
                attempts.append({
                    "preprocessing": f"interior_{variant_name}_threshold_{threshold}",
                    "psm": psm,
                    "ocr_words": result["words"],
                    "raw_tsv": result["raw_tsv"],
                })
    return attempts



def run_shape_preserving_tile_ocr(path: Path) -> list[dict]:
    """Retain glyph contours while thresholding dark numerals on light tiles."""
    source = Image.open(path).convert("RGB")
    width, height = source.size
    source = source.crop((round(width * 0.12), round(height * 0.17),
                          round(width * 0.96), round(height * 0.98)))
    gray = ImageOps.grayscale(source).resize((source.width * 8, source.height * 8))
    attempts = []
    for threshold in (70, 110, 150, 170):
        # Preserve the dark numeral as foreground; avoid aggressive channel masks.
        prepared = gray.point(lambda value: 255 if value > threshold else 0)
        prepared_path = OUT / f"{path.stem}_shape_preserving_{threshold}.png"
        prepared.save(prepared_path)
        for psm in ("8", "13"):
            result = run_ocr(prepared_path, psm, "eng", "0123456789")
            attempts.append({
                "preprocessing": f"shape_preserving_gray_threshold_{threshold}",
                "psm": psm,
                "ocr_words": result["words"],
                "raw_tsv": result["raw_tsv"],
            })
    return attempts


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



def run_segmented_digit_ocr(path: Path) -> list[dict]:
    """Segment the colored tile's individual digits before OCR; diagnostic only."""
    source = Image.open(path).convert("RGB")
    pixels = list(source.getdata())
    bright = []
    dark = []
    for red, green, blue in pixels:
        maximum, minimum = max(red, green, blue), min(red, green, blue)
        bright.append(255 if maximum > 170 and maximum - minimum < 55 else 0)
        dark.append(255 if maximum < 90 and maximum - minimum < 55 else 0)

    # Choose neutral white ink (white digits on green) or neutral dark ink
    # (black digits on pink) by the stronger central-ink population.
    width, height = source.size
    def central_count(mask: list[int]) -> int:
        total = 0
        for y in range(height // 5, height * 4 // 5):
            start, end = y * width + width // 8, y * width + width * 7 // 8
            total += sum(1 for value in mask[start:end] if value)
        return total
    mask = bright if central_count(bright) >= central_count(dark) else dark
    ink = Image.new("L", source.size)
    ink.putdata(mask)

    # Find separate digit columns from the vertical projection. Ignore sparse
    # antialiasing noise; the tile's two numerals have a visible inter-digit gap.
    column_counts = [sum(1 for y in range(height) if mask[y * width + x]) for x in range(width)]
    active = [count >= 2 for count in column_counts]
    spans = []
    start = None
    for x, is_active in enumerate(active + [False]):
        if is_active and start is None:
            start = x
        elif not is_active and start is not None:
            if x - start >= 3:
                spans.append((start, x))
            start = None
    # Merge tiny breaks within a glyph, but retain the clear gap between digits.
    merged = []
    for span in spans:
        if merged and span[0] - merged[-1][1] <= 2:
            merged[-1] = (merged[-1][0], span[1])
        else:
            merged.append(span)
    spans = [span for span in merged if 5 <= span[1] - span[0] <= width * 0.48]
    attempts = []
    if not 1 <= len(spans) <= 2:
        return attempts

    recognized = []
    for left, right in spans:
        ys = [y for y in range(height) if any(mask[y * width + x] for x in range(left, right))]
        if not ys:
            return attempts
        top, bottom = max(0, min(ys) - 3), min(height, max(ys) + 4)
        digit = ink.crop((max(0, left - 3), top, min(width, right + 3), bottom))
        digit = ImageOps.expand(digit, border=12, fill=0)
        digit = digit.resize((digit.width * 5, digit.height * 5))
        digit_path = OUT / f"{path.stem}_seg_digit_{len(recognized) + 1}.png"
        digit.save(digit_path)
        candidates = []
        for psm in ("8", "10", "13"):
            result = run_ocr(digit_path, psm, "eng", "0123456789")
            for word in result["words"]:
                value = "".join(ch for ch in word["text"] if ch.isdigit())
                if len(value) == 1:
                    candidates.append((value, float(word["confidence"]), psm))
        if not candidates:
            return attempts
        best = max(candidates, key=lambda item: item[1])
        holes = count_enclosed_background_regions(ImageOps.invert(digit))
        recognized.append((best[0], best[1], best[2], holes))

    combined = "".join(item[0] for item in recognized)
    confidence = sum(item[1] for item in recognized) / len(recognized)
    attempts.append({
        "preprocessing": "adaptive_neutral_ink_component_segmentation",
        "psm": "8+10+13",
        "ocr_words": [{"text": combined, "confidence": confidence}],
        "digit_candidates": [
            {"text": value, "confidence": score, "psm": psm,
             "enclosed_background_regions": holes}
            for value, score, psm, holes in recognized
        ],
    })
    return attempts



def count_enclosed_background_regions(image: Image.Image) -> int:
    """Count enclosed white regions in a black-ink digit crop; diagnostic only."""
    gray = ImageOps.grayscale(image)
    width, height = gray.size
    pixels = list(gray.getdata())
    background = [value >= 128 for value in pixels]
    visited = [False] * len(background)
    from collections import deque
    queue = deque()
    # Flood-fill exterior background from every image border pixel.
    for x in range(width):
        for y in (0, height - 1):
            index = y * width + x
            if background[index] and not visited[index]:
                visited[index] = True
                queue.append(index)
    for y in range(height):
        for x in (0, width - 1):
            index = y * width + x
            if background[index] and not visited[index]:
                visited[index] = True
                queue.append(index)
    def visit_neighbors(index: int) -> None:
        x, y = index % width, index // width
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= nx < width and 0 <= ny < height:
                neighbor = ny * width + nx
                if background[neighbor] and not visited[neighbor]:
                    visited[neighbor] = True
                    queue.append(neighbor)
    while queue:
        visit_neighbors(queue.popleft())
    holes = 0
    for index, is_background in enumerate(background):
        if is_background and not visited[index]:
            holes += 1
            visited[index] = True
            queue.append(index)
            while queue:
                visit_neighbors(queue.popleft())
    return holes


def run_interior_segmented_digit_ocr(path: Path) -> list[dict]:
    """Retry segmentation after excluding tile borders and header/footer bands."""
    source = Image.open(path).convert("RGB")
    width, height = source.size
    # The fixed-grid cell includes colored tile borders and adjacent row shading.
    # Restrict the mask to the central numeral band to avoid border pixels joining digits.
    source = source.crop((round(width * 0.12), round(height * 0.25),
                         round(width * 0.95), round(height * 0.75)))
    width, height = source.size
    bright, dark = [], []
    for red, green, blue in source.getdata():
        maximum, minimum = max(red, green, blue), min(red, green, blue)
        bright.append(255 if maximum > 170 and maximum - minimum < 55 else 0)
        dark.append(255 if maximum < 90 and maximum - minimum < 55 else 0)
    mask = bright if sum(bright) >= sum(dark) else dark
    ink = Image.new("L", source.size)
    ink.putdata(mask)
    column_counts = [sum(1 for y in range(height) if mask[y * width + x]) for x in range(width)]
    active = [count >= 2 for count in column_counts]
    spans, start = [], None
    for x, is_active in enumerate(active + [False]):
        if is_active and start is None:
            start = x
        elif not is_active and start is not None:
            if x - start >= 3:
                spans.append((start, x))
            start = None
    merged = []
    for span in spans:
        if merged and span[0] - merged[-1][1] <= 2:
            merged[-1] = (merged[-1][0], span[1])
        else:
            merged.append(span)
    spans = [span for span in merged if 5 <= span[1] - span[0] <= width * 0.48]
    if not 1 <= len(spans) <= 2:
        return []
    recognized = []
    for left, right in spans:
        ys = [y for y in range(height) if any(mask[y * width + x] for x in range(left, right))]
        if not ys:
            return []
        top, bottom = max(0, min(ys) - 3), min(height, max(ys) + 4)
        digit = ink.crop((max(0, left - 3), top, min(width, right + 3), bottom))
        digit = ImageOps.invert(digit)
        digit = ImageOps.expand(digit, border=12, fill=255)
        digit = digit.resize((digit.width * 8, digit.height * 8))
        digit_path = OUT / f"{path.stem}_interior_seg_digit_{len(recognized) + 1}.png"
        digit.save(digit_path)
        candidates = []
        for psm in ("8", "10", "13"):
            result = run_ocr(digit_path, psm, "eng", "0123456789")
            for word in result["words"]:
                value = "".join(ch for ch in word["text"] if ch.isdigit())
                if len(value) == 1:
                    candidates.append((value, float(word["confidence"]), psm))
        if not candidates:
            return []
        recognized.append(max(candidates, key=lambda item: item[1]))
    combined = "".join(item[0] for item in recognized)
    confidence = sum(item[1] for item in recognized) / len(recognized)
    return [{
        "preprocessing": "interior_tile_band_digit_segmentation",
        "psm": "8+10+13",
        "ocr_words": [{"text": combined, "confidence": confidence}],
        "digit_candidates": [
            {"text": value, "confidence": score, "psm": psm}
            for value, score, psm in recognized
        ],
    }]


def summarize_lap_candidates(attempts: list[dict]) -> dict:
    """Summarize repeated OCR candidates without declaring a value verified."""
    votes = {}
    best_confidence = {}
    for attempt in attempts:
        # One best candidate per threshold/PSM attempt prevents word duplication.
        for candidate in attempt.get("candidates", []):
            value = candidate["value"]
            confidence = float(candidate["confidence"])
            # Official 200m split cells are decimal seconds (e.g. 11.8).
            # Reject malformed OCR strings such as "118" or "11.38";
            # retain them in raw attempts for later inspection.
            if confidence < 0 or not re.fullmatch(r"\d{1,2}\.\d", value):
                continue
            key = value
            votes[key] = votes.get(key, 0) + 1
            best_confidence[key] = max(best_confidence.get(key, -1), confidence)
    ranked = sorted(votes.items(), key=lambda item: (-item[1], item[0]))
    return {
        "candidate_counts": [{"value": value, "attempt_count": count,
                              "best_confidence": best_confidence[value]}
                             for value, count in ranked],
        "ambiguous": len(ranked) == 0 or (len(ranked) > 1 and ranked[0][1] == ranked[1][1]),
        "verified": False,
        "production_eligible": False,
    }


def summarize_candidate_families(cell: dict) -> dict:
    """Summarize one best candidate per preprocessing family; diagnostic only."""
    families = ("attempts", "color_aware_attempts", "segmented_digit_attempts",
                "interior_segmented_digit_attempts", "interior_tile_ocr_attempts",
                "shape_preserving_attempts")
    family_best = {}
    for family in families:
        candidates = []
        for attempt in cell.get(family, []):
            for word in attempt.get("ocr_words", []):
                digits = "".join(ch for ch in str(word.get("text", "")) if ch.isdigit())
                if digits:
                    candidates.append({"value": digits, "confidence": float(word.get("confidence", -1))})
        if candidates:
            family_best[family] = max(candidates, key=lambda item: item["confidence"])
    # Independent color-channel agreement is a separate diagnostic family.
    # Require at least two distinct channels to produce the same value with
    # confidence >= 85; this remains diagnostic-only and never enables import.
    channel_votes = {}
    for attempt in cell.get("interior_tile_ocr_attempts", []):
        prep = str(attempt.get("preprocessing", ""))
        if not prep.startswith("interior_"):
            continue
        channel = prep.split("_threshold_", 1)[0].replace("interior_", "", 1)
        if channel not in ("grayscale", "red_channel", "green_channel", "blue_channel"):
            continue
        for word in attempt.get("ocr_words", []):
            value = "".join(ch for ch in str(word.get("text", "")) if ch.isdigit())
            confidence = float(word.get("confidence", -1))
            if value and confidence >= 85:
                current = channel_votes.setdefault(channel, {})
                if value not in current or confidence > current[value]:
                    current[value] = confidence
    channel_support = {}
    for channel, candidates in channel_votes.items():
        for value, confidence in candidates.items():
            channel_support.setdefault(value, []).append({"channel": channel, "confidence": confidence})
    ranked_channels = sorted(channel_support.items(), key=lambda item: (-len(item[1]), item[0]))
    if ranked_channels and len(ranked_channels[0][1]) >= 2:
        independent_value, support = ranked_channels[0]
        if len(ranked_channels) == 1 or len(ranked_channels[1][1]) < len(support):
            family_best["independent_channel_consensus"] = {
                "value": independent_value,
                "confidence": min(item["confidence"] for item in support),
            }
    votes = {}
    for family, candidate in family_best.items():
        votes.setdefault(candidate["value"], []).append(family)
    ranked = sorted(votes.items(), key=lambda item: (-len(item[1]), item[0]))
    top_count = len(ranked[0][1]) if ranked else 0
    tied = len(ranked) > 1 and len(ranked[1][1]) == top_count
    return {
        "family_best": family_best,
        "votes": [{"value": value, "family_count": len(support), "families": support} for value, support in ranked],
        "top_candidate": ranked[0][0] if ranked and not tied else None,
        "top_vote_count": top_count,
        "ambiguous": tied or len(family_best) < 2,
        "production_eligible": False,
    }


def main() -> None:
    if not IMAGE.exists():
        raise SystemExit(f"Missing rendered image: {IMAGE}")
    OUT.mkdir(exist_ok=True)
    image = Image.open(IMAGE).convert("RGB")
    grid_validation = validate_reference_grid(
        reference_width=REFERENCE_WIDTH,
        reference_height=REFERENCE_HEIGHT,
        image_width=image.width,
        image_height=image.height,
        x_bounds=X_BOUNDS,
        y_top=Y_TOP,
        y_bottom=Y_BOTTOM,
        row_count=ROWS,
        field_count=len(FIELDS),
    )
    sx, sy = image.width / REFERENCE_WIDTH, image.height / REFERENCE_HEIGHT
    xb = [round(x * sx) for x in X_BOUNDS]
    y0, y1 = round(Y_TOP * sy), round(Y_BOTTOM * sy)
    row_edges = [round(y0 + i * (y1 - y0) / ROWS) for i in range(ROWS + 1)]
    report = {
        "source_image": str(IMAGE), "image_size": list(image.size),
        "grid_validation": grid_validation,
        "method": "single-PDF reference grid with fail-closed geometry checks; coordinates are not validated for general use",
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
            elif field.startswith("lap_"):
                ocr = run_ocr(crop_path, "7", "eng", "0123456789.")
                lap_attempts = run_lap_cell_ocr(crop_path)
            else:
                ocr = run_ocr(crop_path, "7", "eng", "0123456789.")
                lap_attempts = None
            cell_result = {
                "field": field, "crop": str(crop_path),
                "ocr_words": ocr.get("words", []), "raw_tsv": ocr.get("raw_tsv", ""),
                **({"preprocessing": ocr["preprocessing"], "attempts": ocr["attempts"]}
                   if "attempts" in ocr else {}),
                **({"lap_cell_attempts": lap_attempts,
                    "lap_cell_candidate_summary": summarize_lap_candidates(lap_attempts)}
                   if lap_attempts is not None else {}),
                **({"color_aware_attempts": run_color_aware_ocr(crop_path),
                    "interior_tile_ocr_attempts": run_interior_tile_ocr(crop_path),
                    "shape_preserving_attempts": run_shape_preserving_tile_ocr(crop_path),
                    "segmented_digit_attempts": run_segmented_digit_ocr(crop_path),
                    "interior_segmented_digit_attempts": run_interior_segmented_digit_ocr(crop_path)}
                   if field == "horse_no" else {})
            }
            if field == "horse_no":
                cell_result["candidate_family_summary"] = summarize_candidate_families(cell_result)
            row_result["cells"].append(cell_result)
        report["rows"].append(row_result)
    output = OUT / "cell_ocr_raw.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("GRID_VALIDATION=PASS")
    print(f"GRID_SCALE_X={grid_validation['scale_x']:.6f}")
    print(f"GRID_SCALE_Y={grid_validation['scale_y']:.6f}")
    print(f"DIAGNOSTIC_ROWS={len(report['rows'])}")
    print(f"DIAGNOSTIC_CELLS={sum(len(row['cells']) for row in report['rows'])}")
    print("IMPORT_PERFORMED=false")
    horse_cells = [cell for row in report["rows"] for cell in row["cells"] if cell["field"] == "horse_no"]
    all_attempts = lambda cell: cell.get("attempts", []) + cell.get("color_aware_attempts", []) + cell.get("segmented_digit_attempts", []) + cell.get("interior_segmented_digit_attempts", []) + cell.get("interior_tile_ocr_attempts", []) + cell.get("shape_preserving_attempts", [])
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
        family_match = 0
        family_unambiguous = 0
        for expected, cell in zip(BENCHMARK_HORSE_NUMBERS, horse_cells):
            summary = summarize_candidate_families(cell)
            if not summary["ambiguous"] and summary["top_candidate"] is not None:
                family_unambiguous += 1
                family_match += summary["top_candidate"] == str(expected)
        print(f"HORSE_NO_FAMILY_CONSENSUS_UNAMBIGUOUS={family_unambiguous}/{len(horse_cells)}")
        print(f"HORSE_NO_FAMILY_CONSENSUS_EXACT={family_match}/{len(horse_cells)}")
        print("HORSE_NO_FAMILY_CONSENSUS_POLICY=DIAGNOSTIC_ONLY_NO_AUTO_ACCEPT")
    else:
        print("HORSE_NO_BENCHMARK=SKIPPED_ROW_COUNT_MISMATCH")
    print(f"OUTPUT={output}")

if __name__ == "__main__":
    main()
