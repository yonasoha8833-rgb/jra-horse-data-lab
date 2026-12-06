"""Pure helpers for diagnostic JRA individual-lap OCR candidate aggregation.

This module has no OCR engine or imaging dependency and never approves
production imports.
"""
from __future__ import annotations

import re


def baseline_lap_attempt(words: list[dict], raw_tsv: str) -> dict:
    """Preserve the unmodified source-cell PSM 7 OCR separately from variants."""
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


def _valid_candidates(attempts: list[dict]) -> dict[str, dict]:
    votes = {}
    best_confidence = {}
    for attempt in attempts:
        for candidate in attempt.get("candidates", []):
            value = candidate["value"]
            confidence = float(candidate["confidence"])
            if confidence < 0 or not re.fullmatch(r"\d{1,2}\.\d", value):
                continue
            votes[value] = votes.get(value, 0) + 1
            best_confidence[value] = max(best_confidence.get(value, -1), confidence)
    return {
        value: {"value": value, "attempt_count": count, "best_confidence": best_confidence[value]}
        for value, count in votes.items()
    }


def summarize_lap_candidates(attempts: list[dict]) -> dict:
    """Summarize variants and preserve baseline OCR without letting it break ties."""
    baseline_attempts = [a for a in attempts if a.get("preprocessing") == "original_color_psm7"]
    variant_attempts = [a for a in attempts if a.get("preprocessing") != "original_color_psm7"]
    baseline = _valid_candidates(baseline_attempts)
    variants = _valid_candidates(variant_attempts)
    ranked = sorted(variants.values(), key=lambda item: (-item["attempt_count"], item["value"]))
    baseline_ranked = sorted(baseline.values(), key=lambda item: (-item["attempt_count"], item["value"]))
    ambiguous = not ranked or (len(ranked) > 1 and ranked[0]["attempt_count"] == ranked[1]["attempt_count"])
    variant_values = set(variants)
    baseline_values = set(baseline)
    return {
        "candidate_counts": ranked,
        "baseline_candidate_counts": baseline_ranked,
        "baseline_disagreement": bool(variant_values and baseline_values and not (variant_values & baseline_values)),
        "baseline_only": bool(baseline_values and not variant_values),
        "ambiguous": ambiguous,
        "verified": False,
        "production_eligible": False,
    }
