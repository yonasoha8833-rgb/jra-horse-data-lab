"""Stage a licensed external CSV as a provenance-tagged sidecar.

This tool never merges staged rows into official production records. Field
mapping is explicit and required; values are not guessed or silently repaired.
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter
from datetime import datetime, timezone
import json
import re
from pathlib import Path
from typing import Any

REQUIRED_FIELDS = ("date", "track", "race_number", "horse_number", "horse_name")
DATE_RE = re.compile(r"^\\d{4}-\\d{2}-\\d{2}$")
ASCII_INT_RE = re.compile(r"^[0-9]+$")


def _clean(value: Any) -> str:
    return "" if value is None else str(value).strip()


def validate_manifest(manifest: dict[str, Any]) -> None:
    required = ("source_id", "source_name", "source_url", "license_name", "license_url")
    missing = [key for key in required if not _clean(manifest.get(key))]
    if missing:
        raise ValueError("source manifest missing required fields: " + ", ".join(missing))
    if manifest.get("approved_for_ingestion") is not True:
        raise ValueError("source is not approved_for_ingestion; review its license and terms first")


def _parse_required_integer(value: str, field: str) -> int:
    if not ASCII_INT_RE.fullmatch(value):
        raise ValueError(f"{field} must be an explicit ASCII integer")
    return int(value)


def stage_rows(
    rows: list[dict[str, Any]],
    field_mapping: dict[str, str],
    manifest: dict[str, Any],
    retrieved_at: str | None = None,
) -> dict[str, Any]:
    """Validate CSV rows and return accepted/rejected sidecar records."""
    validate_manifest(manifest)
    if not isinstance(field_mapping, dict) or not field_mapping:
        raise ValueError("field_mapping must explicitly map CSV headers to normalized fields")
    missing_targets = [field for field in REQUIRED_FIELDS if field not in field_mapping.values()]
    if missing_targets:
        raise ValueError("field_mapping must include: " + ", ".join(missing_targets))

    timestamp = retrieved_at or datetime.now(timezone.utc).isoformat()
    prepared: list[tuple[int, dict[str, Any], dict[str, Any]]] = []
    rejected: list[dict[str, Any]] = []
    identities: list[tuple[str, str, int, int] | None] = []

    for line_number, raw in enumerate(rows, start=2):
        mapped: dict[str, Any] = {}
        missing_headers = []
        for source_header, target_field in field_mapping.items():
            if source_header not in raw:
                missing_headers.append(source_header)
            else:
                mapped[target_field] = _clean(raw.get(source_header))
        if missing_headers:
            rejected.append({"line_number": line_number, "reason": "mapped_csv_header_missing",
                             "headers": missing_headers, "raw_source_row": raw})
            identities.append(None)
            continue

        errors = []
        date = _clean(mapped.get("date"))
        track = _clean(mapped.get("track"))
        horse_name = _clean(mapped.get("horse_name"))
        if not DATE_RE.fullmatch(date):
            errors.append("date_not_yyyy_mm_dd")
        if not track:
            errors.append("track_missing")
        if not horse_name:
            errors.append("horse_name_missing")
        try:
            race_number = _parse_required_integer(_clean(mapped.get("race_number")), "race_number")
            if not 1 <= race_number <= 12:
                errors.append("race_number_out_of_range")
        except ValueError as exc:
            race_number = None
            errors.append(str(exc))
        try:
            horse_number = _parse_required_integer(_clean(mapped.get("horse_number")), "horse_number")
            if not 1 <= horse_number <= 18:
                errors.append("horse_number_out_of_range")
        except ValueError as exc:
            horse_number = None
            errors.append(str(exc))

        identity = None
        if race_number is not None and horse_number is not None and date and track:
            identity = (date, track, race_number, horse_number)
        identities.append(identity)
        if errors:
            rejected.append({"line_number": line_number, "reason": "invalid_required_fields",
                             "errors": errors, "raw_source_row": raw})
            continue

        record = dict(mapped)
        record["date"] = date
        record["track"] = track
        record["race_number"] = race_number
        record["horse_number"] = horse_number
        record["horse_name"] = horse_name
        prepared.append((line_number, record, raw))

    counts = Counter(identity for identity in identities if identity is not None)
    duplicate_identities = {identity for identity, count in counts.items() if count > 1}
    accepted = []
    for line_number, record, raw in prepared:
        identity = (record["date"], record["track"], record["race_number"], record["horse_number"])
        if identity in duplicate_identities:
            rejected.append({"line_number": line_number, "reason": "duplicate_runner_identity",
                             "identity": list(identity), "raw_source_row": raw})
            continue
        accepted.append({
            **record,
            "source_provenance": {
                "source_id": manifest["source_id"],
                "source_name": manifest["source_name"],
                "source_url": manifest["source_url"],
                "license_name": manifest["license_name"],
                "license_url": manifest["license_url"],
                "retrieved_at": timestamp,
                "source_row_number": line_number,
                "field_mapping": dict(field_mapping),
                "raw_source_row": raw,
            },
            "data_quality_status": "external_staged_unverified",
        })

    return {
        "schema_version": 1,
        "source": {
            "source_id": manifest["source_id"],
            "source_name": manifest["source_name"],
            "source_url": manifest["source_url"],
            "license_name": manifest["license_name"],
            "license_url": manifest["license_url"],
            "retrieved_at": timestamp,
        },
        "accepted_count": len(accepted),
        "rejected_count": len(rejected),
        "accepted_records": accepted,
        "rejected_records": sorted(rejected, key=lambda item: item["line_number"]),
        "automatic_merge_performed": False,
        "notes": [
            "External records are staged separately from official JRA records.",
            "No horse number, race identity, or missing field is inferred.",
            "Field values remain unverified until cross-source validation.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--mapping", required=True, type=Path,
                        help="JSON object mapping CSV column names to normalized field names")
    parser.add_argument("--manifest", required=True, type=Path,
                        help="JSON source/license manifest with approved_for_ingestion=true")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    mapping = json.loads(args.mapping.read_text(encoding="utf-8"))
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    with args.csv.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    result = stage_rows(rows, mapping, manifest)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\\n",
                           encoding="utf-8")
    print(json.dumps({"accepted": result["accepted_count"],
                      "rejected": result["rejected_count"],
                      "automatic_merge_performed": False}, ensure_ascii=False))


if __name__ == "__main__":
    main()
