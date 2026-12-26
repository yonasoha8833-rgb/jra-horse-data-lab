#!/usr/bin/env python3
"""Diagnostic-only contour/polarity sweep for four unresolved JRA horse-number crops.

All OCR strings are retained verbatim (outer whitespace only). Components and
thresholds are measurements, not a source of automatic horse-number repair.
Expected labels are read only for post-OCR scoring.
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

TARGETS = {
    ("tokyo", 6): 17,
    ("tokyo", 7): 14,
    ("chukyo", 1): 11,
    ("chukyo", 12): 1,
}
THRESHOLDS = (20, 35, 50, 70)
RANGE_MAX = {"tokyo": 18, "chukyo": 16}


def connected_components(mask):
    height, width = len(mask), len(mask[0])
    seen = [bytearray(width) for _ in range(height)]
    found = []
    for y in range(height):
        for x in range(width):
            if not mask[y][x] or seen[y][x]:
                continue
            queue = deque([(x, y)])
            seen[y][x] = 1
            x0 = x1 = x
            y0 = y1 = y
            area = 0
            while queue:
                cx, cy = queue.popleft()
                area += 1
                x0, x1 = min(x0, cx), max(x1, cx)
                y0, y1 = min(y0, cy), max(y1, cy)
                for ny in range(max(0, cy - 1), min(height, cy + 2)):
                    for nx in range(max(0, cx - 1), min(width, cx + 2)):
                        if mask[ny][nx] and not seen[ny][nx]:
                            seen[ny][nx] = 1
                            queue.append((nx, ny))
            # Ignore components touching the crop edge: these are tile borders
            # or crop-boundary artifacts, not isolated digit glyphs.
            x1_exclusive, y1_exclusive = x1 + 1, y1 + 1
            touches_edge = x0 == 0 or y0 == 0 or x1_exclusive == width or y1_exclusive == height
            if area >= 2 and not touches_edge and (y1_exclusive - y0) >= 10:
                found.append({"bbox": [x0, y0, x1_exclusive, y1_exclusive], "area": area})
    return sorted(found, key=lambda item: item["bbox"][0])


def make_masks(image):
    rgb = image.convert("RGB")
    pixels = list(rgb.getdata())
    width, height = rgb.size
    dominant_q = Counter(tuple(c // 16 for c in p) for p in pixels).most_common(1)[0][0]
    background_rgb = tuple(c * 16 + 8 for c in dominant_q)
    background_luma = 0.299 * background_rgb[0] + 0.587 * background_rgb[1] + 0.114 * background_rgb[2]
    rows = [pixels[y * width:(y + 1) * width] for y in range(height)]
    results = []
    for threshold in THRESHOLDS:
        rgb_mask = []
        dark_mask = []
        bright_mask = []
        for row in rows:
            rr, dd, bb = [], [], []
            for p in row:
                distance = math.sqrt(sum((p[i] - background_rgb[i]) ** 2 for i in range(3)))
                luma = 0.299 * p[0] + 0.587 * p[1] + 0.114 * p[2]
                rr.append(distance > threshold)
                dd.append(background_luma - luma > threshold)
                bb.append(luma - background_luma > threshold)
            rgb_mask.append(rr)
            dark_mask.append(dd)
            bright_mask.append(bb)
        results.extend([
            (f"rgb_distance_{threshold}", rgb_mask),
            (f"dark_ink_{threshold}", dark_mask),
            (f"bright_ink_{threshold}", bright_mask),
        ])
    return results


def render_mask(mask):
    height, width = len(mask), len(mask[0])
    image = Image.new("L", (width, height), 255)
    image.putdata([0 if mask[y][x] else 255 for y in range(height) for x in range(width)])
    return image


def ocr(image, executable, psm):
    prepared = ImageOps.autocontrast(image.convert("L"))
    prepared = prepared.resize((prepared.width * 8, prepared.height * 8))
    with tempfile.TemporaryDirectory(prefix="jra-contour-") as tmp:
        path = Path(tmp) / "mask.png"
        prepared.save(path)
        result = subprocess.run(
            [executable, str(path), "stdout", "--psm", str(psm),
             "-c", "tessedit_char_whitelist=0123456789"],
            check=True, capture_output=True, text=True,
        )
    return result.stdout.strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", type=Path, default=Path("diagnostics"))
    parser.add_argument("--output", type=Path, default=Path("diagnostics/contour-polarity-sweep.json"))
    parser.add_argument("--tesseract", default="tesseract")
    args = parser.parse_args()
    report = {
        "diagnostic_only": True,
        "production_eligible": False,
        "import_performed": False,
        "candidate_selection_performed": False,
        "method": {
            "thresholds": list(THRESHOLDS),
            "mask_families": ["rgb_distance", "dark_ink", "bright_ink"],
            "scale": 8,
            "whole_mask_psm": 8,
            "component_psm": 10,
            "component_min_area": 2,
            "component_min_height_px": 10,
            "exclude_components_touching_crop_edge": True,
            "joined_component_count": [1, 2],
            "single_digit_crop_supported": True,
        },
        "rows": [],
    }
    for (venue, row), expected in TARGETS.items():
        path = args.input_root / venue / "crops" / f"row_{row:02d}_horse_no.png"
        if not path.is_file():
            raise FileNotFoundError(path)
        image = Image.open(path).convert("RGB")
        trials = []
        for mask_name, mask in make_masks(image):
            components = connected_components(mask)
            mask_image = render_mask(mask)
            whole = ocr(mask_image, args.tesseract, 8)
            glyphs = []
            for component in components:
                x0, y0, x1, y1 = component["bbox"]
                pad = 2
                crop = mask_image.crop((max(0, x0-pad), max(0, y0-pad),
                                        min(image.width, x1+pad), min(image.height, y1+pad)))
                glyphs.append(ocr(crop, args.tesseract, 10))
            # A single component is valid for a one-digit crop; two components
            # may be concatenated left-to-right for a two-digit crop. This is
            # a diagnostic candidate only, never an automatic correction.
            joined = "".join(glyphs) if len(glyphs) in (1, 2) and all(
                re.fullmatch(r"[0-9]", value) for value in glyphs
            ) else ""
            trials.append({
                "mask": mask_name,
                "whole_mask_candidate": whole,
                "whole_mask_exact_for_evaluation_only": whole == str(expected),
                "components_left_to_right": components,
                "component_candidates": glyphs,
                "joined_component_candidate": joined,
                "joined_component_count": len(glyphs),
                "joined_exact_for_evaluation_only": joined == str(expected),
                "joined_valid": bool(joined and re.fullmatch(r"[0-9]+", joined)
                                     and 1 <= int(joined) <= RANGE_MAX[venue]),
            })
        report["rows"].append({
            "venue": venue,
            "row": row,
            "expected_for_evaluation_only": expected,
            "trials": trials,
            "whole_mask_exact_trials": sum(t["whole_mask_exact_for_evaluation_only"] for t in trials),
            "joined_exact_trials": sum(t["joined_exact_for_evaluation_only"] for t in trials),
        })
    report["summary"] = {
        "rows_tested": len(report["rows"]),
        "masks_per_row": len(THRESHOLDS) * 3,
        "total_masks": sum(len(r["trials"]) for r in report["rows"]),
        "candidate_selection_performed": False,
        "production_decision": "not_eligible_diagnostic_only",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"ROWS_TESTED={report['summary']['rows_tested']}")
    print(f"MASKS_PER_ROW={report['summary']['masks_per_row']}")
    print(f"TOTAL_MASKS={report['summary']['total_masks']}")
    for row in report["rows"]:
        print(f"{row['venue'].upper()}_ROW_{row['row']:02d}: whole_exact={row['whole_mask_exact_trials']}/12 component_join_exact={row['joined_exact_trials']}/12")
    print("PRODUCTION_ELIGIBLE=false")
    print("IMPORT_PERFORMED=false")
    print("CANDIDATE_SELECTION_PERFORMED=false")
    print(f"OUTPUT={args.output}")


if __name__ == "__main__":
    main()
