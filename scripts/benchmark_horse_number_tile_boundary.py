#!/usr/bin/env python3
"""Diagnostic-only benchmark for JRA horse-number crop boundary detection.

This script reads archived crop PNGs, estimates each colored tile boundary from
its dominant background color, and OCRs the resulting crop. It never imports
race data, modifies production OCR behavior, fills missing numbers, or marks a
candidate production-eligible. Expected labels are used only for evaluation.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
from collections import Counter, deque
from pathlib import Path


EXPECTED = {
    "tokyo": [8, 9, 16, 6, 4, 17, 14, 1, 10, 12, 3, 7, 18, 11, 2, 5, 15, 13],
    "chukyo": [11, 12, 4, 7, 10, 5, 2, 3, 8, 16, 6, 1, 13, 14, 9, 15],
}


def largest_component_bbox(mask: list[list[bool]]) -> tuple[int, int, int, int] | None:
    height = len(mask)
    width = len(mask[0]) if height else 0
    seen = [bytearray(width) for _ in range(height)]
    best = None
    for y in range(height):
        for x in range(width):
            if not mask[y][x] or seen[y][x]:
                continue
            queue = deque([(x, y)])
            seen[y][x] = 1
            min_x = max_x = x
            min_y = max_y = y
            area = 0
            while queue:
                cx, cy = queue.popleft()
                area += 1
                min_x = min(min_x, cx)
                max_x = max(max_x, cx)
                min_y = min(min_y, cy)
                max_y = max(max_y, cy)
                for ny in range(max(0, cy - 1), min(height, cy + 2)):
                    for nx in range(max(0, cx - 1), min(width, cx + 2)):
                        if mask[ny][nx] and not seen[ny][nx]:
                            seen[ny][nx] = 1
                            queue.append((nx, ny))
            candidate = (area, min_x, min_y, max_x + 1, max_y + 1)
            if best is None or candidate[0] > best[0]:
                best = candidate
    if best is None:
        return None
    _, x0, y0, x1, y1 = best
    return x0, y0, x1, y1


def detect_tile_crop(image, quant_step: int, distance_threshold: float, inset: int):
    rgb = image.convert("RGB")
    raw_pixels = rgb.tobytes()
    pixels = [tuple(raw_pixels[i:i + 3]) for i in range(0, len(raw_pixels), 3)]
    quantized = [tuple(channel // quant_step for channel in pixel) for pixel in pixels]
    dominant = Counter(quantized).most_common(1)[0][0]
    background = tuple(channel * quant_step + quant_step // 2 for channel in dominant)
    width, height = rgb.size
    mask = []
    idx = 0
    for _y in range(height):
        row = []
        for _x in range(width):
            pixel = pixels[idx]
            idx += 1
            distance = math.sqrt(sum((pixel[c] - background[c]) ** 2 for c in range(3)))
            row.append(distance < distance_threshold)
        mask.append(row)
    bbox = largest_component_bbox(mask)
    if bbox is None:
        return image.copy(), None
    x0, y0, x1, y1 = bbox
    x0 = max(0, x0 + inset)
    y0 = max(0, y0 + inset)
    x1 = min(width, x1 - inset)
    y1 = min(height, y1 - inset)
    if x1 - x0 < 20 or y1 - y0 < 20:
        return image.copy(), bbox
    return rgb.crop((x0, y0, x1, y1)), bbox


def run_tesseract(image, psm: int, tesseract: str) -> str:
    import tempfile

    with tempfile.TemporaryDirectory(prefix="jra-horse-no-") as tmp:
        image_path = Path(tmp) / "crop.png"
        image.save(image_path)
        completed = subprocess.run(
            [tesseract, str(image_path), "stdout", "--psm", str(psm),
             "-c", "tessedit_char_whitelist=0123456789"],
            check=True, capture_output=True, text=True,
        )
    return completed.stdout.strip().replace("\\n", " ")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", type=Path, default=Path("diagnostics"))
    parser.add_argument("--output", type=Path, default=Path("horse-number-tile-boundary-benchmark.json"))
    parser.add_argument("--quant-step", type=int, default=16)
    parser.add_argument("--distance-threshold", type=float, default=15)
    parser.add_argument("--inset", type=int, default=3)
    parser.add_argument("--scale", type=int, default=4)
    parser.add_argument("--psm", type=int, default=8)
    parser.add_argument("--tesseract", default="tesseract")
    args = parser.parse_args()

    from PIL import Image, ImageOps

    report = {
        "method": "dominant_background_connected_component_bbox",
        "parameters": {
            "quant_step": args.quant_step,
            "distance_threshold": args.distance_threshold,
            "inset": args.inset,
            "scale": args.scale,
            "psm": args.psm,
        },
        "production_eligible": False,
        "import_performed": False,
        "venues": {},
    }
    total_exact = total_rows = 0
    for venue, expected in EXPECTED.items():
        rows = []
        exact = valid = malformed_or_out_of_range = 0
        for row_index, expected_number in enumerate(expected, start=1):
            path = args.input_root / venue / "crops" / f"row_{row_index:02d}_horse_no.png"
            if not path.is_file():
                raise FileNotFoundError(path)
            image = Image.open(path).convert("RGB")
            tile_crop, bbox = detect_tile_crop(
                image, args.quant_step, args.distance_threshold, args.inset
            )
            prepared = ImageOps.autocontrast(ImageOps.grayscale(tile_crop))
            prepared = prepared.resize((prepared.width * args.scale, prepared.height * args.scale))
            candidate = run_tesseract(prepared, args.psm, args.tesseract)
            digits_only = bool(re.fullmatch(r"[0-9]+", candidate))
            in_range = digits_only and 1 <= int(candidate) <= max(expected)
            is_exact = candidate == str(expected_number)
            valid += int(in_range)
            exact += int(is_exact)
            malformed_or_out_of_range += int(bool(candidate) and not in_range)
            rows.append({
                "row": row_index,
                "candidate": candidate,
                "valid": in_range,
                "exact": is_exact,
                "expected_for_evaluation_only": expected_number,
                "tile_bbox_xyxy": list(bbox) if bbox else None,
            })
        report["venues"][venue] = {
            "rows": rows,
            "valid": valid,
            "exact": exact,
            "malformed_or_out_of_range": malformed_or_out_of_range,
            "total": len(expected),
        }
        total_exact += exact
        total_rows += len(expected)
    report["total"] = {"exact": total_exact, "rows": total_rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for venue, data in report["venues"].items():
        print(f"{venue.upper()}_EXACT={data['exact']}/{data['total']}")
        print(f"{venue.upper()}_VALID={data['valid']}/{data['total']}")
        print(f"{venue.upper()}_MALFORMED_OR_OUT_OF_RANGE={data['malformed_or_out_of_range']}")
    print(f"TOTAL_EXACT={total_exact}/{total_rows}")
    print("PRODUCTION_ELIGIBLE=false")
    print("IMPORT_PERFORMED=false")
    print(f"OUTPUT={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
