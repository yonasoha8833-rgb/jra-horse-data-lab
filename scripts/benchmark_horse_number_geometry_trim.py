#!/usr/bin/env python3
"""Compare tile-boundary OCR with a fixed geometry-trim diagnostic on 34 JRA tiles.

Expected labels are used only for post-OCR scoring. This script never selects
between candidates, changes production OCR, imports race data, or fills values.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import tempfile
from collections import Counter, deque
from pathlib import Path

from PIL import Image, ImageOps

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
            xs, ys, area = [x], [y], 0
            while queue:
                cx, cy = queue.popleft()
                area += 1
                for ny in range(max(0, cy - 1), min(height, cy + 2)):
                    for nx in range(max(0, cx - 1), min(width, cx + 2)):
                        if mask[ny][nx] and not seen[ny][nx]:
                            seen[ny][nx] = 1
                            queue.append((nx, ny))
                            xs.append(nx)
                            ys.append(ny)
            candidate = (area, min(xs), min(ys), max(xs) + 1, max(ys) + 1)
            if best is None or candidate[0] > best[0]:
                best = candidate
    if best is None:
        return None
    return best[1], best[2], best[3], best[4]


def tile_boundary_crop(image: Image.Image, quant_step: int = 16,
                       distance_threshold: float = 15, inset: int = 3):
    rgb = image.convert("RGB")
    raw = rgb.tobytes()
    pixels = [tuple(raw[i:i + 3]) for i in range(0, len(raw), 3)]
    dominant = Counter(
        tuple(channel // quant_step for channel in pixel) for pixel in pixels
    ).most_common(1)[0][0]
    background = tuple(channel * quant_step + quant_step // 2 for channel in dominant)
    width, height = rgb.size
    mask = []
    index = 0
    for _ in range(height):
        row = []
        for _ in range(width):
            pixel = pixels[index]
            index += 1
            distance = math.sqrt(sum((pixel[c] - background[c]) ** 2 for c in range(3)))
            row.append(distance < distance_threshold)
        mask.append(row)
    bbox = largest_component_bbox(mask)
    if bbox is None:
        return rgb.copy(), None
    x0, y0, x1, y1 = bbox
    x0, y0 = max(0, x0 + inset), max(0, y0 + inset)
    x1, y1 = min(width, x1 - inset), min(height, y1 - inset)
    if x1 - x0 < 20 or y1 - y0 < 20:
        return rgb.copy(), bbox
    return rgb.crop((x0, y0, x1, y1)), bbox


def geometry_trim_crop(image: Image.Image):
    width, height = image.size
    left, top, right, bottom = 0.065, 0.176, 0.065, 0.12
    x0, y0 = round(width * left), round(height * top)
    x1, y1 = round(width * (1 - right)), round(height * (1 - bottom))
    if x1 - x0 < 20 or y1 - y0 < 20:
        raise ValueError(f"Geometry trim produced an invalid crop: {image.size}")
    return image.crop((x0, y0, x1, y1))


def recognize(image: Image.Image, scale: int, psm: int, executable: str) -> str:
    prepared = ImageOps.autocontrast(ImageOps.grayscale(image))
    prepared = prepared.resize((prepared.width * scale, prepared.height * scale))
    with tempfile.TemporaryDirectory(prefix="jra-geometry-benchmark-") as tmp:
        image_path = Path(tmp) / "tile.png"
        prepared.save(image_path)
        result = subprocess.run(
            [executable, str(image_path), "stdout", "--psm", str(psm),
             "-c", "tessedit_char_whitelist=0123456789"],
            check=True, capture_output=True, text=True,
        )
    return result.stdout.strip().replace("\\n", "").replace(" ", "")


def score(candidate: str, expected: int, maximum: int) -> dict:
    digits_only = bool(re.fullmatch(r"[0-9]+", candidate))
    valid = digits_only and 1 <= int(candidate) <= maximum
    return {
        "candidate": candidate,
        "valid": valid,
        "exact": candidate == str(expected),
        "malformed_or_out_of_range": bool(candidate) and not valid,
        "expected_for_evaluation_only": expected,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", type=Path, default=Path("diagnostics"))
    parser.add_argument("--output", type=Path,
                        default=Path("diagnostics/geometry-trim-full-sample-comparison.json"))
    parser.add_argument("--tesseract", default="tesseract")
    args = parser.parse_args()

    report = {
        "diagnostic_only": True,
        "production_eligible": False,
        "import_performed": False,
        "candidate_selection_performed": False,
        "methods": {
            "tile_boundary_baseline": {
                "crop": "dominant quantized background largest connected component bbox",
                "quant_step": 16, "distance_threshold": 15, "inset_px": 3,
                "scale": 4, "tesseract_psm": 8,
            },
            "fixed_geometry_trim": {
                "left_fraction": 0.065, "top_fraction": 0.176,
                "right_fraction": 0.065, "bottom_fraction": 0.12,
                "scale": 8, "tesseract_psm": 8,
            },
        },
        "venues": {},
    }

    totals = {
        method: {"exact": 0, "valid": 0, "malformed_or_out_of_range": 0, "rows": 0}
        for method in ("tile_boundary_baseline", "fixed_geometry_trim")
    }
    for venue, expected_numbers in EXPECTED.items():
        venue_rows = []
        venue_totals = {
            method: {"exact": 0, "valid": 0, "malformed_or_out_of_range": 0, "rows": 0}
            for method in totals
        }
        maximum = max(expected_numbers)
        for row_index, expected in enumerate(expected_numbers, start=1):
            path = args.input_root / venue / "crops" / f"row_{row_index:02d}_horse_no.png"
            if not path.is_file():
                raise FileNotFoundError(path)
            image = Image.open(path).convert("RGB")

            baseline_crop, bbox = tile_boundary_crop(image)
            baseline_candidate = recognize(baseline_crop, 4, 8, args.tesseract)
            trim_candidate = recognize(geometry_trim_crop(image), 8, 8, args.tesseract)
            baseline = score(baseline_candidate, expected, maximum)
            trimmed = score(trim_candidate, expected, maximum)
            venue_rows.append({
                "row": row_index,
                "tile_boundary_baseline": baseline,
                "fixed_geometry_trim": trimmed,
                "tile_bbox_xyxy": list(bbox) if bbox else None,
            })
            for method, result in (
                ("tile_boundary_baseline", baseline),
                ("fixed_geometry_trim", trimmed),
            ):
                counts = venue_totals[method]
                counts["rows"] += 1
                counts["exact"] += int(result["exact"])
                counts["valid"] += int(result["valid"])
                counts["malformed_or_out_of_range"] += int(result["malformed_or_out_of_range"])
        report["venues"][venue] = {"rows": venue_rows, "summary": venue_totals}
        for method in totals:
            for key in totals[method]:
                totals[method][key] += venue_totals[method][key]

    report["summary"] = totals
    report["comparison"] = {
        "same_rows_and_labels": True,
        "geometry_trim_exact_delta_vs_baseline":
            totals["fixed_geometry_trim"]["exact"] - totals["tile_boundary_baseline"]["exact"],
        "production_decision": "not_eligible_diagnostic_only",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for venue, data in report["venues"].items():
        for method, counts in data["summary"].items():
            print(f"{venue.upper()}_{method.upper()}_EXACT={counts['exact']}/{counts['rows']}")
            print(f"{venue.upper()}_{method.upper()}_VALID={counts['valid']}/{counts['rows']}")
            print(f"{venue.upper()}_{method.upper()}_MALFORMED={counts['malformed_or_out_of_range']}")
    for method, counts in totals.items():
        print(f"TOTAL_{method.upper()}_EXACT={counts['exact']}/{counts['rows']}")
        print(f"TOTAL_{method.upper()}_VALID={counts['valid']}/{counts['rows']}")
        print(f"TOTAL_{method.upper()}_MALFORMED={counts['malformed_or_out_of_range']}")
    print(f"EXACT_DELTA={report['comparison']['geometry_trim_exact_delta_vs_baseline']}")
    print("PRODUCTION_ELIGIBLE=false")
    print("IMPORT_PERFORMED=false")
    print("CANDIDATE_SELECTION_PERFORMED=false")
    print(f"OUTPUT={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
