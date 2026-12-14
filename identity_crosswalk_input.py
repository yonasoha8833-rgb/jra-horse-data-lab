"""Read private identity-crosswalk CSV/JSON files without uploading their contents."""
from __future__ import annotations
import csv, io, json
from pathlib import Path
from typing import Any
from training_identity_crosswalk import validate_identity_crosswalk

REQUIRED_COLUMNS = {
    "horse_bloodline_number", "horse_profile_id", "horse_registration_number",
    "verification_status", "evidence_source_url", "evidence_reference", "verified_at",
}
ALLOWED_COLUMNS = REQUIRED_COLUMNS

def read_identity_crosswalk_input(path: str | Path) -> list[dict[str, Any]]:
    """Read and strictly validate a private CSV or JSON identity crosswalk."""
    source = Path(path)
    raw = source.read_bytes()
    suffix = source.suffix.lower()
    if suffix == ".json":
        try:
            rows = json.loads(raw.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Crosswalk JSON must be valid UTF-8 JSON") from exc
        if not isinstance(rows, list):
            raise ValueError("Crosswalk JSON must contain an array")
    elif suffix == ".csv":
        try:
            decoded = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                decoded = raw.decode("cp932")
            except UnicodeDecodeError as exc:
                raise ValueError("Crosswalk CSV encoding must be UTF-8 or CP932") from exc
        reader = csv.reader(io.StringIO(decoded, newline=""))
        try:
            headers = next(reader)
        except StopIteration as exc:
            raise ValueError("Crosswalk CSV must include a header row") from exc
        if not headers or any(not header.strip() for header in headers):
            raise ValueError("Crosswalk CSV headers must not be empty")
        if len(headers) != len(set(headers)):
            raise ValueError("Crosswalk CSV headers must not contain duplicates")
        missing = sorted(REQUIRED_COLUMNS - set(headers))
        if missing:
            raise ValueError("Crosswalk CSV is missing required columns: " + ", ".join(missing))
        unknown = sorted(set(headers) - ALLOWED_COLUMNS)
        if unknown:
            raise ValueError("Crosswalk CSV contains unknown columns: " + ", ".join(unknown))
        rows = []
        for line_number, values in enumerate(reader, start=2):
            if not values:
                continue
            if len(values) != len(headers):
                raise ValueError(f"Crosswalk CSV line {line_number} has an unexpected column count")
            rows.append(dict(zip(headers, values)))
    else:
        raise ValueError("Crosswalk input file must use .csv or .json extension")
    validate_identity_crosswalk(rows)
    return rows
