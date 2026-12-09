#!/usr/bin/env python3
"""Diagnostic-only per-glyph OCR probe for four unresolved JRA horse-number tiles.

Expected labels are used only after OCR for scoring. No value is inferred,
corrected, imported, or made production-eligible.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from PIL import Image, ImageOps

TARGETS = {
    "tokyo": {6: 17, 7: 14},
    "chukyo": {1: 11, 12: 1},
}


def foreground_components(image: Image.Image):
    pixels = image.convert("RGB")
    width, height = pixels.size
    raw = list(pixels.getdata())
    dominant = Counter(
        tuple(channel // 16 for channel in pixel) for pixel in raw
    ).most_common(1)[0][0]
    background = tuple(channel * 16 + 8 for channel in dominant)
    mask = [
        [math.sqrt(sum((pixel[c] - background[c]) ** 2 for c in range(3))) > 30
         for pixel in raw[y * width:(y + 1) * width]]
        for y in range(height)
    ]
    seen = [bytearray(width) for _ in range(height)]
    components = []
    for y in range(height):
        for x in range(width):
            if not mask[y][x] or seen[y][x]:
                continue
            stack = [(x, y)]
            seen[y][x] = 1
            xs, ys = [], []
            while stack:
                cx, cy = stack.pop()
                xs.append(cx)
                ys.append(cy)
                for ny in range(max(0, cy - 1), min(height, cy + 2)):
                    for nx in range(max(0, cx - 1), min(width, cx + 2)):
                        if mask[ny][nx] and not seen[ny][nx]:
                            seen[ny][nx] = 1
                            stack.append((nx, ny))
            bbox = (min(xs), min(ys), max(xs) + 1, max(ys) + 1)
            area = len(xs)
            x0, y0, x1, y1 = bbox
            if area > 100 and y0 > height * 0.2 and y1 < height * 0.9:
                components.append((bbox, area))
    return sorted(components, key=lambda item: item[0][0])


def recognize(image: Image.Image, psm: int = 10) -> str:
    prepared = ImageOps.autocontrast(ImageOps.grayscale(image))
    prepared = prepared.resize((prepared.width * 8, prepared.height * 8))
    with tempfile.TemporaryDirectory(prefix="jra-glyph-") as temp_dir:
        path = Path(temp_dir) / "glyph.png"
        prepared.save(path)
        result = subprocess.run(
            ["tesseract", str(path), "stdout", "--psm", str(psm),
             "-c", "tessedit_char_whitelist=0123456789"],
            check=True, capture_output=True, text=True,
        )
    return result.stdout.strip().replace("\n", "")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", type=Path, default=Path("diagnostics"))
    parser.add_argument("--output", type=Path, default=Path("diagnostics/problem-row-glyph-probe.json"))
    args = parser.parse_args()
    report = {"diagnostic_only": True, "production_eligible": False,
              "import_performed": False, "rows": []}
    for venue, rows in TARGETS.items():
        for row_number, expected in rows.items():
            path = args.input_root / venue / "crops" / f"row_{row_number:02d}_horse_no.png"
            image = Image.open(path).convert("RGB")
            whole_psm10 = recognize(image)

            # A second diagnostic crop removes only the outer tile margins.
            # This is deliberately evaluated on all four target rows and is
            # never used to select, correct, or import a horse number.
            left, top, right, bottom = 0.065, 0.176, 0.065, 0.12
            x0, y0 = round(image.width * left), round(image.height * top)
            x1 = round(image.width * (1 - right))
            y1 = round(image.height * (1 - bottom))
            geometry_crop = image.crop((x0, y0, x1, y1))
            geometry_psm8 = recognize(geometry_crop, psm=8)

            glyphs = []
            boxes = []
            for (x0, y0, x1, y1), area in foreground_components(image):
                pad = 8
                crop = image.crop((max(0, x0 - pad), max(0, y0 - pad),
                                   min(image.width, x1 + pad), min(image.height, y1 + pad)))
                glyphs.append(recognize(crop))
                boxes.append([x0, y0, x1, y1])
            joined = "".join(glyphs) if len(glyphs) == 2 and all(
                re.fullmatch(r"[0-9]", glyph) for glyph in glyphs
            ) else ""
            whole_valid = bool(re.fullmatch(r"[0-9]+", whole_psm10)
                               and 1 <= int(whole_psm10) <= max(TARGETS[venue].values()))
            joined_valid = bool(joined and re.fullmatch(r"[0-9]+", joined)
                                and 1 <= int(joined) <= max(TARGETS[venue].values()))
            report["rows"].append({
                "venue": venue, "row": row_number,
                "whole_tile_psm10_candidate": whole_psm10,
                "whole_tile_valid": whole_valid,
                "whole_tile_exact": whole_psm10 == str(expected),
                "geometry_trim_candidate": geometry_psm8,
                "geometry_trim_parameters": {
                    "left_fraction": left, "top_fraction": top,
                    "right_fraction": right, "bottom_fraction": bottom,
                    "scale": 8, "tesseract_psm": 8,
                },
                "geometry_trim_exact": geometry_psm8 == str(expected),
                "component_boxes_xyxy": boxes,
                "component_candidates_left_to_right": glyphs,
                "component_join_candidate": joined,
                "component_join_valid": joined_valid,
                "component_join_exact": joined == str(expected),
                "expected_for_evaluation_only": expected,
            })
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for row in report["rows"]:
        print(f"{row['venue']} row {row['row']}: whole={row['whole_tile_psm10_candidate']!r} "
              f"trim={row['geometry_trim_candidate']!r} "
              f"glyphs={row['component_candidates_left_to_right']} "
              f"joined={row['component_join_candidate']!r} "
              f"whole_exact={row['whole_tile_exact']} "
              f"trim_exact={row['geometry_trim_exact']} "
              f"glyph_exact={row['component_join_exact']}")
    print("PRODUCTION_ELIGIBLE=false")
    print("IMPORT_PERFORMED=false")
    print(f"OUTPUT={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
