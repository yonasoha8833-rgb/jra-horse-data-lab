"""Audit PDF race coverage against the official HTML sidecar and catalog.

# Re-run the read-only audit after the 2026-12-27 official HTML refresh.

This is a diagnostic only: it never changes runner identities or fills missing data.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

PDF_RESULTS = Path("data/race_results.json")
HTML_RESULTS = Path("data/jra_html_results.json")
HTML_CATALOG = Path("data/jra_html_catalog.json")
OUTPUT = Path("data/pdf_html_coverage_audit.json")

CNAME_PATTERN = re.compile(
    r"^(?:pw|sw)01sde(?P<track_code>\d{4})\d{8}(?P<race>\d{2})(?P<date>20\d{6})/[A-Za-z0-9]+"
)

# Official JRA CNAME venue codes can occur in the catalog before a matching
# HTML result has been imported. Keep these two stable codes resolvable without
# relying on an already-imported row to teach the audit their track names.
KNOWN_TRACK_CODE_NAMES = {
    "1001": "札幌",
    "1002": "函館",
}


def _race_key(row: dict[str, Any]) -> tuple[str, str, int] | None:
    date = str(row.get("date") or "").strip()
    track = str(row.get("track") or "").strip()
    try:
        race_number = int(row.get("race_number"))
    except (TypeError, ValueError):
        return None
    if not date or not track or not 1 <= race_number <= 12:
        return None
    return date, track, race_number


# Verified against JRA's official 2026 meeting calendar:
# 1回京都6日 = 2026-01-17; 2回小倉7日 = 2026-07-18.
# This mapping affects audit matching only; it does not rewrite runner records.
VERIFIED_PDF_MEETING_DATES = {
    "2026-1kyoto6.pdf": "2026-01-17",
    "2026-2kokura7.pdf": "2026-07-18",
}
# JRA's official 2026-07-18 program identifies 2回小倉7日 4R as a 3,390m steeplechase.
VERIFIED_PDF_OBSTACLE_RACES = {("2026-2kokura7.pdf", 4)}


def _pdf_source_name(row: dict[str, Any]) -> str:
    return urlparse(str(row.get("source_url") or "")).path.rsplit("/", 1)[-1]


def _pdf_race_key(row: dict[str, Any]) -> tuple[str, str, int] | None:
    key = _race_key(row)
    if key is None:
        return None
    verified_date = VERIFIED_PDF_MEETING_DATES.get(_pdf_source_name(row))
    return (verified_date, key[1], key[2]) if verified_date else key


def _is_verified_pdf_obstacle(row: dict[str, Any]) -> bool:
    try:
        race_number = int(row.get("race_number"))
    except (TypeError, ValueError):
        return False
    return (_pdf_source_name(row), race_number) in VERIFIED_PDF_OBSTACLE_RACES


def _cname_parts(url: str) -> tuple[str, str, int] | None:
    try:
        values = parse_qs(urlparse(url).query).get("CNAME", [])
    except (TypeError, ValueError):
        return None
    if len(values) != 1:
        return None
    match = CNAME_PATTERN.fullmatch(values[0])
    if not match:
        return None
    date_digits = match.group("date")
    date = f"{date_digits[:4]}-{date_digits[4:6]}-{date_digits[6:8]}"
    return match.group("track_code"), date, int(match.group("race"))


def build_coverage_audit(
    pdf_records: list[dict[str, Any]],
    html_records: list[dict[str, Any]],
    catalog_items: list[dict[str, Any]],
    skipped_obstacle_urls: list[str] | None = None,
) -> dict[str, Any]:
    """Classify each PDF race absent from HTML as catalog-missing or import-pending."""
    track_names_by_code: dict[str, set[str]] = defaultdict(set)
    for row in html_records:
        parts = _cname_parts(str(row.get("source_url") or ""))
        track = str(row.get("track") or "").strip()
        if parts and track:
            track_names_by_code[parts[0]].add(track)

    track_code_mapping = dict(KNOWN_TRACK_CODE_NAMES)
    for code, names in track_names_by_code.items():
        if len(names) == 1:
            # Prefer observed official result metadata over the fallback map.
            track_code_mapping[code] = next(iter(names))
        else:
            # Conflicting observed names must remain unresolved.
            track_code_mapping.pop(code, None)

    html_race_keys = {
        key for row in html_records if (key := _race_key(row)) is not None
    }
    pdf_races: dict[tuple[str, str, int], dict[str, Any]] = {}
    verified_pdf_obstacle_rows = [row for row in pdf_records if _is_verified_pdf_obstacle(row)]
    for row in pdf_records:
        key = _pdf_race_key(row)
        if key is None:
            continue
        item = pdf_races.setdefault(
            key,
            {"date": key[0], "track": key[1], "race_number": key[2],
             "runner_rows": 0, "pdf_source_urls": set()},
        )
        item["runner_rows"] += 1
        source_url = str(row.get("source_url") or "").strip()
        if source_url:
            item["pdf_source_urls"].add(source_url)

    catalog_keys: dict[tuple[str, str, int], set[str]] = defaultdict(set)
    unresolved_catalog_urls: list[str] = []
    for item in catalog_items:
        url = str(item.get("url") or "").strip()
        parts = _cname_parts(url)
        if not parts or parts[0] not in track_code_mapping:
            if url:
                unresolved_catalog_urls.append(url)
            continue
        code, date, race_number = parts
        key = (date, track_code_mapping[code], race_number)
        catalog_keys[key].add(url)

    skipped_obstacle_set = set(skipped_obstacle_urls or [])
    verified_obstacle_keys = {
        key for row in verified_pdf_obstacle_rows
        if (key := _pdf_race_key(row)) is not None
    }
    missing_races = []
    excluded_obstacle_races = []
    for key, item in pdf_races.items():
        if key in html_race_keys:
            continue
        urls = sorted(catalog_keys.get(key, set()))
        if key in verified_obstacle_keys or (urls and all(url in skipped_obstacle_set for url in urls)):
            excluded_obstacle_races.append({
                "date": item["date"], "track": item["track"],
                "race_number": item["race_number"],
                "runner_rows": item["runner_rows"],
                "status": "excluded_obstacle_race",
                "html_catalog_urls": urls,
                "verification": "official_jra_2026_meeting_program" if key in verified_obstacle_keys else "importer_obstacle_detection",
            })
            continue
        missing_races.append({
            "date": item["date"],
            "track": item["track"],
            "race_number": item["race_number"],
            "runner_rows": item["runner_rows"],
            "status": "catalog_present_not_imported" if urls else "not_in_html_catalog",
            "pdf_source_urls": sorted(item["pdf_source_urls"]),
            "html_catalog_urls": urls,
        })
    missing_races.sort(key=lambda row: (
        row["date"], row["track"], row["race_number"]
    ))

    in_catalog = [
        row for row in missing_races
        if row["status"] == "catalog_present_not_imported"
    ]
    not_in_catalog = [
        row for row in missing_races
        if row["status"] == "not_in_html_catalog"
    ]
    return {
        "scope": "flat_races_only",
        "matching_rule": "exact_date_track_race_number",
        "identity_correction_or_filling": False,
        "pdf_audit_date_corrections_only": dict(VERIFIED_PDF_MEETING_DATES),
        "pdf_runner_rows": len(pdf_records),
        "pdf_race_count": len(pdf_races),
        "html_runner_rows": len(html_records),
        "html_race_count": len(html_race_keys),
        "html_catalog_items": len(catalog_items),
        "html_catalog_race_keys_resolved": sum(len(urls) for urls in catalog_keys.values()),
        "catalog_urls_with_unresolved_track_code": len(unresolved_catalog_urls),
        "pdf_races_present_in_html": sum(
            1 for key in pdf_races if key in html_race_keys
        ),
        "pdf_races_missing_from_html": len(missing_races),
        "pdf_runner_rows_missing_from_html": sum(
            row["runner_rows"] for row in missing_races
        ),
        "pdf_races_excluded_as_obstacles": len(excluded_obstacle_races),
        "pdf_runner_rows_excluded_as_obstacles": sum(
            row["runner_rows"] for row in excluded_obstacle_races
        ),
        "excluded_obstacle_races": excluded_obstacle_races,
        "missing_races_already_in_html_catalog": len(in_catalog),
        "runner_rows_in_catalog_present_not_imported": sum(
            row["runner_rows"] for row in in_catalog
        ),
        "missing_races_absent_from_html_catalog": len(not_in_catalog),
        "runner_rows_absent_from_html_catalog": sum(
            row["runner_rows"] for row in not_in_catalog
        ),
        "track_code_mapping": dict(sorted(track_code_mapping.items())),
        "unresolved_html_catalog_urls": sorted(unresolved_catalog_urls),
        "missing_races": missing_races,
    }


def main() -> None:
    pdf = json.loads(PDF_RESULTS.read_text(encoding="utf-8"))
    html = json.loads(HTML_RESULTS.read_text(encoding="utf-8"))
    catalog = json.loads(HTML_CATALOG.read_text(encoding="utf-8"))
    report = build_coverage_audit(
        pdf.get("records", []),
        html.get("records", []),
        catalog.get("items", []),
        html.get("skipped_obstacle_sources", []),
    )
    OUTPUT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({key: value for key, value in report.items()
                      if key != "missing_races" and key != "track_code_mapping"
                      and key != "unresolved_html_catalog_urls"},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
