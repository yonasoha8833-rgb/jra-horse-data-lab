"""Pure helpers for diagnostic JRA individual-lap OCR candidate aggregation.

This module has no OCR engine or imaging dependency and never approves
production imports.
"""
from __future__ import annotations

import re


def baseline_lap_attempt(words: list[dict], raw_tsv: str) -> dict:
    """Preserve the unmodified source-cell PSM 7 OCR as its own candidate family."""
    candidates = []
    for word in words:
        value = "".join(ch for ch in str(word.get("text", "")) if ch.isdigit() or ch == ".")
        if value:
            candidates.append({"value": value, "confidence": float(word.get("confidence", -1))})
    return {
        "preprocessing": "original_color_psm7",
        "psm": "7",
        "candidates": candidates,
        "raw_tsv": raw_tsv,
    }


def summarize_lap_candidates(attempts: list[dict]) -> dict:
    """Summarize OCR candidates without declaring any value verified."""
    votes = {}
    best_confidence = {}
    for attempt in attempts:
        # One best candidate per threshold/PSM attempt prevents word duplication.
        for candidate in attempt.get("candidates", []):
            value = candidate["value"]
            confidence = float(candidate["confidence"])
            # Official 200m split cells are decimal seconds (e.g. 11.8).
            # Malformed strings remain in raw attempts for inspection.
            if confidence < 0 or not re.fullmatch(r"\d{1,2}\.\d", value):
                continue
            votes[value] = votes.get(value, 0) + 1
            best_confidence[value] = max(best_confidence.get(value, -1), confidence)
    ranked = sorted(votes.items(), key=lambda item: (-item[1], item[0]))
    return {
        "candidate_counts": [
            {"value": value, "attempt_count": count, "best_confidence": best_confidence[value]}
            for value, count in ranked
        ],
        "ambiguous": len(ranked) == 0 or (len(ranked) > 1 and ranked[0][1] == ranked[1][1]),
        "verified": False,
        "production_eligible": False,
    }
