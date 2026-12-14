"""Validate and stage licensed horse-training records separately from race results."""
from __future__ import annotations
import argparse, csv, io, json, math, re
from collections import Counter
from datetime import datetime, date
from urllib.parse import urlsplit
from pathlib import Path
from typing import Any

LICENSE_STATUSES = {"approved", "review_required", "restricted", "unknown"}
COURSE_TYPES = {"坂路", "ウッド", "芝", "ダート", "ポリトラック", "プール", "その他"}
TIME_FIELDS = ("cumulative_10f_seconds", "cumulative_9f_seconds", "cumulative_8f_seconds",
               "cumulative_7f_seconds", "cumulative_6f_seconds", "cumulative_5f_seconds",
               "cumulative_4f_seconds", "cumulative_3f_seconds", "cumulative_2f_seconds",
               "cumulative_1f_seconds")
LAP_FIELDS = ("lap_10f_to_9f_seconds", "lap_9f_to_8f_seconds", "lap_8f_to_7f_seconds",
              "lap_7f_to_6f_seconds", "lap_6f_to_5f_seconds", "lap_5f_to_4f_seconds",
              "lap_4f_to_3f_seconds", "lap_3f_to_2f_seconds", "lap_2f_to_1f_seconds",
              "lap_1f_seconds")
REQUIRED = {"source_id", "source_url", "retrieved_at", "license_status",
            "training_date", "course_type"}
OPTIONAL = {"horse_name", "horse_profile_id", "horse_registration_number", "horse_bloodline_number", "training_center",
            "track_condition", "workout_type", "rider", "partner_position",
            "source_record_id", "jv_record_type", "jv_data_status", "jv_created_date",
            "jv_training_time", "jv_course_code", "jv_direction_code",
            "identity_crosswalk_source_url", "identity_crosswalk_evidence_reference",
            "identity_crosswalk_verified_at", *TIME_FIELDS, *LAP_FIELDS}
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
    bloodline = _text(record.get("horse_bloodline_number"))
    if bloodline and not re.fullmatch(r"[0-9]{10}", bloodline):
        raise ValueError("horse_bloodline_number must be a 10-digit JRA bloodline registration number")
    if not profile_id and not registration and not bloodline:
        raise ValueError("A verified horse_profile_id, horse_registration_number or horse_bloodline_number is required")
    if not _text(record.get("horse_name")) and not bloodline:
        raise ValueError("horse_name is required unless a verified horse_bloodline_number is present")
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
    for field in LAP_FIELDS:
        raw = record.get(field)
        if raw is None or _text(raw) == "":
            continue
        try:
            value = float(raw)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{field} must be numeric") from exc
        if not math.isfinite(value) or not 8 <= value <= 180:
            raise ValueError(f"{field} must be finite and within 8-180 seconds")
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
        _text(row.get("horse_registration_number")) or _text(row.get("horse_profile_id")) or _text(row.get("horse_bloodline_number")),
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


def _verified_identity(record: dict[str, Any]) -> tuple[str, str] | None:
    profile_id = _text(record.get("horse_profile_id"))
    registration = _text(record.get("horse_registration_number"))
    if profile_id and not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9-]+", profile_id):
        return None
    if registration and not re.fullmatch(r"[0-9]{4}-[0-9]{5}", registration):
        return None
    bloodline = _text(record.get("horse_bloodline_number"))
    if bloodline and not re.fullmatch(r"[0-9]{10}", bloodline):
        return None
    if profile_id:
        return ("profile", profile_id)
    if registration:
        return ("registration", registration)
    if bloodline:
        return ("bloodline", bloodline)
    return None


def link_training_to_future_races(training_staging: dict[str, Any],
        race_records: list[dict[str, Any]], *, max_days_before_race: int = 14) -> dict[str, Any]:
    """Link approved workouts to later flat races by exact identity only."""
    if not isinstance(max_days_before_race, int) or max_days_before_race < 0:
        raise ValueError("max_days_before_race must be a non-negative integer")
    if training_staging.get("dataset_type") != "external_horse_training_staging":
        raise ValueError("Unexpected training staging dataset")
    eligible = training_staging.get("analysis_eligible_records")
    if not isinstance(eligible, list):
        raise ValueError("Training staging is missing analysis_eligible_records")
    workouts = []
    for row in eligible:
        if not isinstance(row, dict) or row.get("license_status") != "approved":
            continue
        identity = _verified_identity(row)
        if identity is None:
            continue
        try:
            day = date.fromisoformat(_text(row.get("training_date")))
        except ValueError:
            continue
        workouts.append((row, identity, day))
    races = []
    for row in race_records or []:
        if not isinstance(row, dict):
            continue
        if "障害" in _text(row.get("race_class")) or _text(row.get("surface")) not in {"芝", "ダート"}:
            continue
        identity = _verified_identity(row)
        if identity is None:
            continue
        try:
            day = date.fromisoformat(_text(row.get("date")))
        except ValueError:
            continue
        races.append((row, identity, day))
    links, matched, conflicts = [], set(), 0
    for wi, (workout, wid, wday) in enumerate(workouts):
        for race, rid, rday in races:
            delta = (rday - wday).days
            if delta < 0 or delta > max_days_before_race:
                continue
            wp, rp = _text(workout.get("horse_profile_id")), _text(race.get("horse_profile_id"))
            wr, rr = _text(workout.get("horse_registration_number")), _text(race.get("horse_registration_number"))
            wb, rb = _text(workout.get("horse_bloodline_number")), _text(race.get("horse_bloodline_number"))
            if (wp and rp and wp != rp) or (wr and rr and wr != rr) or (wb and rb and wb != rb):
                conflicts += 1
                continue
            if wid != rid:
                continue
            links.append({
                "training_date": wday.isoformat(), "race_date": rday.isoformat(),
                "days_before_race": delta, "identity_type": wid[0], "identity_value": wid[1],
                "training_horse_name": _text(workout.get("horse_name")),
                "race_horse_name": _text(race.get("horse_name")),
                "course_type": workout.get("course_type"),
                "training_center": workout.get("training_center"),
                "training_source_id": workout.get("source_id"),
                "training_source_url": workout.get("source_url"),
                "training_source_record_id": workout.get("source_record_id"),
                "training_jv_record_type": workout.get("jv_record_type"),
                "training_jv_course_code": workout.get("jv_course_code"),
                "training_jv_direction_code": workout.get("jv_direction_code"),
                "cumulative_times": {field: workout.get(field) for field in TIME_FIELDS if workout.get(field) not in (None, "")},
                "lap_times": {field: workout.get(field) for field in LAP_FIELDS if workout.get(field) not in (None, "")},
                "race_class": race.get("race_class"), "race_track": race.get("track"),
                "race_surface": race.get("surface"), "race_distance": race.get("distance"),
                "race_finish": race.get("finish"), "race_field_size": race.get("field_size"),
                "race_individual_last3f": race.get("individual_last3f"),
                "race_last3f": race.get("race_last3f"), "race_last4f": race.get("race_last4f"),
                "race_lap_times": race.get("race_lap_times"),
                "race_corner_positions": race.get("corner_positions"), "race_source_url": race.get("source_url")
            })
            matched.add(wi)
    return {
        "dataset_type": "approved_training_to_flat_race_links",
        "max_days_before_race": max_days_before_race,
        "approved_training_records_considered": len(workouts),
        "flat_race_records_with_verified_identity": len(races),
        "matched_pair_count": len(links), "matched_training_record_count": len(matched),
        "unmatched_approved_training_record_count": len(workouts) - len(matched),
        "identity_conflict_count": conflicts, "links": links,
        "limitations": [
            "Exact JRA profile ID or exact registration number only; no name-only matching.",
            "Training date must be on or before the race date and within the configured window.",
            "Only license_status=approved records are considered.",
            "Obstacle races and rows without verified horse identity are excluded.",
            "Associations are descriptive and do not establish training effects or predictive value."
        ]
    }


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
