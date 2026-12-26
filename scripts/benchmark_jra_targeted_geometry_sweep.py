#!/usr/bin/env python3
"""Sweep small geometry-trim variations on the four unresolved JRA horse-number tiles.

Expected labels are used only for post-OCR scoring. No candidate is selected,
combined, corrected, imported, or written to production data.
"""
from __future__ import annotations

import argparse
import itertools
import json
import re
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from PIL import Image, ImageOps

TARGETS = {
    ("tokyo", 6): 17,
    ("tokyo", 7): 14,
    ("chukyo", 1): 11,
    ("chukyo", 12): 1,
}
TOPS = (0.14, 0.176, 0.21)
BOTTOMS = (0.08, 0.12, 0.16)
SIDES = (0.04, 0.065, 0.09)
RANGE_MAX = {"tokyo": 18, "chukyo": 16}


def recognize(image: Image.Image, executable: str) -> str:
    prepared = ImageOps.autocontrast(ImageOps.grayscale(image))
    prepared = prepared.resize((prepared.width * 8, prepared.height * 8))
    with tempfile.TemporaryDirectory(prefix="jra-targeted-geometry-") as tmp:
        image_path = Path(tmp) / "tile.png"
        prepared.save(image_path)
        result = subprocess.run(
            [executable, str(image_path), "stdout", "--psm", "8",
             "-c", "tessedit_char_whitelist=0123456789"],
            check=True, capture_output=True, text=True,
        )
    return result.stdout.strip().replace("\n", " ")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", type=Path, default=Path("diagnostics"))
    parser.add_argument("--output", type=Path,
                        default=Path("diagnostics/targeted-geometry-sweep.json"))
    parser.add_argument("--tesseract", default="tesseract")
    args = parser.parse_args()

    report = {
        "diagnostic_only": True,
        "production_eligible": False,
        "import_performed": False,
        "candidate_selection_performed": False,
        "method": {
            "top_fractions": list(TOPS),
            "bottom_fractions": list(BOTTOMS),
            "left_right_fractions": list(SIDES),
            "scale": 8,
            "tesseract_psm": 8,
            "candidate_normalization": "strip outer whitespace only; no digit repair",
            "grid_size_per_row": len(TOPS) * len(BOTTOMS) * len(SIDES),
        },
        "rows": [],
    }

    for (venue, row), expected in TARGETS.items():
        path = args.input_root / venue / "crops" / f"row_{row:02d}_horse_no.png"
        if not path.is_file():
            raise FileNotFoundError(path)
        image = Image.open(path).convert("RGB")
        width, height = image.size
        trials = []
        for top, bottom, side in itertools.product(TOPS, BOTTOMS, SIDES):
            x0, x1 = round(width * side), round(width * (1 - side))
            y0, y1 = round(height * top), round(height * (1 - bottom))
            candidate = recognize(image.crop((x0, y0, x1, y1)), args.tesseract)
            digits_only = bool(re.fullmatch(r"[0-9]+", candidate))
            valid = digits_only and 1 <= int(candidate) <= RANGE_MAX[venue]
            trials.append({
                "top_fraction": top,
                "bottom_fraction": bottom,
                "left_right_fraction": side,
                "candidate": candidate,
                "valid": valid,
                "exact_for_evaluation_only": candidate == str(expected),
                "malformed_or_out_of_range": bool(candidate) and not valid,
            })
        frequencies = Counter(t["candidate"] for t in trials)
        report["rows"].append({
            "venue": venue,
            "row": row,
            "expected_for_evaluation_only": expected,
            "trials": trials,
            "candidate_frequency": [
                {"candidate": candidate, "count": count}
                for candidate, count in sorted(frequencies.items())
            ],
            "exact_trial_count": sum(t["exact_for_evaluation_only"] for t in trials),
            "valid_trial_count": sum(t["valid"] for t in trials),
            "malformed_or_out_of_range_count": sum(
                t["malformed_or_out_of_range"] for t in trials
            ),
        })

    report["summary"] = {
        "rows_tested": len(report["rows"]),
        "trials_per_row": report["method"]["grid_size_per_row"],
        "total_trials": sum(len(row["trials"]) for row in report["rows"]),
        "exact_trials": sum(row["exact_trial_count"] for row in report["rows"]),
        "candidate_selection_performed": False,
        "production_decision": "not_eligible_diagnostic_only",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"ROWS_TESTED={report['summary']['rows_tested']}")
    print(f"TRIALS_PER_ROW={report['summary']['trials_per_row']}")
    print(f"TOTAL_TRIALS={report['summary']['total_trials']}")
    print(f"EXACT_TRIALS={report['summary']['exact_trials']}")
    for row in report["rows"]:
        print(
            f"{row['venue'].upper()}_ROW_{row['row']:02d}: "
            f"exact_trials={row['exact_trial_count']}/27 "
            f"valid_trials={row['valid_trial_count']}/27 "
            f"candidates={row['candidate_frequency']}"
        )
    print("PRODUCTION_ELIGIBLE=false")
    print("IMPORT_PERFORMED=false")
    print("CANDIDATE_SELECTION_PERFORMED=false")
    print(f"OUTPUT={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
