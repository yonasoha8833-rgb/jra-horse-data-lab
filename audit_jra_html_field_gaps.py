"""Read-only audit of missing runner-level fields in the JRA HTML sidecar."""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

INPUT = Path("data/jra_html_results.json")
OUTPUT = Path("data/jra_html_field_gap_audit.json")
NON_FINISH_STATUSES = {"中止", "競走中止", "取消", "除外", "失格"}
FIELDS = ("individual_last3f", "corner_positions")


def _missing(value: Any) -> bool:
    return value is None or value == "" or value == []


def build_field_gap_audit(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Classify absent fields without inferring or changing any runner value."""
    grouped: dict[tuple[Any, Any, Any], list[dict[str, Any]]] = defaultdict(list)
    for row in records:
        grouped[(row.get("date"), row.get("track"), row.get("race_number"))].append(row)

    gaps: list[dict[str, Any]] = []
    counts: dict[str, Counter[str]] = {field: Counter() for field in FIELDS}
    for field in FIELDS:
        for row in records:
            if not _missing(row.get(field)):
                continue
            status = str(row.get("result_status") or "")
            classification = (
                "not_applicable_non_finisher"
                if status in NON_FINISH_STATUSES
                else "review_required"
            )
            counts[field][classification] += 1
            gaps.append({
                "field": field,
                "classification": classification,
                "date": row.get("date"),
                "track": row.get("track"),
                "race_number": row.get("race_number"),
                "horse_number": row.get("horse_number"),
                "horse_name": row.get("horse_name"),
                "finish": row.get("finish"),
                "result_status": row.get("result_status"),
                "source_url": row.get("source_url"),
            })

    review = [item for item in gaps if item["classification"] == "review_required"]
    races = sorted({
        (item["date"], item["track"], item["race_number"])
        for item in review
    }, key=lambda key: tuple(str(part) for part in key))
    return {
        "schema_version": 1,
        "source": "data/jra_html_results.json",
        "policy": {
            "read_only": True,
            "values_filled": False,
            "horse_identity_changed": False,
            "non_finishers_treated_as_not_applicable": True,
        },
        "summary": {
            "runner_rows": len(records),
            "missing_individual_last3f": sum(counts["individual_last3f"].values()),
            "missing_corner_positions": sum(counts["corner_positions"].values()),
            "individual_last3f_review_required": counts["individual_last3f"]["review_required"],
            "corner_positions_review_required": counts["corner_positions"]["review_required"],
            "non_finisher_missing_fields": sum(
                count["not_applicable_non_finisher"] for count in counts.values()
            ),
            "review_required_races": len(races),
        },
        "field_counts": {
            field: dict(counts[field]) for field in FIELDS
        },
        "review_required_races": [
            {"date": date, "track": track, "race_number": race}
            for date, track, race in races
        ],
        "gaps": gaps,
        "notes": [
            "Diagnostic only; no missing value is inferred or filled.",
            "Missing values for non-finishers are classified as not applicable.",
            "Missing values for finishers or rows without an explicit non-finisher status require source review.",
        ],
    }


def main() -> None:
    data = json.loads(INPUT.read_text(encoding="utf-8"))
    records = [row for row in data.get("records", []) if isinstance(row, dict)]
    audit = build_field_gap_audit(records)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(audit["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
