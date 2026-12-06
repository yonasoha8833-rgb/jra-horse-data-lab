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
    baseline_disagreement = bool(variant_values and baseline_values and not (variant_values & baseline_values))
    baseline_only = bool(baseline_values and not variant_values)
    review_reasons = []
    if not ranked:
        review_reasons.append("no_variant_candidate")
    if ambiguous:
        review_reasons.append("variant_candidates_ambiguous")
    if baseline_disagreement:
        review_reasons.append("baseline_variant_disagreement")
    return {
        "candidate_counts": ranked,
        "baseline_candidate_counts": baseline_ranked,
        "baseline_disagreement": baseline_disagreement,
        "baseline_only": baseline_only,
        "baseline_matches_variant": bool(variant_values & baseline_values),
        "baseline_variant_overlap_values": sorted(variant_values & baseline_values),
        "manual_review_required": bool(review_reasons),
        "manual_review_reasons": review_reasons,
        "ambiguous": ambiguous,
        "verified": False,
        "production_eligible": False,
    }


def evaluate_horse_number_benchmark(expected_numbers: list[int], cells: list[dict]) -> dict:
    """Return an auditable per-row OCR benchmark; never authorizes production use."""
    if len(expected_numbers) != len(cells):
        raise ValueError("Benchmark row count must match OCR cell count")
    rows = []
    for expected, cell in zip(expected_numbers, cells):
        candidates = cell.get("candidates", [])
        best = max(candidates, key=lambda item: float(item.get("confidence", -1)), default=None)
        summary = cell.get("family_summary", {})
        family_candidate = summary.get("top_candidate")
        ambiguous = bool(summary.get("ambiguous", True))
        rows.append({
            "row_index": cell.get("row_index"), "expected": str(expected),
            "best_confidence_candidate": best.get("value") if best else None,
            "best_confidence_exact": bool(best and str(best.get("value")) == str(expected)),
            "any_attempt_exact": any(str(item.get("value")) == str(expected) for item in candidates),
            "family_candidate": family_candidate, "family_ambiguous": ambiguous,
            "family_consensus_exact": bool(not ambiguous and family_candidate is not None and str(family_candidate) == str(expected)),
            "production_eligible": False,
        })
    total = len(rows)
    return {
        "scope": "single_reference_pdf_only", "production_eligible": False, "rows": rows,
        "summary": {
            "rows": total,
            "best_confidence_exact": sum(row["best_confidence_exact"] for row in rows),
            "any_attempt_exact": sum(row["any_attempt_exact"] for row in rows),
            "family_consensus_unambiguous": sum(not row["family_ambiguous"] for row in rows),
            "family_consensus_exact": sum(row["family_consensus_exact"] for row in rows),
            "ambiguous_rows": sum(row["family_ambiguous"] for row in rows),
        },
    }


def summarize_lap_field_diagnostics(rows: list[dict]) -> dict:
    """Aggregate OCR candidate coverage by split field without asserting correctness."""
    fields = {}
    for row in rows:
        for cell in row.get("cells", []):
            field = str(cell.get("field", ""))
            if not field.startswith("lap_"):
                continue
            summary = cell.get("lap_cell_candidate_summary", {})
            stats = fields.setdefault(field, {
                "cells": 0, "with_candidates": 0, "unambiguous": 0,
                "ambiguous": 0, "baseline_disagreement": 0, "baseline_only": 0, "manual_review_required": 0,
            })
            stats["cells"] += 1
            has_candidates = bool(summary.get("candidate_counts"))
            stats["with_candidates"] += int(has_candidates)
            stats["unambiguous"] += int(has_candidates and not summary.get("ambiguous", True))
            stats["ambiguous"] += int(summary.get("ambiguous", True))
            stats["baseline_disagreement"] += int(summary.get("baseline_disagreement", False))
            stats["baseline_only"] += int(summary.get("baseline_only", False))
            stats["manual_review_required"] += int(summary.get("manual_review_required", False))
    return {
        "scope": "single_reference_pdf_only",
        "verified": False,
        "production_eligible": False,
        "fields": fields,
        "totals": {
            key: sum(item[key] for item in fields.values())
            for key in ("cells", "with_candidates", "unambiguous", "ambiguous",
                        "baseline_disagreement", "baseline_only", "manual_review_required")
        },
    }


def build_lap_manual_review_queue(rows: list[dict]) -> list[dict]:
    """Build the review queue from the final, post-retry cell summaries."""
    return [
        {"row_index": row["row_index"], "field": cell["field"], "crop": cell["crop"],
         "candidate_summary": cell["lap_cell_candidate_summary"]}
        for row in rows for cell in row.get("cells", [])
        if str(cell.get("field", "")).startswith("lap_")
        and cell.get("lap_cell_candidate_summary", {}).get("manual_review_required", False)
    ]


def build_manual_review_records(rows: list[dict], source_pdf_url: str, source_sha256: str) -> list[dict]:
    """Create pending review templates without fabricating human decisions."""
    records = []
    for row in rows:
        for cell in row.get("cells", []):
            field = str(cell.get("field", ""))
            summary = cell.get("lap_cell_candidate_summary", {})
            if not field.startswith("lap_") or not summary.get("manual_review_required", False):
                continue
            candidates = []
            for attempt in cell.get("lap_cell_attempts", []):
                for candidate in attempt.get("candidates", []):
                    candidates.append({
                        "value": str(candidate.get("value", "")),
                        "confidence": float(candidate.get("confidence", -1)),
                        "preprocessing": str(attempt.get("preprocessing", "unknown")),
                        "psm": str(attempt.get("psm", "")),
                    })
            records.append({
                "source_pdf_url": source_pdf_url, "source_sha256": source_sha256,
                "row_index": int(row["row_index"]), "field": field,
                "crop_path": str(cell.get("crop", "")), "ocr_candidates": candidates,
                "manual_review_reasons": list(summary.get("manual_review_reasons", [])),
                "external_source_check": "not_checked", "external_source_url": None,
                "external_source_value": None, "human_review_status": "pending",
                "human_reviewer": None, "reviewed_at": None, "review_note": None,
                "production_eligible": False,
            })
    return records


def build_external_source_evidence_records(source_pdf_url: str, source_sha256: str,
                                           evidence_items: list[dict]) -> list[dict]:
    """Record independent source checks without changing OCR or human-review decisions."""
    records = []
    for item in evidence_items:
        check = str(item.get("external_source_check", "not_checked"))
        if check not in {"not_checked", "confirmed", "conflict"}:
            raise ValueError("Unsupported external source check status")
        external_url = item.get("external_source_url")
        if check != "not_checked" and not external_url:
            raise ValueError("A completed external source check requires a source URL")
        value = item.get("external_source_value")
        records.append({
            "source_pdf_url": source_pdf_url,
            "source_sha256": source_sha256,
            "row_index": int(item["row_index"]),
            "field": str(item["field"]),
            "horse_name": str(item.get("horse_name", "")),
            "external_source_check": check,
            "external_source_url": external_url,
            "external_source_value": None if value is None else str(value),
            "external_source_label": str(item.get("external_source_label", "")),
            "verification_basis": str(item.get("verification_basis", "independent_source_check")),
            "evidence_scope": "single_reference_sample_only",
            "human_review_status": "pending",
            "human_reviewer": None,
            "reviewed_at": None,
            "review_note": None,
            "production_eligible": False,
        })
    return records
