"""Apply manually verified identity crosswalks to private JV training staging.

A 10-digit bloodline number is never converted algorithmically. Each mapping
must be supplied with explicit documentary evidence and a timezone-aware review.
"""
from __future__ import annotations
import re
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

PROFILE_ID = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9-]+")
REGISTRATION = re.compile(r"[0-9]{4}-[0-9]{5}")
BLOODLINE = re.compile(r"[0-9]{10}")

def _text(value: Any) -> str:
    return str(value).strip() if value is not None else ""

def _timestamp(value: str) -> None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError) as exc:
        raise ValueError("verified_at must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("verified_at must include an explicit timezone")

def validate_identity_crosswalk(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate a one-to-one, evidence-backed bloodline-to-JRA identity map."""
    if not isinstance(rows, list):
        raise ValueError("crosswalk rows must be a list")
    by_bloodline = {}
    profile_owner = {}
    registration_owner = {}
    review_required = 0
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"crosswalk row {index + 1} must be an object")
        bloodline = _text(row.get("horse_bloodline_number"))
        profile = _text(row.get("horse_profile_id"))
        registration = _text(row.get("horse_registration_number"))
        status = _text(row.get("verification_status"))
        if not BLOODLINE.fullmatch(bloodline):
            raise ValueError(f"crosswalk row {index + 1}: bloodline number must be 10 digits")
        if not profile and not registration:
            raise ValueError(f"crosswalk row {index + 1}: a JRA profile ID or registration number is required")
        if profile and not PROFILE_ID.fullmatch(profile):
            raise ValueError(f"crosswalk row {index + 1}: invalid JRA profile ID")
        if registration and not REGISTRATION.fullmatch(registration):
            raise ValueError(f"crosswalk row {index + 1}: invalid JRA registration number")
        if status not in {"verified", "review_required"}:
            raise ValueError(f"crosswalk row {index + 1}: invalid verification_status")
        url = _text(row.get("evidence_source_url"))
        parsed_url = urlsplit(url)
        if parsed_url.scheme != "https" or not parsed_url.netloc:
            raise ValueError(f"crosswalk row {index + 1}: evidence_source_url must be HTTPS")
        if not _text(row.get("evidence_reference")):
            raise ValueError(f"crosswalk row {index + 1}: evidence_reference is required")
        verified_at = _text(row.get("verified_at"))
        _timestamp(verified_at)
        if bloodline in by_bloodline:
            raise ValueError(f"duplicate bloodline mapping: {bloodline}")
        if profile:
            owner = profile_owner.get(profile)
            if owner and owner != bloodline:
                raise ValueError(f"profile ID maps to multiple bloodline numbers: {profile}")
            profile_owner[profile] = bloodline
        if registration:
            owner = registration_owner.get(registration)
            if owner and owner != bloodline:
                raise ValueError(f"registration number maps to multiple bloodline numbers: {registration}")
            registration_owner[registration] = bloodline
        by_bloodline[bloodline] = {
            "horse_bloodline_number": bloodline,
            "horse_profile_id": profile or None,
            "horse_registration_number": registration or None,
            "verification_status": status,
            "evidence_source_url": url,
            "evidence_reference": _text(row["evidence_reference"]),
            "verified_at": verified_at,
        }
        if status != "verified":
            review_required += 1
    return {
        "record_count": len(rows),
        "verified_count": len(rows) - review_required,
        "review_required_count": review_required,
        "by_bloodline": by_bloodline,
    }

def apply_verified_identity_crosswalk(training_staging: dict[str, Any],
        crosswalk_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Enrich training rows only from unique, explicitly verified crosswalk rows."""
    if training_staging.get("dataset_type") != "external_horse_training_staging":
        raise ValueError("Unexpected training staging dataset")
    records = training_staging.get("records")
    if not isinstance(records, list):
        raise ValueError("Training staging is missing records")
    crosswalk = validate_identity_crosswalk(crosswalk_rows)
    verified = {key: value for key, value in crosswalk["by_bloodline"].items()
                if value["verification_status"] == "verified"}
    enriched = []
    matched = conflicts = unmatched = 0
    for original in records:
        row = dict(original)
        mapping = verified.get(_text(row.get("horse_bloodline_number")))
        if mapping is None:
            unmatched += 1
            enriched.append(row)
            continue
        existing_profile = _text(row.get("horse_profile_id"))
        existing_registration = _text(row.get("horse_registration_number"))
        mapped_profile = _text(mapping.get("horse_profile_id"))
        mapped_registration = _text(mapping.get("horse_registration_number"))
        if ((existing_profile and mapped_profile and existing_profile != mapped_profile)
                or (existing_registration and mapped_registration
                    and existing_registration != mapped_registration)):
            conflicts += 1
            enriched.append(row)
            continue
        if mapped_profile:
            row["horse_profile_id"] = mapped_profile
        if mapped_registration:
            row["horse_registration_number"] = mapped_registration
        row["identity_crosswalk_source_url"] = mapping["evidence_source_url"]
        row["identity_crosswalk_evidence_reference"] = mapping["evidence_reference"]
        row["identity_crosswalk_verified_at"] = mapping["verified_at"]
        matched += 1
        enriched.append(row)
    eligible = [row for row in enriched if row.get("license_status") == "approved"]
    return {
        **training_staging,
        "records": enriched,
        "analysis_eligible_records": eligible,
        "analysis_eligible_record_count": len(eligible),
        "identity_crosswalk_audit": {
            "mapping_record_count": crosswalk["record_count"],
            "verified_mapping_count": crosswalk["verified_count"],
            "review_required_mapping_count": crosswalk["review_required_count"],
            "matched_training_record_count": matched,
            "unmatched_training_record_count": unmatched,
            "identity_conflict_count": conflicts,
        },
        "identity_crosswalk_limitations": [
            "No algorithmic conversion between bloodline number, JRA profile ID or registration number.",
            "Only evidence-backed rows explicitly marked verified are applied.",
            "Review-required rows remain unmatched; conflicts are preserved without overwrite.",
            "No horse-name matching or inference is performed.",
        ],
    }
