"""Safely stage external racing records without modifying production datasets.

External records retain provenance and licensing status. Matching is report-only:
this module never merges or overwrites official records.
"""
from __future__ import annotations

import argparse
import csv
import io
from collections import defaultdict
from datetime import datetime
import json
import math
from pathlib import Path
import re
import unicodedata
from typing import Any, Iterable

LICENSE_STATUSES = {"approved", "review_required", "restricted", "unknown"}
VALID_TRACKS = {"札幌", "函館", "福島", "新潟", "東京", "中山", "中京", "京都", "阪神", "小倉"}


def _text(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def normalize_horse_name(value: Any) -> str:
    """Normalize typography and whitespace only; do not remove meaningful symbols."""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", _text(value)))


def validate_external_record(record: dict[str, Any]) -> dict[str, Any]:
    """Validate provenance and core identity fields while preserving source values."""
    if not isinstance(record, dict):
        raise ValueError("External record must be an object")
    required = ("source_id", "source_url", "retrieved_at", "license_status",
                "date", "track", "race_number", "horse_name")
    missing = [key for key in required if not _text(record.get(key))]
    if missing:
        raise ValueError("Missing required fields: " + ", ".join(missing))
    status = _text(record["license_status"])
    if status not in LICENSE_STATUSES:
        raise ValueError(f"Invalid license_status: {status}")
    url = _text(record["source_url"])
    if not url.startswith("https://"):
        raise ValueError("source_url must use HTTPS")
    try:
        datetime.fromisoformat(_text(record["retrieved_at"]).replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("retrieved_at must be an ISO-8601 timestamp") from exc
    try:
        datetime.strptime(_text(record["date"]), "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError("date must use YYYY-MM-DD") from exc
    if _text(record["track"]) not in VALID_TRACKS:
        raise ValueError("track must be a recognized JRA racecourse")
    race_number = record["race_number"]
    if isinstance(race_number, bool) or not str(race_number).isdigit() or not 1 <= int(race_number) <= 12:
        raise ValueError("race_number must be an integer from 1 to 12")
    if not normalize_horse_name(record["horse_name"]):
        raise ValueError("horse_name must not be empty")
    for key, low, high in (("horse_number", 1, 18), ("distance", 800, 5000)):
        value = record.get(key)
        if value is not None:
            if isinstance(value, bool) or not str(value).isdigit() or not low <= int(value) <= high:
                raise ValueError(f"{key} must be an integer from {low} to {high}")
    if record.get("individual_last3f") is not None:
        try:
            last3f = float(record["individual_last3f"])
        except (TypeError, ValueError) as exc:
            raise ValueError("individual_last3f must be numeric") from exc
        if not math.isfinite(last3f) or not 20 <= last3f <= 60:
            raise ValueError("individual_last3f must be a finite value within 20-60 seconds")
    for field in ("race_last3f", "race_last4f"):
        if record.get(field) is not None:
            try:
                value = float(record[field])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{field} must be numeric") from exc
            if not math.isfinite(value) or not 20 <= value <= 60:
                raise ValueError(f"{field} must be a finite value within 20-60 seconds")
    if record.get("race_lap_times") is not None:
        laps = record["race_lap_times"]
        if not isinstance(laps, list) or not 4 <= len(laps) <= 25:
            raise ValueError("race_lap_times must be a list containing 4-25 lap values")
        try:
            lap_values = [float(value) for value in laps]
        except (TypeError, ValueError) as exc:
            raise ValueError("race_lap_times must contain numeric values") from exc
        if any(not math.isfinite(value) or not 8 <= value <= 40 for value in lap_values):
            raise ValueError("race_lap_times values must be finite and within 8-40 seconds")
    return dict(record)


def _race_key(record: dict[str, Any]) -> tuple[str, str, str]:
    date, track, race_number = (_text(record.get(k)) for k in ("date", "track", "race_number"))
    return date, track, race_number


def build_match_report(
    external_records: Iterable[dict[str, Any]],
    official_records: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Report exact/ambiguous candidates and conflicts; never auto-merge.

    Race identity is exact date/track/race number. Horse identity prefers an
    exact registration number; otherwise it requires exact normalized name and
    horse number. Conflicting secondary identity fields remain visible and block
    production review even when the registration number matches.
    """
    official_by_race: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in official_records:
        if all(_text(row.get(k)) for k in ("date", "track", "race_number")):
            official_by_race[_race_key(row)].append(row)

    identity_fields = ("horse_name", "horse_number", "horse_registration_number")
    value_fields = (
        "distance", "surface", "going", "race_class",
        "individual_last3f", "race_last3f", "race_last4f",
        "race_lap_times", "corner_positions",
    )
    report = []
    for external in external_records:
        race_key = _race_key(external)
        race_rows = official_by_race.get(race_key, [])
        registration = _text(external.get("horse_registration_number"))
        name = normalize_horse_name(external.get("horse_name"))
        number = _text(external.get("horse_number"))
        candidates = []
        for official in race_rows:
            official_registration = _text(official.get("horse_registration_number"))
            if registration and official_registration:
                identity_match = registration == official_registration
            else:
                identity_match = bool(
                    name and number
                    and name == normalize_horse_name(official.get("horse_name"))
                    and number == _text(official.get("horse_number"))
                )
            if identity_match:
                candidates.append(official)

        identity_conflicts = []
        value_conflicts = []
        if len(candidates) == 1:
            official = candidates[0]
            for field in identity_fields:
                ext_value = _text(external.get(field))
                off_value = _text(official.get(field))
                if ext_value and off_value:
                    equal = (
                        normalize_horse_name(ext_value) == normalize_horse_name(off_value)
                        if field == "horse_name" else ext_value == off_value
                    )
                    if not equal:
                        identity_conflicts.append(field)
            for field in value_fields:
                ext_value, off_value = external.get(field), official.get(field)
                if ext_value is not None and ext_value != "" and off_value is not None and off_value != "":
                    if ext_value != off_value:
                        value_conflicts.append(field)

        if len(candidates) > 1:
            status = "ambiguous"
        elif len(candidates) == 1 and identity_conflicts:
            status = "identity_conflict"
        elif len(candidates) == 1:
            status = "exact_candidate"
        elif not race_rows:
            status = "race_not_found"
        elif not number and not registration:
            status = "insufficient_horse_identity"
        else:
            status = "horse_not_found"

        report.append({
            "source_id": _text(external.get("source_id")),
            "source_url": _text(external.get("source_url")),
            "race_key": {"date": race_key[0], "track": race_key[1], "race_number": race_key[2]},
            "horse_name": _text(external.get("horse_name")),
            "match_status": status,
            "candidate_count": len(candidates),
            "candidate_horse_numbers": sorted({_text(row.get("horse_number")) for row in candidates}),
            "identity_conflicts": identity_conflicts,
            "value_conflicts": value_conflicts,
            "license_status": _text(external.get("license_status")),
            "eligible_for_production_review": _text(external.get("license_status")) == "approved"
                and status == "exact_candidate"
                and not identity_conflicts
                and not value_conflicts,
        })
    return report


def summarize_record_coverage(records: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Count field coverage and strict matching readiness without inferring values."""
    rows = list(records)
    fields = (
        "date", "track", "race_number", "race_class", "horse_number",
        "horse_name", "horse_registration_number", "individual_last3f",
        "race_last3f", "race_last4f", "race_lap_times", "corner_positions",
        "distance", "surface", "going",
    )
    counts = {
        field: sum(row.get(field) is not None and row.get(field) != "" for row in rows)
        for field in fields
    }
    valid_lap_rows = [
        row for row in rows
        if isinstance(row.get("race_lap_times"), list)
        and 4 <= len(row["race_lap_times"]) <= 25
        and all(
            isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and 8 <= value <= 40
            for value in row["race_lap_times"]
        )
    ]
    closing_time_rows = [
        row for row in rows
        if any(
            isinstance(row.get(field), (int, float))
            and not isinstance(row.get(field), bool)
            and math.isfinite(row[field]) and 20 <= row[field] <= 60
            for field in ("race_last3f", "race_last4f")
        )
    ]
    individual_finishing_rows = [
        row for row in rows
        if isinstance(row.get("individual_last3f"), (int, float))
        and not isinstance(row.get("individual_last3f"), bool)
        and math.isfinite(row["individual_last3f"])
        and 20 <= row["individual_last3f"] <= 60
    ]
    position_rows = [
        row for row in rows
        if any(_text(row.get(field)) for field in ("corner_positions", "corner_3", "corner_4"))
    ]
    race_ready = sum(
        all(_text(row.get(field)) for field in ("date", "track", "race_number"))
        for row in rows
    )
    horse_ready = sum(
        bool(_text(row.get("horse_registration_number")))
        or bool(_text(row.get("horse_name")) and _text(row.get("horse_number")))
        for row in rows
    )
    return {
        "record_count": len(rows),
        "field_counts": counts,
        "lap_analysis_coverage": {
            "valid_race_lap_array_record_count": len(valid_lap_rows),
            "race_closing_3f_or_4f_record_count": len(closing_time_rows),
            "individual_last3f_record_count": len(individual_finishing_rows),
            "corner_position_record_count": len(position_rows),
            "complete_pace_record_count": sum(
                row in valid_lap_rows
                and row in closing_time_rows
                for row in rows
            ),
            "lap_array_length_counts": dict(sorted({
                str(length): sum(
                    row in valid_lap_rows and len(row["race_lap_times"]) == length
                    for row in rows
                )
                for length in {len(row["race_lap_times"]) for row in valid_lap_rows}
            }.items())),
        },
        "race_identity_ready_count": race_ready,
        "horse_identity_ready_count": horse_ready,
        "strict_join_ready_count": sum(
            all(_text(row.get(field)) for field in ("date", "track", "race_number"))
            and (
                bool(_text(row.get("horse_registration_number")))
                or bool(_text(row.get("horse_name")) and _text(row.get("horse_number")))
            )
            for row in rows
        ),
        "race_class_values": dict(sorted({
            _text(row.get("race_class")): sum(
                _text(other.get("race_class")) == _text(row.get("race_class"))
                for other in rows
            )
            for row in rows if _text(row.get("race_class"))
        }.items())),
    }



def summarize_class_coverage(records: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Report stored field coverage by exact race-class label, without inference.

    Runner-record counts and distinct race counts are kept separate. Rows with
    missing race identity still contribute to field counts, but never to the
    distinct-race count.
    """
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in records:
        race_class = _text(row.get("race_class"))
        if race_class:
            grouped[race_class].append(row)

    report = {}
    coverage_fields = (
        "race_lap_times", "race_last3f", "race_last4f",
        "individual_last3f", "corner_positions", "corner_3", "corner_4",
        "distance", "surface", "going", "horse_registration_number",
    )
    for race_class, rows in sorted(grouped.items()):
        race_keys = {
            _race_key(row)
            for row in rows
            if all(_text(row.get(field)) for field in ("date", "track", "race_number"))
        }
        valid_lap_count = sum(
            isinstance(row.get("race_lap_times"), list)
            and 4 <= len(row["race_lap_times"]) <= 25
            and all(
                isinstance(value, (int, float)) and not isinstance(value, bool)
                and math.isfinite(value) and 8 <= value <= 40
                for value in row["race_lap_times"]
            )
            for row in rows
        )
        field_counts = {
            field: sum(row.get(field) is not None and row.get(field) != "" for row in rows)
            for field in coverage_fields
        }
        closing_count = sum(
            any(
                isinstance(row.get(field), (int, float))
                and not isinstance(row.get(field), bool)
                and math.isfinite(row[field]) and 20 <= row[field] <= 60
                for field in ("race_last3f", "race_last4f")
            )
            for row in rows
        )
        position_count = sum(
            any(_text(row.get(field)) for field in ("corner_positions", "corner_3", "corner_4"))
            for row in rows
        )
        denominator = len(rows)
        report[race_class] = {
            "record_count": denominator,
            "distinct_race_count": len(race_keys),
            "field_counts": field_counts,
            "field_coverage_percentages": {
                field: round(count / denominator * 100, 1)
                for field, count in field_counts.items()
            },
            "valid_lap_array_record_count": valid_lap_count,
            "valid_lap_array_coverage_percentage": round(valid_lap_count / denominator * 100, 1),
            "race_closing_3f_or_4f_record_count": closing_count,
            "race_closing_3f_or_4f_coverage_percentage": round(closing_count / denominator * 100, 1),
            "position_record_count": position_count,
            "position_coverage_percentage": round(position_count / denominator * 100, 1),
        }
    return report


def build_dataset_compatibility_audit(
    official_records: Iterable[dict[str, Any]],
    replay_records: Iterable[dict[str, Any]],
) -> dict[str, Any]:
    """Compare available join fields; never alter either input dataset."""
    official = list(official_records)
    replay = list(replay_records)
    return {
        "official_results": summarize_record_coverage(official),
        "graded_replay_results": summarize_record_coverage(replay),
        "official_class_coverage": summarize_class_coverage(official),
        "graded_replay_class_coverage": summarize_class_coverage(replay),
        "strict_race_join_possible_replay_rows": sum(
            all(_text(row.get(field)) for field in ("date", "track", "race_number"))
            for row in replay
        ),
        "notes": [
            "Coverage counts are based only on stored non-empty fields.",
            "Missing race numbers, class labels, and identifiers are not inferred.",
            "This audit is read-only; it does not merge or overwrite records.",
        ],
    }


def stage_records(records: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Validate and wrap source records; no network access or production writes."""
    staged = [validate_external_record(row) for row in records]
    return {
        "schema_version": 1,
        "dataset_type": "external_race_data_staging",
        "record_count": len(staged),
        "records": staged,
        "notes": [
            "Staging only: records are not merged into official production datasets.",
            "License status is an operator-supplied review label, not legal advice.",
            "Matching reports are candidates only and require human review.",
        ],
    }


def read_external_input(path: str | Path) -> list[dict[str, Any]]:
    """Read canonical JSON or CSV staging records; never infer provider fields."""
    source_path = Path(path)
    suffix = source_path.suffix.lower()
    raw = source_path.read_bytes()
    if suffix == ".json":
        rows = json.loads(raw.decode("utf-8-sig"))
        if not isinstance(rows, list):
            raise ValueError("Input JSON must contain an array")
        return rows
    if suffix != ".csv":
        raise ValueError("Input file must use .json or .csv extension")

    try:
        decoded = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        decoded = raw.decode("cp932")

    required = {"source_id", "source_url", "retrieved_at", "license_status",
                "date", "track", "race_number", "horse_name"}
    allowed = required | {
        "horse_number", "horse_registration_number", "individual_last3f",
        "race_last3f", "race_last4f", "race_lap_times", "corner_positions",
        "distance", "surface", "going", "race_class",
    }
    reader = csv.reader(io.StringIO(decoded, newline=""))
    try:
        headers = next(reader)
    except StopIteration:
        raise ValueError("CSV must include a header row")
    if not headers or any(not header.strip() for header in headers):
        raise ValueError("CSV headers must not be empty")
    if len(headers) != len(set(headers)):
        raise ValueError("CSV headers must not contain duplicates")
    missing = sorted(required - set(headers))
    if missing:
        raise ValueError("CSV is missing required columns: " + ", ".join(missing))
    unknown = sorted(set(headers) - allowed)
    if unknown:
        raise ValueError("CSV contains unknown columns: " + ", ".join(unknown))

    rows = []
    for line_number, values in enumerate(reader, start=2):
        if not values:
            continue
        if len(values) != len(headers):
            raise ValueError(
                f"CSV row {line_number} has {len(values)} values; expected {len(headers)}"
            )
        cleaned = {
            key: (value.strip() if value.strip() else None)
            for key, value in zip(headers, values)
        }
        if cleaned.get("race_lap_times") is not None:
            try:
                cleaned["race_lap_times"] = json.loads(cleaned["race_lap_times"])
            except json.JSONDecodeError as exc:
                raise ValueError(f"CSV row {line_number} race_lap_times must be a JSON array") from exc
        rows.append(cleaned)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Canonical JSON array or CSV with header row")
    parser.add_argument("--output", required=True, help="Separate staging JSON output path")
    args = parser.parse_args()
    try:
        source = read_external_input(args.input)
        result = stage_records(source)
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Input validation failed: {exc}") from exc
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Staged {result['record_count']} external records in {args.output}")


if __name__ == "__main__":
    main()
