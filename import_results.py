"""Import a bounded number of PDFs from data/catalog.json into race_results.json."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from race_analysis import parse_lap_times, summarize_race_pace

from jra_pdf_parser import (
    _complete_ocr_records,
    _track_from_official_pdf_url,
    _year_from_official_pdf_url,
    download_and_extract,
)

PARSER_REVISION = "2026-12-14-1"


def retry_delay_days(error: str) -> int:
    """Avoid repeatedly downloading unsupported or access-denied PDFs."""
    message = str(error or "")
    if "No runner rows recognized" in message:
        return 30
    if "HTTP Error 403" in message:
        return 14
    return 1


def failure_is_retryable(failure: dict[str, Any], *, now: datetime | None = None) -> bool:
    """Retry old parser failures immediately after a revision change; otherwise back off."""
    if failure.get("parser_revision") != PARSER_REVISION:
        return True
    attempted = str(failure.get("last_attempt_utc") or "")
    if not attempted:
        return True
    try:
        last_attempt = datetime.fromisoformat(attempted.replace("Z", "+00:00"))
    except ValueError:
        return True
    if last_attempt.tzinfo is None:
        return True
    current = now or datetime.now(timezone.utc)
    return (current - last_attempt).total_seconds() >= retry_delay_days(
        str(failure.get("error") or "")
    ) * 86400


def stamp_failure_revision(failure: dict[str, Any]) -> dict[str, Any]:
    """Mark existing repeated no-row/403 failures as already observed by this parser."""
    if failure.get("parser_revision"):
        return failure
    message = str(failure.get("error") or "")
    if "No runner rows recognized" in message or "HTTP Error 403" in message:
        failure["parser_revision"] = PARSER_REVISION
    return failure


CATALOG = Path("data/catalog.json")
OUTPUT = Path("data/race_results.json")
HTML_SIDE_CAR = Path("data/jra_html_results.json")


def is_obstacle_race_record(row: dict) -> bool:
    """Identify explicit obstacle-race metadata without inferring from distance or time."""
    surface = str(row.get("surface") or "").strip()
    race_class = str(row.get("race_class") or "").strip()
    race_name = str(row.get("race_name") or "").strip()
    return (
        surface == "障害"
        or "障害" in race_class
        or "障害" in race_name
        or "ジャンプ" in race_name
    )


# Exact source/race pairs confirmed as obstacle races in the corresponding
# JRA official result PDFs. Keep this list narrow: distance alone is never evidence.
CONFIRMED_OBSTACLE_RACES = {
    (
        "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-1kokura7.pdf",
        8,
    ),  # 2026-02-14 Kokura Jump Stakes
    (
        "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-2kokura7.pdf",
        4,
    ),  # 2026-07-18 Soleil Jump Stakes
    (
        "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-4kyoto10.pdf",
        4,
    ),  # 2026-10-31 Kyoto obstacle maiden
    (
        "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-4tokyo9.pdf",
        4,
    ),  # 2026-10-25 Tokyo obstacle maiden
    (
        "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-5kyoto7.pdf",
        4,
    ),  # 2026-11-28 Kyoto obstacle race, confirmed by official HTML coverage audit
    (
        "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-5nakayama1.pdf",
        8,
    ),  # 2026-12-05 Nakayama obstacle race, confirmed by official HTML coverage audit
}


# Exact one-race OCR date correction independently recorded by the official
# PDF/HTML coverage audit. The race number and original OCR date are part of
# the key so no neighboring race or same-day source can inherit this change.
AUDITED_PDF_DATE_CORRECTIONS = {
    (
        "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-1kyoto6.pdf",
        10,
        "2026-01-07",
    ): "2026-01-17",
}


def apply_audited_pdf_date_corrections(records: list[dict]) -> list[dict]:
    """Correct only exact PDF/race/date combinations verified by official audit."""
    corrected = []
    for original in records:
        row = dict(original)
        key = (
            str(row.get("source_url") or "").strip(),
            row.get("race_number"),
            str(row.get("date") or ""),
        )
        corrected_date = AUDITED_PDF_DATE_CORRECTIONS.get(key)
        if corrected_date:
            row["date_original_ocr"] = row.get("date")
            row["date"] = corrected_date
            row["date_correction_source"] = "official_pdf_html_coverage_audit"
        corrected.append(row)
    return corrected


def is_confirmed_obstacle_race_record(row: dict) -> bool:
    """Match a legacy row only to an officially confirmed PDF source/race pair."""
    source = str(row.get("source_url") or "").strip()
    race_number = row.get("race_number")
    return (source, race_number) in CONFIRMED_OBSTACLE_RACES


def filter_flat_race_records(records: list[dict]) -> list[dict]:
    """Keep records unless explicit metadata or an exact official key proves obstacle."""
    return [
        row for row in records
        if not is_obstacle_race_record(row)
        and not is_confirmed_obstacle_race_record(row)
    ]


def _official_pdf_identity_conflicts(row: dict) -> bool:
    """Detect saved OCR identity that contradicts a canonical JRA PDF URL."""
    source = str(row.get("source_url") or "").strip()
    official_year = _year_from_official_pdf_url(source)
    if official_year is not None:
        saved_date = str(row.get("date") or "")
        if not saved_date.startswith(f"{official_year:04d}-"):
            return True
    official_track = _track_from_official_pdf_url(source)
    if official_track is not None and row.get("track") != official_track:
        return True
    return False


def sanitize_existing_records(records: list[dict]) -> list[dict]:
    """Revalidate legacy OCR rows before retaining them in the cumulative dataset."""
    flat_records = filter_flat_race_records(records)
    ordinary = [
        row for row in flat_records
        if row.get("extraction_status") != "ocr_fallback_basic_fields"
    ]
    legacy_ocr = [
        row for row in flat_records
        if row.get("extraction_status") == "ocr_fallback_basic_fields"
    ]
    identity_consistent_ocr = [
        row for row in legacy_ocr if not _official_pdf_identity_conflicts(row)
    ]
    return ordinary + _complete_ocr_records(identity_consistent_ocr)


def rejected_legacy_ocr_sources(records: list[dict]) -> set[str]:
    """Return sources whose saved OCR rows are not all retained by strict validation."""
    legacy_ocr = [
        row for row in records
        if row.get("extraction_status") == "ocr_fallback_basic_fields"
    ]
    original_counts: dict[str, int] = {}
    accepted_counts: dict[str, int] = {}
    for row in legacy_ocr:
        source = str(row.get("source_url") or "").strip()
        if source:
            original_counts[source] = original_counts.get(source, 0) + 1
    identity_consistent_ocr = [
        row for row in legacy_ocr if not _official_pdf_identity_conflicts(row)
    ]
    for row in _complete_ocr_records(identity_consistent_ocr):
        source = str(row.get("source_url") or "").strip()
        if source:
            accepted_counts[source] = accepted_counts.get(source, 0) + 1
    return {
        source for source, count in original_counts.items()
        if accepted_counts.get(source, 0) < count
    }


def legacy_ocr_sources_missing_distance(records: list[dict]) -> set[str]:
    """Requeue OCR sources whose saved rows predate reliable distance extraction."""
    return {
        str(row.get("source_url") or "").strip()
        for row in records
        if row.get("extraction_status") == "ocr_fallback_basic_fields"
        and row.get("distance") is None
        and str(row.get("source_url") or "").strip()
    }


def build_quality_report(records: list[dict]) -> dict:
    """Summarize extraction completeness and race-level consistency warnings."""
    races: dict[tuple, list[dict]] = {}
    for row in records:
        key = (row.get("source_url"), row.get("race_number"), row.get("date"))
        races.setdefault(key, []).append(row)

    warning_races = 0
    duplicate_number_races = 0
    field_size_mismatch_races = 0
    for rows in races.values():
        warnings = {
            warning
            for row in rows
            for warning in (
                row.get("race_validation_warnings")
                if isinstance(row.get("race_validation_warnings"), list)
                else []
            )
            if isinstance(warning, str)
        }
        if warnings:
            warning_races += 1
        if any(warning.startswith("duplicate_horse_number:") for warning in warnings):
            duplicate_number_races += 1
        if any(warning.startswith("declared_field_size_mismatch:") for warning in warnings):
            field_size_mismatch_races += 1

    # Validate race-level lap vectors once per race, not once per runner.
    # A race is usable only when every supplied vector agrees and the number
    # of 200m splits exactly matches the declared distance.
    races_with_lap_data = 0
    races_with_valid_lap_data = 0
    races_with_invalid_lap_data = 0
    races_with_conflicting_lap_data = 0
    races_with_lap_data_missing_distance = 0
    races_with_lap_split_distance_mismatch = 0
    for rows in races.values():
        lap_rows = [
            row for row in rows
            if row.get("race_lap_times") is not None and row.get("race_lap_times") != ""
        ]
        if not lap_rows:
            continue
        races_with_lap_data += 1
        parsed_vectors = [parse_lap_times(row.get("race_lap_times")) for row in lap_rows]
        if any(vector is None for vector in parsed_vectors):
            races_with_invalid_lap_data += 1
            continue
        unique_vectors = {tuple(vector) for vector in parsed_vectors}
        if len(unique_vectors) != 1:
            races_with_conflicting_lap_data += 1
            races_with_invalid_lap_data += 1
            continue
        distances = {
            row.get("distance") for row in rows
            if row.get("distance") is not None and row.get("distance") != ""
        }
        if not distances:
            races_with_lap_data_missing_distance += 1
            continue
        if len(distances) != 1:
            races_with_lap_split_distance_mismatch += 1
            races_with_invalid_lap_data += 1
            continue
        if summarize_race_pace(list(next(iter(unique_vectors))), next(iter(distances))) is None:
            races_with_lap_split_distance_mismatch += 1
            races_with_invalid_lap_data += 1
            continue
        races_with_valid_lap_data += 1

    return {
        "race_count": len(races),
        "races_with_lap_data": races_with_lap_data,
        "races_with_valid_lap_data": races_with_valid_lap_data,
        "races_with_invalid_lap_data": races_with_invalid_lap_data,
        "races_with_conflicting_lap_data": races_with_conflicting_lap_data,
        "races_with_lap_data_missing_distance": races_with_lap_data_missing_distance,
        "races_with_lap_split_distance_mismatch": races_with_lap_split_distance_mismatch,
        "races_missing_lap_data": len(races) - races_with_lap_data,
        "records_with_race_lap_times": sum(
            1 for row in records if row.get("race_lap_times") is not None and row.get("race_lap_times") != ""
        ),
        "records_missing_race_lap_times": sum(
            1 for row in records if row.get("race_lap_times") is None or row.get("race_lap_times") == ""
        ),
        "records_missing_race_class": sum(1 for row in records if not str(row.get("race_class") or "").strip()),
        "records_missing_corner_positions": sum(1 for row in records if not row.get("corner_positions")),
        "warning_race_count": warning_races,
        "duplicate_number_race_count": duplicate_number_races,
        "field_size_mismatch_race_count": field_size_mismatch_races,
        "records_missing_date": sum(1 for row in records if not row.get("date")),
        "records_missing_track": sum(1 for row in records if not row.get("track")),
        "records_missing_distance": sum(1 for row in records if row.get("distance") is None),
        "records_missing_going": sum(1 for row in records if not row.get("going")),
        "records_missing_finish_time": sum(1 for row in records if row.get("finish_time_seconds") is None),
        "records_with_invalid_finish_time": sum(
            1 for row in records
            if isinstance(row.get("runner_validation_warnings"), list)
            and "invalid_finish_time_seconds" in row["runner_validation_warnings"]
        ),
        "records_with_individual_last3f": sum(
            1 for row in records if row.get("individual_last3f") is not None
        ),
        "records_missing_individual_last3f": sum(
            1 for row in records if row.get("individual_last3f") is None
        ),
        "records_with_horse_registration_number": sum(
            1 for row in records if str(row.get("horse_registration_number") or "").strip()
        ),
        "records_missing_horse_registration_number": sum(
            1 for row in records if not str(row.get("horse_registration_number") or "").strip()
        ),
    }



def enrich_pdf_records_from_html(
    pdf_records: list[dict], html_records: list[dict]
) -> tuple[list[dict], dict]:
    """Enrich PDF rows only from one exact official HTML runner match."""
    def race_runner_key(row: dict) -> tuple:
        return (row.get("date"), row.get("track"), row.get("race_number"), row.get("horse_number"))

    def normalized_name(value: Any) -> str:
        return "".join(str(value or "").split())

    indexed: dict[tuple, list[dict]] = {}
    class_candidates: dict[tuple, set[str]] = {}
    class_source_urls: dict[tuple, set[str]] = {}
    for source_row in html_records:
        key = race_runner_key(source_row)
        if all(value is not None and value != "" for value in key):
            indexed.setdefault(key, []).append(source_row)
        race_key = key[:3]
        race_class = str(source_row.get("race_class") or "").strip()
        if all(value is not None and value != "" for value in race_key) and race_class:
            class_candidates.setdefault(race_key, set()).add(race_class)
            source_url = str(source_row.get("source_url") or "").strip()
            if source_url:
                class_source_urls.setdefault(race_key, set()).add(source_url)

    unique_race_classes = {
        key: next(iter(values))
        for key, values in class_candidates.items()
        if len(values) == 1
    }
    ambiguous_race_class_keys = {
        key for key, values in class_candidates.items() if len(values) > 1
    }

    fields = (
        "surface", "distance", "going", "race_last3f",
        "race_last4f", "race_lap_times", "individual_last3f",
        "corner_positions", "corner_3", "corner_4", "horse_profile_id",
        "jockey", "weight_carried", "body_weight", "body_weight_change",
        "trainer", "popularity", "blinkers", "field_size",
    )
    enriched = conflicts = unmatched = 0
    exact_runner_matches = name_conflicts = ambiguous_runner_keys = 0
    runner_keys_without_candidate = missing_runner_identity_keys = 0
    race_class_filled = race_class_conflicts = ambiguous_race_class_rows = 0
    output = []
    for original in pdf_records:
        row = dict(original)
        race_key = race_runner_key(row)[:3]
        if all(value is not None and value != "" for value in race_key):
            verified_class = unique_race_classes.get(race_key)
            current_class = str(row.get("race_class") or "").strip()
            if verified_class and not current_class:
                row["race_class"] = verified_class
                row["race_class_source"] = "exact_official_html_race_key"
                row["race_class_source_urls"] = sorted(class_source_urls.get(race_key, set()))
                race_class_filled += 1
            elif verified_class and current_class and current_class != verified_class:
                row["html_race_class_conflicts"] = sorted(
                    set(row.get("html_race_class_conflicts", [])) | {verified_class}
                )
                race_class_conflicts += 1
            elif race_key in ambiguous_race_class_keys and not current_class:
                ambiguous_race_class_rows += 1

        runner_key = race_runner_key(row)
        if not all(value is not None and value != "" for value in runner_key):
            missing_runner_identity_keys += 1
            unmatched += 1
            output.append(row)
            continue
        candidates = indexed.get(runner_key, [])
        if not candidates:
            runner_keys_without_candidate += 1
            unmatched += 1
            output.append(row)
            continue
        if len(candidates) != 1:
            ambiguous_runner_keys += 1
            unmatched += 1
            output.append(row)
            continue
        source = candidates[0]
        official_name = normalized_name(source.get("horse_name"))
        if not official_name:
            missing_runner_identity_keys += 1
            unmatched += 1
            output.append(row)
            continue
        current_name = normalized_name(row.get("horse_name"))
        name_corrected = bool(current_name and current_name != official_name)
        if name_corrected:
            row["horse_name"] = source.get("horse_name")
            row["horse_name_original_ocr"] = row.get("horse_name_original_ocr") or current_name
            name_conflicts += 1
        elif not current_name:
            row["horse_name"] = source.get("horse_name")
            name_corrected = True
        exact_runner_matches += 1
        changed_fields = ["horse_name"] if name_corrected else []
        conflict_fields = []
        for field in fields:
            incoming = source.get(field)
            if incoming is None or incoming == "" or incoming == []:
                continue
            current = row.get(field)
            if current is None or current == "" or current == []:
                row[field] = incoming
                changed_fields.append(field)
            elif current != incoming:
                conflict_fields.append(field)
        if changed_fields:
            urls = row.get("html_enrichment_source_urls", [])
            if not isinstance(urls, list):
                urls = []
            source_url = str(source.get("source_url") or "").strip()
            if source_url and source_url not in urls:
                urls.append(source_url)
            row["html_enrichment_source_urls"] = urls
            row["html_enriched_fields"] = sorted(
                set(row.get("html_enriched_fields", [])) | set(changed_fields)
            )
            enriched += 1
        if conflict_fields:
            row["html_enrichment_conflicts"] = sorted(
                set(row.get("html_enrichment_conflicts", [])) | set(conflict_fields)
            )
            conflicts += 1
        output.append(row)
    return output, {
        "html_runner_rows": len(html_records),
        "pdf_rows_exact_runner_identity_matches": exact_runner_matches,
        "pdf_rows_matched_and_enriched": enriched,
        "pdf_rows_unmatched": unmatched,
        "pdf_rows_without_html_runner_candidate": runner_keys_without_candidate,
        "pdf_rows_with_horse_name_conflict": name_conflicts,
        "pdf_rows_with_horse_name_corrected_from_exact_official_html": sum(
            1 for row in output
            if row.get("horse_name_original_ocr")
            and row.get("horse_name") != row.get("horse_name_original_ocr")
        ),
        "pdf_rows_with_ambiguous_html_runner_key": ambiguous_runner_keys,
        "pdf_rows_missing_runner_identity_key": missing_runner_identity_keys,
        "pdf_rows_with_conflicts": conflicts,
        "pdf_rows_with_race_class_filled_by_exact_race_key": race_class_filled,
        "pdf_rows_with_race_class_conflicts": race_class_conflicts,
        "pdf_rows_with_ambiguous_race_class": ambiguous_race_class_rows,
        "ambiguous_official_html_race_class_key_count": len(ambiguous_race_class_keys),
    }


def load_official_html_records(path: Path = HTML_SIDE_CAR) -> list[dict]:
    """Load the separate official HTML sidecar when available."""
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    records = payload.get("records", [])
    return records if isinstance(records, list) else []


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=1,
                        help="maximum PDFs to process in this run (default: 1)")
    args = parser.parse_args()
    if args.limit < 1:
        raise SystemExit("--limit must be at least 1")

    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    old = json.loads(OUTPUT.read_text(encoding="utf-8")) if OUTPUT.exists() else {"records": []}
    saved_records = old.get("records", [])
    records = sanitize_existing_records(saved_records)
    processed = set(old.get("processed_sources", []))
    retained_sources = {
        str(row.get("source_url") or "").strip()
        for row in records
        if str(row.get("source_url") or "").strip()
    }
    # A source is complete only while at least one of its validated rows remains.
    # Requeue rejected OCR sources even when some rows from that PDF survived.
    processed.intersection_update(retained_sources)
    processed.difference_update(rejected_legacy_ocr_sources(saved_records))
    # Older OCR imports may have passed runner validation while losing race distance.
    # Requeue those official PDFs so current parser fixes can replace the saved rows.
    distance_reimport_sources = legacy_ocr_sources_missing_distance(saved_records)
    processed.difference_update(distance_reimport_sources)
    failures_by_url = {
        item["url"]: stamp_failure_revision(dict(item))
        for item in old.get("import_failures", [])
        if isinstance(item, dict) and item.get("url")
    }
    attempted = 0

    # Do not let one persistently broken early catalog entry block every later PDF.
    # Process never-attempted sources first, then retry failures oldest-first.
    catalog_items = [
        item for item in catalog.get("items", [])
        if item.get("url") and item.get("url") not in processed
        and (
            item.get("url") not in failures_by_url
            or failure_is_retryable(failures_by_url[item["url"]])
        )
    ]
    # Repair already-imported OCR sources missing distance before expanding coverage.
    # This keeps the single-PDF run limit focused on the most important known data gaps.
    catalog_items.sort(key=lambda item: (
        item["url"] not in distance_reimport_sources,
        item["url"] in failures_by_url,
        failures_by_url.get(item["url"], {}).get("last_attempt_utc", ""),
    ))

    for item in catalog_items:
        url = item.get("url")
        if attempted >= args.limit:
            break
        attempted += 1
        try:
            extracted = download_and_extract(url)
            if not extracted:
                message = "No runner rows recognized; source remains eligible for retry"
                previous = failures_by_url.get(url, {})
                failures_by_url[url] = {
                    "url": url,
                    "attempts": previous.get("attempts", 0) + 1,
                    "last_attempt_utc": datetime.now(timezone.utc).isoformat(),
                    "error": message,
                    "parser_revision": PARSER_REVISION,
                }
                print(f"WARNING: {message}: {url}")
                continue
            flat_extracted = filter_flat_race_records(extracted)
            if not flat_extracted:
                processed.add(url)
                failures_by_url.pop(url, None)
                print(f"Skipped obstacle-only PDF source: {url}")
                continue
            records.extend(flat_extracted)
            processed.add(url)
            failures_by_url.pop(url, None)
            print(f"Imported {len(extracted)} runner rows from {url}")
        except Exception as exc:
            previous = failures_by_url.get(url, {})
            failures_by_url[url] = {
                "url": url,
                "attempts": previous.get("attempts", 0) + 1,
                "last_attempt_utc": datetime.now(timezone.utc).isoformat(),
                "error": f"{type(exc).__name__}: {exc}",
                "parser_revision": PARSER_REVISION,
            }
            print(f"ERROR: {url}: {exc}")

    # Stable deduplication protects against repeated imports.
    unique = {}
    for row in records:
        key = (row.get("source_url"), row.get("race_number"), row.get("horse_number"))
        unique[key] = row

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    html_records = load_official_html_records()
    records_for_enrichment = apply_audited_pdf_date_corrections(list(unique.values()))
    enriched_records, html_enrichment_report = enrich_pdf_records_from_html(
        records_for_enrichment, html_records
    )
    quality_report = build_quality_report(enriched_records)
    OUTPUT.write_text(json.dumps({
        "source": "JRA official result PDFs listed in data/catalog.json",
        "html_enrichment_report": html_enrichment_report,
        "processed_sources": sorted(processed),
        "import_failures": sorted(failures_by_url.values(), key=lambda item: item["url"]),
        "last_import_attempted": attempted,
        "record_count": len(unique),
        "quality_report": quality_report,
        "records": enriched_records,
        "notes": [
            "finish is based on the order of recognized official result rows",
            "race_last3f is the race-level closing 3F, not an individual horse figure",
            "individual_last3f is intentionally null unless a source provides it"
        ]
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
