"""Strict cross-checking of JRA race metadata and runner identities.

This module only validates source linkage. It never repairs, infers, or imports
runner data. Names are compared after whitespace normalization only; no fuzzy
matching, transliteration, or horse-number guessing is performed.
"""
from __future__ import annotations

import re
from typing import Any

IDENTITY_FIELDS = ("date", "track", "race_number", "race_name", "surface", "distance")


def _normalize_name(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Horse name must be a non-empty string")
    return re.sub(r"\\s+", " ", value).strip()


def _required_metadata(metadata: dict[str, Any], source: str) -> dict[str, Any]:
    if not isinstance(metadata, dict):
        raise ValueError(f"{source} metadata must be an object")
    result = {}
    for field in IDENTITY_FIELDS:
        value = metadata.get(field)
        if value is None or value == "":
            raise ValueError(f"{source} metadata is missing {field}")
        if field == "race_number":
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{source} race_number must be a positive integer")
        elif field == "distance":
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{source} distance must be a positive integer")
        elif not isinstance(value, str) or not value.strip():
            raise ValueError(f"{source} {field} must be a non-empty string")
        result[field] = value.strip() if isinstance(value, str) else value
    return result


def _runner_keys(rows: list[dict], source: str) -> set[tuple[int, str]]:
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{source} runner rows must be a non-empty list")
    keys = set()
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"{source} runner row {index} must be an object")
        number = row.get("horse_number")
        if isinstance(number, bool) or not isinstance(number, int) or number <= 0:
            raise ValueError(f"{source} runner row {index} has invalid horse_number")
        name = _normalize_name(row.get("horse_name"))
        key = (number, name)
        if key in keys:
            raise ValueError(f"{source} contains duplicate runner identity {key}")
        keys.add(key)
    return keys


def validate_source_link(
    official_metadata: dict[str, Any],
    lap_metadata: dict[str, Any],
    official_runners: list[dict],
    lap_runners: list[dict],
) -> dict:
    """Return a pass only when race metadata and every runner identity match."""
    official = _required_metadata(official_metadata, "official")
    lap = _required_metadata(lap_metadata, "lap")
    mismatches = {
        field: {"official": official[field], "lap": lap[field]}
        for field in IDENTITY_FIELDS
        if official[field] != lap[field]
    }
    if mismatches:
        return {
            "passed": False,
            "reason": "race_metadata_mismatch",
            "metadata_mismatches": mismatches,
            "production_import": False,
        }

    official_keys = _runner_keys(official_runners, "official")
    lap_keys = _runner_keys(lap_runners, "lap")
    official_only = sorted(official_keys - lap_keys)
    lap_only = sorted(lap_keys - official_keys)
    if official_only or lap_only:
        return {
            "passed": False,
            "reason": "runner_identity_mismatch",
            "official_only": [
                {"horse_number": number, "horse_name": name}
                for number, name in official_only
            ],
            "lap_only": [
                {"horse_number": number, "horse_name": name}
                for number, name in lap_only
            ],
            "production_import": False,
        }

    return {
        "passed": True,
        "reason": "exact_race_and_runner_identity_match",
        "race_identity": official,
        "runner_count": len(official_keys),
        "matching_rule": "exact horse_number + whitespace-normalized horse_name",
        "production_import": False,
    }
