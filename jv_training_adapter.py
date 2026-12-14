"""Convert private JV-Link HC/WC fixed-width exports to the isolated training staging schema.

This module never connects to JV-Link and never approves licensing automatically.
Keep input and output files in a private environment; do not commit JV-VAN data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from training_data_staging import stage_training_records

JV_DATA_SPEC_URL = "https://jra-van.jp/dlb/sdv/sdk/JV-Data4901.pdf"
RECORD_LENGTHS = {"HC": 60, "WC": 105}


def _digits(raw: bytes, start: int, end: int) -> str:
    return raw[start:end].decode("ascii").strip()


def _validate_retrieved_at(value: str) -> None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError) as exc:
        raise ValueError("retrieved_at must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("retrieved_at must include an explicit timezone")


def _date(value: str, label: str) -> str:
    try:
        return datetime.strptime(value, "%Y%m%d").date().isoformat()
    except ValueError as exc:
        raise ValueError(f"Invalid {label} in JV record: {value!r}") from exc


def _seconds(raw: bytes, start: int, end: int) -> float | None:
    value = _digits(raw, start, end)
    if not value or set(value) <= {"0"} or set(value) <= {"9"}:
        return None
    if not value.isdigit():
        raise ValueError(f"Non-numeric JV time field: {value!r}")
    return int(value) / 10.0


def _record_body(record: bytes) -> bytes:
    if record.endswith(b"\r\n"):
        return record[:-2]
    if record.endswith(b"\n") or record.endswith(b"\r"):
        return record[:-1]
    return record


def parse_jv_training_record(record: bytes, *, retrieved_at: str) -> dict[str, Any]:
    """Parse one official HC (60-byte) or WC (105-byte) JV-Data record."""
    if not isinstance(record, bytes):
        raise TypeError("JV record must be bytes so byte offsets remain exact")
    _validate_retrieved_at(retrieved_at)
    raw = _record_body(record)
    record_type = raw[:2].decode("ascii", errors="strict")
    if record_type not in RECORD_LENGTHS:
        raise ValueError(f"Unsupported JV training record type: {record_type!r}")
    expected_body_length = RECORD_LENGTHS[record_type] - 2
    if len(raw) != expected_body_length:
        raise ValueError(
            f"{record_type} record body must be {expected_body_length} bytes; got {len(raw)}"
        )

    data_status = _digits(raw, 2, 3)
    created_date = _date(_digits(raw, 3, 11), "creation date")
    center_code = _digits(raw, 11, 12)
    if center_code not in {"0", "1"}:
        raise ValueError(f"Unknown training center code: {center_code!r}")
    center = {"0": "美浦", "1": "栗東"}[center_code]
    training_date = _date(_digits(raw, 12, 20), "training date")
    training_time = _digits(raw, 20, 24)
    if len(training_time) != 4 or not training_time.isdigit():
        raise ValueError(f"Invalid training time: {training_time!r}")
    bloodline = _digits(raw, 24, 34)
    if len(bloodline) != 10 or not bloodline.isdigit():
        raise ValueError(f"Invalid 10-digit bloodline registration number: {bloodline!r}")

    key = {
        "jv_record_type": record_type,
        "training_center": center,
        "training_date": training_date,
        "jv_training_time": training_time,
        "horse_bloodline_number": bloodline,
        "source_record_id": f"{record_type}:{center_code}:{training_date}:{training_time}:{bloodline}",
        "jv_created_date": created_date,
        "jv_data_status": data_status,
    }
    if data_status == "0":
        return {"action": "delete", "delete_event": key}
    if data_status != "1":
        raise ValueError(f"Unsupported {record_type} data status: {data_status!r}")

    row: dict[str, Any] = {
        "source_id": f"jra-van-datalab-jvlink-{record_type.lower()}",
        "source_url": JV_DATA_SPEC_URL,
        "retrieved_at": retrieved_at,
        # Never promote contract data to analysis eligibility by default.
        "license_status": "review_required",
        "training_date": training_date,
        "horse_bloodline_number": bloodline,
        "course_type": "坂路" if record_type == "HC" else "ウッド",
        "training_center": center,
        "horse_name": None,
        **key,
    }

    if record_type == "HC":
        fields = {
            "cumulative_4f_seconds": (34, 38),
            "lap_4f_to_3f_seconds": (38, 41),
            "cumulative_3f_seconds": (41, 45),
            "lap_3f_to_2f_seconds": (45, 48),
            "cumulative_2f_seconds": (48, 52),
            "lap_2f_to_1f_seconds": (52, 55),
            "lap_1f_seconds": (55, 58),
        }
    else:
        course_code = _digits(raw, 34, 35)
        direction_code = _digits(raw, 35, 36)
        if course_code not in {"0", "1", "2", "3", "4"}:
            raise ValueError(f"Unknown WC course code: {course_code!r}")
        if direction_code not in {"0", "1"}:
            raise ValueError(f"Unknown WC direction code: {direction_code!r}")
        row["jv_course_code"] = course_code
        row["jv_direction_code"] = direction_code
        fields = {}
        # JV-Data WC has cumulative totals from 10F to 2F and the final 1F split.
        for furlong in range(10, 1, -1):
            total_start = 37 + (10 - furlong) * 7
            lap_start = total_start + 4
            fields[f"cumulative_{furlong}f_seconds"] = (total_start, total_start + 4)
            fields[f"lap_{furlong}f_to_{furlong - 1}f_seconds"] = (lap_start, lap_start + 3)
        fields["lap_1f_seconds"] = (100, 103)

    for field, (start, end) in fields.items():
        value = _seconds(raw, start, end)
        if value is not None:
            row[field] = value
    # The final 200m split is also the cumulative time for the final 1F segment.
    final_lap = row.get("lap_1f_seconds")
    if final_lap is not None:
        row["cumulative_1f_seconds"] = final_lap
    return {"action": "upsert", "record": row}


def convert_jv_training_file(input_path: str | Path, *, retrieved_at: str) -> dict[str, Any]:
    source = Path(input_path)
    payload = source.read_bytes()
    if not payload:
        raise ValueError("JV training input file is empty")
    # JV-Link records are fixed-width and end with CR/LF. splitlines preserves
    # the byte boundaries while also accepting a final record without CR/LF.
    records = [line for line in payload.splitlines(keepends=True) if _record_body(line)]
    parsed = [parse_jv_training_record(line, retrieved_at=retrieved_at) for line in records]
    accepted = [item["record"] for item in parsed if item["action"] == "upsert"]
    deletes = [item["delete_event"] for item in parsed if item["action"] == "delete"]
    staging = stage_training_records(accepted)
    return {
        "dataset_type": "jvlink_training_conversion_preview",
        "source_file_sha256": hashlib.sha256(payload).hexdigest(),
        "input_record_count": len(parsed),
        "upsert_record_count": len(accepted),
        "delete_event_count": len(deletes),
        "delete_events": deletes,
        "staging": staging,
        "safety_notes": [
            "All converted rows remain review_required; this converter never grants approval.",
            "Delete records are preserved as audit events and do not erase staged history.",
            "Horse names are not present in HC/WC records and are not inferred.",
            "Identity is preserved as the exact 10-digit bloodline registration number.",
            "Keep input, output, backups and derived data in a private environment permitted by the contract.",
            "Do not upload JV-VAN data to GitHub, Actions artifacts/logs, GitHub Pages or public storage."
        ]
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Private JV-Link HC/WC fixed-width export")
    parser.add_argument("--output", required=True, help="Private JSON conversion preview path")
    parser.add_argument("--retrieved-at", required=True, help="ISO-8601 timestamp with timezone")
    args = parser.parse_args()
    result = convert_jv_training_file(args.input, retrieved_at=args.retrieved_at)
    destination = Path(args.output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"Converted {result['input_record_count']} JV records: "
        f"{result['upsert_record_count']} upserts, {result['delete_event_count']} delete events"
    )


if __name__ == "__main__":
    main()
