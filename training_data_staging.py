"""Validate and stage licensed horse-training records separately from race results."""
from __future__ import annotations
import argparse, csv, io, json, math, re
from collections import Counter
from datetime import datetime
from urllib.parse import urlsplit
from pathlib import Path
from typing import Any

LICENSE_STATUSES = {"approved", "review_required", "restricted", "unknown"}
COURSE_TYPES = {"坂路", "ウッド", "芝", "ダート", "ポリトラック", "プール", "その他"}
TIME_FIELDS = ("cumulative_6f_seconds", "cumulative_5f_seconds", "cumulative_4f_seconds",
               "cumulative_3f_seconds", "cumulative_2f_seconds", "cumulative_1f_seconds")
REQUIRED = {"source_id", "source_url", "retrieved_at", "license_status",
            "training_date", "horse_name", "course_type"}
OPTIONAL = {"horse_profile_id", "horse_registration_number", "training_center",
            "track_condition", "workout_type", "rider", "partner_position",
            "source_record_id", *TIME_FIELDS}
CSV_FIELDS = REQUIRED | OPTIONAL

def _text(value: Any) -> str:
    return str(value).strip() if value is not None else ""

def validate_training_record(record: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(record, dict):
        raise ValueError("Training record must be an object")
    missing = sorted(key for key in REQUIRED if not _text(record.get(key)))
    if missing:
        raise ValueError("Missing required fields: " + ", ".join(missing))
    unknown = sorted(set(record) - CSV_FIELDS)
    if unknown:
        raise ValueError("Unknown fields: " + ", ".join(unknown))
    if _text(record["license_status"]) not in LICENSE_STATUSES:
        raise ValueError("Invalid license_status")
    source_url = urlsplit(_text(record["source_url"]))
    if source_url.scheme != "https" or not source_url.netloc:
        raise ValueError("source_url must be an absolute HTTPS URL")
    try:
        retrieved_at = datetime.fromisoformat(_text(record["retrieved_at"]).replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("retrieved_at must be an ISO-8601 timestamp") from exc
    if retrieved_at.tzinfo is None or retrieved_at.utcoffset() is None:
        raise ValueError("retrieved_at must include an explicit timezone")
    try:
        datetime.strptime(_text(record["training_date"]), "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError("training_date must use YYYY-MM-DD") from exc
    if _text(record["course_type"]) not in COURSE_TYPES:
        raise ValueError("course_type is not supported")
    profile_id = _text(record.get("horse_profile_id"))
    registration = _text(record.get("horse_registration_number"))
    if profile_id and not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9-]+", profile_id):
        raise ValueError("horse_profile_id is not a verified JRA profile ID")
    if registration and not re.fullmatch(r"[0-9]{4}-[0-9]{5}", registration):
        raise ValueError("horse_registration_number is not a valid JRA registration number")
    if not profile_id and not registration:
        raise ValueError("A verified horse_profile_id or horse_registration_number is required")
    if not _text(record["horse_name"]):
        raise ValueError("horse_name must not be empty")
    observed = []
    for field in TIME_FIELDS:
        raw = record.get(field)
        if raw is None or _text(raw) == "":
            continue
        try:
            value = float(raw)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{field} must be numeric") from exc
        if not math.isfinite(value) or not 8 <= value <= 180:
            raise ValueError(f"{field} must be finite and within 8-180 seconds")
        observed.append((TIME_FIELDS.index(field), value))
    if not observed:
        raise ValueError("At least one cumulative workout time is required")
    observed.sort()
    for (_, previous), (_, current) in zip(observed, observed[1:]):
        if current >= previous:
            raise ValueError("Cumulative workout times must decrease as the remaining distance shortens")
    return dict(record)

def read_training_input(path: str | Path) -> list[dict[str, Any]]:
    source_path = Path(path)
    raw = source_path.read_bytes()
    if source_path.suffix.lower() == ".json":
        rows = json.loads(raw.decode("utf-8-sig"))
        if not isinstance(rows, list):
            raise ValueError("Input JSON must contain an array")
        return rows
    if source_path.suffix.lower() != ".csv":
        raise ValueError("Input file must use .json or .csv extension")
    try:
        decoded = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        decoded = raw.decode("cp932")
    reader = csv.reader(io.StringIO(decoded, newline=""))
    try:
        headers = next(reader)
    except StopIteration as exc:
        raise ValueError("CSV must include a header row") from exc
    if not headers or any(not header.strip() for header in headers):
        raise ValueError("CSV headers must not be empty")
    if len(headers) != len(set(headers)):
        raise ValueError("CSV headers must not contain duplicates")
    missing = sorted(REQUIRED - set(headers))
    if missing:
        raise ValueError("CSV is missing required columns: " + ", ".join(missing))
    unknown = sorted(set(headers) - CSV_FIELDS)
    if unknown:
        raise ValueError("CSV contains unknown columns: " + ", ".join(unknown))
    rows = []
    for line_number, values in enumerate(reader, start=2):
        if not values:
            continue
        if len(values) != len(headers):
            raise ValueError(f"CSV row {line_number} has {len(values)} values; expected {len(headers)}")
        rows.append({key: value.strip() or None for key, value in zip(headers, values)})
    return rows

def stage_training_records(records: list[dict[str, Any]]) -> dict[str, Any]:
    validated = [validate_training_record(row) for row in records]
    source_counts = Counter(row["source_id"] for row in validated)
    license_counts = Counter(row["license_status"] for row in validated)
    course_counts = Counter(row["course_type"] for row in validated)
    duplicate_keys = Counter((row["training_date"],
        _text(row.get("horse_registration_number")) or _text(row.get("horse_profile_id")),
        row["course_type"], _text(row.get("training_center")),
        _text(row.get("source_record_id"))) for row in validated)
    return {"dataset_type": "external_horse_training_staging",
        "record_count": len(validated), "production_imported": False,
        "source_counts": dict(sorted(source_counts.items())),
        "license_status_counts": dict(sorted(license_counts.items())),
        "course_type_counts": dict(sorted(course_counts.items())),
        "duplicate_candidate_count": sum(count > 1 for count in duplicate_keys.values()),
        # Only explicitly approved records are exposed to downstream analysis.
        # Other records remain preserved in staging for audit and licensing review.
        "analysis_eligible_record_count": sum(row["license_status"] == "approved" for row in validated),
        "analysis_eligible_records": [row for row in validated if row["license_status"] == "approved"],
        "records": validated}

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="JSON array or CSV")
    parser.add_argument("--output", required=True, help="Separate staging JSON output")
    args = parser.parse_args()
    try:
        staged = stage_training_records(read_training_input(args.input))
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Training input validation failed: {exc}") from exc
    destination = Path(args.output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(staged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Staged {staged['record_count']} training records in {destination}")

if __name__ == "__main__":
    main()
