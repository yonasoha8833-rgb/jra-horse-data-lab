"""Diagnostic classification for horse-name OCR disagreements.

This module never corrects names or changes runner identity. It only classifies
already-established HTML/PDF comparison conflicts for human review.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

INPUT = Path("data/jra_html_pdf_comparison.json")
OUTPUT = Path("data/horse_name_ocr_audit.json")
JAPANESE_NAME = re.compile(r"[ぁ-んァ-ヶー一-龯]+")


def _normalize_name(value: Any) -> str:
    return re.sub(r"\s+", "", str(value or ""))


def _edit_distance(left: str, right: str) -> int:
    """Return Levenshtein distance without applying phonetic substitutions."""
    previous = list(range(len(right) + 1))
    for i, left_char in enumerate(left, start=1):
        current = [i]
        for j, right_char in enumerate(right, start=1):
            current.append(min(
                current[-1] + 1,
                previous[j] + 1,
                previous[j - 1] + (left_char != right_char),
            ))
        previous = current
    return previous[-1]


def classify_horse_name_mismatch(
    html_name: Any, pdf_name: Any
) -> dict[str, Any]:
    """Classify a mismatch; do not treat similarity as identity evidence."""
    html_value = _normalize_name(html_name)
    pdf_value = _normalize_name(pdf_name)
    if not html_value or not pdf_value:
        return {
            "category": "missing_name",
            "edit_distance": None,
            "html_name_normalized": html_value,
            "pdf_name_normalized": pdf_value,
        }
    distance = _edit_distance(html_value, pdf_value)
    if not JAPANESE_NAME.fullmatch(html_value) or not JAPANESE_NAME.fullmatch(pdf_value):
        category = "unreadable_or_symbol_noise"
    elif distance == 0:
        category = "exact_match"
    elif distance == 1:
        category = "single_character_difference"
    else:
        category = "multiple_character_difference"
    return {
        "category": category,
        "edit_distance": distance,
        "html_name_normalized": html_value,
        "pdf_name_normalized": pdf_value,
    }


def build_horse_name_ocr_audit(comparison: dict[str, Any]) -> dict[str, Any]:
    """Summarize existing name conflicts without matching or correcting records."""
    conflicts = comparison.get("conflicts", [])
    if not isinstance(conflicts, list):
        conflicts = []
    rows = []
    counts: dict[str, int] = {}
    for conflict in conflicts:
        if not isinstance(conflict, dict):
            continue
        result = classify_horse_name_mismatch(
            conflict.get("html_horse_name"), conflict.get("pdf_horse_name")
        )
        category = result["category"]
        counts[category] = counts.get(category, 0) + 1
        rows.append({
            "date": conflict.get("date"),
            "track": conflict.get("track"),
            "race_number": conflict.get("race_number"),
            "horse_number": conflict.get("horse_number"),
            "reason": conflict.get("reason"),
            "html_horse_name": conflict.get("html_horse_name"),
            "pdf_horse_name": conflict.get("pdf_horse_name"),
            **result,
            "automatic_correction": False,
            "identity_changed": False,
        })
    return {
        "scope": "existing_html_pdf_name_conflicts_only",
        "classification_only": True,
        "automatic_correction": False,
        "identity_changed": False,
        "conflict_count": len(rows),
        "category_counts": dict(sorted(counts.items())),
        "conflicts": rows,
    }


def main() -> None:
    comparison = json.loads(INPUT.read_text(encoding="utf-8"))
    report = build_horse_name_ocr_audit(comparison)
    OUTPUT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        key: value for key, value in report.items() if key != "conflicts"
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
