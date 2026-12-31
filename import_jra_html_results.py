"""Import JRA official HTML results into a separate, non-merging sidecar."""
from __future__ import annotations
import argparse
from datetime import datetime, timedelta, timezone
import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from jra_html_parser import fetch_result_html, is_obstacle_result_page, parse_result_html
from horse_name_ocr_audit import build_horse_name_ocr_audit

CATALOG = Path("data/jra_html_catalog.json")
OUTPUT = Path("data/jra_html_results.json")
PDF_INPUT = Path("data/race_results.json")
COMPARISON_OUTPUT = Path("data/jra_html_pdf_comparison.json")
AUDIT_INPUT = Path("data/pdf_html_coverage_audit.json")

# Exact official JRA URLs independently confirmed reachable by the read-only
# host-alias probe on 2026-12-27. Retry these despite an older 403 cooldown;
# every fetched table still passes the normal complete-field validation.
# Exact official JRA URLs independently confirmed by the read-only host-alias probe
# on 2026-12-29. The 44 audited class-gap URLs were all matched on www.jra.go.jp;
# every fetched table still passes the normal complete-field validation.
LIVE_VERIFIED_RETRY_URLS = {
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1005202602020920260426%2F56",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1005202602021120260426%2F00",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1005202604090220261025%2F59",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1005202604090420261025%2FC3",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1005202605040420261115%2FD6",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1005202605040520261115%2F8B",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1005202605040920261115%2F5F",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1005202605041020261115%2F54",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1005202605041120261115%2F09",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1005202605071020261128%2F3E",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1005202605080520261129%2FA5",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1005202605080620261129%2F5A",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1005202605080920261129%2F79",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1005202605081120261129%2F23",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1005202605081220261129%2FD8",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1005202605091020261130%2F96",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1006202605010920261205%2F71",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1006202605020520261206%2FCD",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1006202605020620261206%2F82",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1006202605020920261206%2FA1",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1006202605021020261206%2F96",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1006202605021120261206%2F4B",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1007202601060820260329%2F8C",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1007202604010920261205%2F8A",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605040420261115%2FB4",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605040520261115%2F69",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605040920261115%2F3D",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605041020261115%2F32",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605041120261115%2FE7",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605041220261115%2F9C",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605060420261122%2FBD",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605060520261122%2F72",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605060920261122%2F46",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605061020261122%2F3B",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605061120261122%2FF0",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605061220261122%2FA5",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605071020261128%2F1C",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605080320261129%2F19",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605080620261129%2F38",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605080920261129%2F57",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605081020261129%2F4C",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605081120261129%2F01",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605081220261129%2FB6",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1009202605010820261205%2F9A",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1009202605020520261206%2FAB",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1009202605020620261206%2F60",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1009202605021020261206%2F74",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1009202605021120261206%2F29",
        "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1010202602021020260628%2F72",
}

# One-time repair target: this official app.jra.jp race had missed blinker icons.
PARSER_REFRESH_RACE_KEYS = {("2026-10-25", "京都", 8)}
PARSER_LAST3F_REFRESH_RACE_KEYS = {
    ("2026-11-08", "福島", 8),
    ("2026-08-22", "札幌", 6),
}

# One-time re-import after compact-row parsing was corrected. Existing source
# records are retained unless the refreshed official page passes validation.
PARSER_REFRESH_SOURCE_URLS = {
    "https://app.jra.jp/JRADB/accessS.html?CNAME=sw01sde1008202604090820261025%2F02",
}


def _canonical_url(url: str) -> str:
    """Remove fragments because JRA section anchors are not distinct result pages."""
    parsed = urlsplit(url)
    query = urlencode(parse_qsl(parsed.query, keep_blank_values=True))
    return urlunsplit(parsed._replace(query=query, fragment=""))


def _is_permanent_jra_parameter_error(error: Any) -> bool:
    """Recognize an explicit JRA parameter-error page; do not retry it every run."""
    message = str(error or "")
    return "title='パラメータエラー JRA'" in message or "title='パラメータエラー" in message


def _is_recent_http_403_failure(
    failure: dict[str, Any], *, now: datetime | None = None,
    cooldown_days: int = 30,
) -> bool:
    """Avoid repeatedly requesting JRA pages that recently returned HTTP 403."""
    if "HTTP Error 403" not in str(failure.get("error") or ""):
        return False
    attempted_text = failure.get("last_attempt_utc")
    if not attempted_text:
        return False
    try:
        attempted = datetime.fromisoformat(str(attempted_text))
    except (TypeError, ValueError):
        return False
    if attempted.tzinfo is None:
        attempted = attempted.replace(tzinfo=timezone.utc)
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    age = current - attempted.astimezone(timezone.utc)
    return timedelta(0) <= age < timedelta(days=cooldown_days)


def _should_skip_recent_403(url: str, failure: dict[str, Any]) -> bool:
    """Skip recent 403s except exact URLs independently confirmed live by probe."""
    return _canonical_url(url) not in LIVE_VERIFIED_RETRY_URLS and _is_recent_http_403_failure(failure)


def _race_key(row: dict[str, Any]) -> tuple:
    return row.get("date"), row.get("track"), row.get("race_number")


def is_obstacle_race(rows: list[dict[str, Any]]) -> bool:
    """Exclude obstacle races from the flat-racing analysis dataset."""
    return any(
        str(row.get("surface") or "") == "障害"
        or "障害" in str(row.get("race_class") or "")
        for row in rows
    )


def prioritize_catalog_items(
    items: list[dict[str, Any]],
    priority_race_keys: set[tuple[str, str, int]] | None = None,
    priority_urls: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Prioritize exact audited source URLs and race keys, then newest official dates."""
    priority_race_keys = priority_race_keys or set()
    priority_urls = {_canonical_url(url) for url in (priority_urls or set())}

    def catalog_race_key(item: dict[str, Any]) -> tuple[str, str, int] | None:
        # Only explicit date/venue/R labels are eligible for gap prioritization.
        label = str(item.get("label") or "")
        match = re.search(
            r"(20\d{2}-\d{2}-\d{2})\s+"
            r"(札幌|函館|福島|新潟|東京|中山|中京|京都|阪神|小倉)\s+"
            r"(\d{1,2})R(?:\s|（|\(|$)",
            label,
        )
        if not match:
            return None
        return match.group(1), match.group(2), int(match.group(3))

    def date_key(item: dict[str, Any]) -> str:
        # Prefer the actual race date embedded in JRA CNAME over seed labels.
        query = dict(parse_qsl(urlsplit(str(item.get("url") or "")).query))
        cname = query.get("CNAME", "")
        url_dates = re.findall(r"(20\d{6})(?=/|$)", cname)
        if url_dates:
            return url_dates[-1]
        label = str(item.get("label") or "")
        match = re.search(r"(20\d{2})[-/]?(\d{2})[-/]?(\d{2})", label)
        return "".join(match.groups()) if match else ""

    newest_first = sorted(items, key=date_key, reverse=True)
    return sorted(
        newest_first,
        key=lambda item: (
            0 if _canonical_url(str(item.get("url") or "")) in priority_urls else
            1 if catalog_race_key(item) in priority_race_keys else 2
        ),
    )

def apply_verified_catalog_class(item: dict[str, Any], rows: list[dict[str, Any]]) -> bool:
    """Fill a missing class from an exact race label with recorded provenance.

    The date, venue, and race number must agree with every parsed runner row.
    External evidence is accepted only from HTTPS netkeiba URLs and is stored
    on each updated row. Existing parser values are never overwritten.
    """
    label = str(item.get("label") or "")
    match = re.search(
        r"(?P<date>20\d{2}-\d{2}-\d{2})\s+"
        r"(?P<track>札幌|函館|福島|新潟|東京|中山|中京|京都|阪神|小倉)\s+"
        r"(?P<race>\d{1,2})R\s*[（(](?P<class>(?:(?:2歳|3歳|4歳|3歳以上|4歳以上)\s*)?(?:新馬|未勝利|1勝クラス|2勝クラス|3勝クラス|オープン))",
        label,
    )
    if not match or not rows:
        return False
    expected = (
        match.group("date"), match.group("track"), int(match.group("race"))
    )
    if any(_race_key(row) != expected for row in rows):
        return False
    race_class = match.group("class").strip()
    if not re.fullmatch(r"(?:2歳|3歳|4歳|3歳以上|4歳以上)\s*(?:新馬|未勝利|1勝クラス|2勝クラス|3勝クラス|オープン)", race_class):
        return False
    if any(row.get("race_class") not in (None, "", race_class) for row in rows):
        return False

    evidence_url = str(item.get("class_source_url") or "").strip()
    evidence_name = str(item.get("class_source_name") or "").strip()
    if evidence_url:
        parsed = urlsplit(evidence_url)
        host = (parsed.hostname or "").lower()
        if (
            parsed.scheme != "https"
            or not (host == "netkeiba.com" or host.endswith(".netkeiba.com"))
            or evidence_name != "netkeiba"
        ):
            return False
        source_kind = "verified_external_source"
    else:
        source_kind = "verified_catalog_label"

    for row in rows:
        if row.get("race_class") in (None, ""):
            row["race_class"] = race_class
            row["race_class_source"] = source_kind
            if evidence_url:
                row["race_class_source_url"] = evidence_url
                row["race_class_source_name"] = evidence_name
    return True


def apply_catalog_classes_to_existing_records(
    catalog_items: list[dict[str, Any]], records: list[dict[str, Any]]
) -> int:
    """Backfill missing class labels on retained rows using exact catalog identity."""
    items_by_url = {
        _canonical_url(str(item.get("url"))): item
        for item in catalog_items
        if item.get("url")
    }
    rows_by_url: dict[str, list[dict[str, Any]]] = {}
    for row in records:
        source = row.get("source_url")
        if source:
            rows_by_url.setdefault(_canonical_url(str(source)), []).append(row)

    updated = 0
    for source, rows in rows_by_url.items():
        item = items_by_url.get(source)
        if item and apply_verified_catalog_class(item, rows):
            updated += sum(
                1 for row in rows
                if row.get("race_class_source") in {"verified_catalog_label", "verified_external_source"}
            )
    return updated


def _runner_key(row: dict[str, Any]) -> tuple:
    return (*_race_key(row), row.get("horse_number"))


def deduplicate_runner_rows(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collapse cross-source copies only when runner facts agree exactly.

    Keep every contributing source URL. Missing metadata may be enriched by a
    second official source, but conflicting non-empty values fail closed.
    """
    unique: dict[tuple, dict[str, Any]] = {}
    for row in records:
        key = (*_race_key(row), row.get("horse_number"))
        existing = unique.get(key)
        if existing is None:
            copied = dict(row)
            sources = set(row.get("source_urls", []))
            if row.get("source_url"):
                sources.add(row["source_url"])
            copied["source_urls"] = sorted(sources)
            unique[key] = copied
            continue
        if existing.get("horse_name") != row.get("horse_name"):
            raise ValueError(f"Cross-source horse-name conflict for runner {key}")
        for field, value in row.items():
            if field in {"source_url", "source_urls", "race_class_conflicts"} or value in (None, ""):
                continue
            current = existing.get(field)
            if field == "horse_profile_id":
                # A conflicting profile identifier must never be selected for
                # downstream horse matching. Quarantine only this optional
                # identifier while retaining the independently validated result.
                conflicts = existing.get("horse_profile_id_conflicts")
                candidate = {"value": value, "source_url": row.get("source_url")}
                if conflicts:
                    if candidate not in conflicts:
                        conflicts.append(candidate)
                    existing[field] = None
                elif current in (None, ""):
                    existing[field] = value
                elif current != value:
                    existing["horse_profile_id_conflicts"] = [
                        {"value": current, "source_url": existing.get("source_url")},
                        candidate,
                    ]
                    existing[field] = None
                continue
            if field == "trainer":
                # Conflicting trainer metadata is quarantined with provenance;
                # it must not discard otherwise validated runner results.
                conflicts = existing.get("trainer_conflicts")
                candidate = {"value": value, "source_url": row.get("source_url")}
                if conflicts:
                    if candidate not in conflicts:
                        conflicts.append(candidate)
                    existing["trainer"] = None
                elif current in (None, ""):
                    existing[field] = value
                elif current != value:
                    existing["trainer_conflicts"] = [
                        {"value": current, "source_url": existing.get("source_url")},
                        candidate,
                    ]
                    existing["trainer"] = None
                continue
            if field == "race_class":
                # A class disagreement is local metadata ambiguity, not a reason
                # to discard every otherwise valid page in the import batch.
                # Quarantine the class value and retain both official provenances.
                if existing.get("race_class_conflicts"):
                    conflicts = existing["race_class_conflicts"]
                    candidate = {"value": value, "source_url": row.get("source_url")}
                    if candidate not in conflicts:
                        conflicts.append(candidate)
                    existing["race_class"] = None
                    existing.pop("race_class_source", None)
                elif current in (None, ""):
                    existing[field] = value
                elif current != value:
                    existing["race_class_conflicts"] = [
                        {"value": current, "source_url": existing.get("source_url")},
                        {"value": value, "source_url": row.get("source_url")},
                    ]
                    existing[field] = None
                    existing.pop("race_class_source", None)
                continue
            if current in (None, ""):
                existing[field] = value
            elif current != value:
                raise ValueError(f"Cross-source {field} conflict for runner {key}")
        sources = set(existing.get("source_urls", []))
        sources.update(row.get("source_urls", []))
        if row.get("source_url"):
            sources.add(row["source_url"])
        existing["source_urls"] = sorted(sources)
    return list(unique.values())


def validate_complete_races(records: list[dict]) -> tuple[list[dict], list[dict]]:
    """Accept only complete, warning-free race tables."""
    groups: dict[tuple, list[dict]] = {}
    for row in records:
        groups.setdefault(_race_key(row), []).append(row)
    accepted, rejected = [], []
    for key, rows in groups.items():
        numbers = [row.get("horse_number") for row in rows]
        warnings = [
            warning for row in rows
            for warning in (row.get("race_validation_warnings")
                            if isinstance(row.get("race_validation_warnings"), list) else [])
            if isinstance(warning, str)
        ]
        # A placed runner must have a plausible, independently parsed time.
        # Non-finish statuses may legitimately have no finish time.
        invalid_times = any(
            row.get("finish") is not None
            and (
                row.get("finish_time") is None
                or row.get("finish_time_seconds") is None
                or row.get("finish_time_seconds") > 15 * 60
            )
            for row in rows
        )
        valid = (
            all(value not in (None, "") for value in key)
            and all(bool(str(row.get("horse_name") or "").strip()) for row in rows)
            and all(isinstance(n, int) and 1 <= n <= 18 for n in numbers)
            and len(numbers) == len(set(numbers))
            and all(row.get("field_size") == len(rows) for row in rows)
            and not warnings
            and not invalid_times
        )
        if valid:
            accepted.extend(rows)
        else:
            rejected.append({
                "date": key[0], "track": key[1], "race_number": key[2],
                "runner_rows": len(rows), "reason": "incomplete_or_ambiguous_official_table",
                "warnings": sorted(set(warnings)),
            })
    return accepted, rejected


def _comparison_values_equal(left: Any, right: Any) -> bool:
    """Compare source values conservatively, allowing only sub-tenth float noise."""
    if isinstance(left, (int, float)) and not isinstance(left, bool) and isinstance(right, (int, float)) and not isinstance(right, bool):
        return abs(float(left) - float(right)) <= 0.05
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(
            _comparison_values_equal(a, b) for a, b in zip(left, right)
        )
    return left == right


def compare_sources(html_records: list[dict], pdf_records: list[dict]) -> dict:
    """Exact identity comparison plus field-by-field discrepancies; never infer or merge."""
    pdf_index: dict[tuple, list[dict]] = {}
    for row in pdf_records:
        key = _runner_key(row)
        if all(value not in (None, "") for value in key):
            pdf_index.setdefault(key, []).append(row)
    matched, conflicts, html_only, field_conflicts = [], [], [], []
    html_keys = set()

    # Distinguish source-catalog coverage from runner identity matching.
    # No runner matches may simply mean the catalogs cover different races.
    def race_key(row: dict[str, Any]) -> tuple:
        return row.get("date"), row.get("track"), row.get("race_number")

    def race_summary(keys: set[tuple]) -> list[dict[str, Any]]:
        return [
            {"date": key[0], "track": key[1], "race_number": key[2]}
            for key in sorted(keys, key=lambda value: tuple(
                "" if item is None else str(item) for item in value
            ))
        ]

    html_races = {race_key(row) for row in html_records
                  if all(value not in (None, "") for value in race_key(row))}
    pdf_races = {race_key(row) for row in pdf_records
                 if all(value not in (None, "") for value in race_key(row))}
    shared_races = html_races & pdf_races
    html_only_races = html_races - pdf_races
    pdf_only_races = pdf_races - html_races

    fields = (
        "frame", "finish", "finish_time_seconds", "individual_last3f",
        "corner_positions", "popularity", "race_last3f", "race_last4f",
        "race_lap_times",
    )
    compared_field_count = 0
    missing_field_pair_count = 0
    for row in html_records:
        key = _runner_key(row)
        html_keys.add(key)
        base = {"date": row.get("date"), "track": row.get("track"),
                "race_number": row.get("race_number"), "horse_number": row.get("horse_number")}
        if not all(value not in (None, "") for value in key):
            html_only.append({**base, "reason": "incomplete_html_identity"})
            continue
        candidates = pdf_index.get(key, [])
        if len(candidates) != 1:
            html_only.append({**base, "reason": "no_exact_pdf_match" if not candidates else "ambiguous_pdf_match"})
            continue
        pdf_row = candidates[0]
        item = {**base, "html_horse_name": row.get("horse_name"),
                "pdf_horse_name": pdf_row.get("horse_name")}
        if row.get("horse_name") != pdf_row.get("horse_name"):
            conflicts.append({**item, "reason": "horse_name_mismatch"})
            continue
        matched.append(item)
        for field in fields:
            html_value, pdf_value = row.get(field), pdf_row.get(field)
            if html_value is None or pdf_value is None or html_value == "" or pdf_value == "":
                missing_field_pair_count += 1
                continue
            compared_field_count += 1
            if not _comparison_values_equal(html_value, pdf_value):
                field_conflicts.append({
                    **base, "field": field,
                    "html_value": html_value, "pdf_value": pdf_value,
                })
    pdf_only = [
        {"date": row.get("date"), "track": row.get("track"),
         "race_number": row.get("race_number"), "horse_number": row.get("horse_number")}
        for key, rows in pdf_index.items() if key not in html_keys for row in rows
    ]
    return {
        "matching_policy": "exact date + track + race_number + horse_number + horse_name",
        "html_race_count": len(html_races),
        "pdf_race_count": len(pdf_races),
        "shared_race_count": len(shared_races),
        "html_races": race_summary(html_races),
        "pdf_races": race_summary(pdf_races),
        "shared_races": race_summary(shared_races),
        "html_only_race_count": len(html_only_races),
        "html_only_races": race_summary(html_only_races),
        "pdf_only_race_count": len(pdf_only_races),
        "pdf_only_races": race_summary(pdf_only_races),
        "matched_count": len(matched), "conflict_count": len(conflicts),
        "field_conflict_count": len(field_conflicts),
        "compared_field_count": compared_field_count,
        "missing_field_pair_count": missing_field_pair_count,
        "html_only_count": len(html_only), "pdf_only_count": len(pdf_only),
        "matched": matched, "conflicts": conflicts,
        "field_conflicts": field_conflicts,
        "html_only": html_only, "pdf_only": pdf_only,
        "automatic_merge_performed": False,
    }



def refresh_missing_class_rows(
    records: list[dict[str, Any]], *, limit: int = 60,
    fetch_html=fetch_result_html,
    previous_failures: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Refresh missing race classes only from an exact, complete official page.

    Every runner must match by race key, horse number, and horse name; the
    refreshed page must provide one consistent non-empty class for the race.
    """
    by_source: dict[str, list[dict[str, Any]]] = {}
    for row in records:
        source = row.get("source_url")
        if source and row.get("race_class") in (None, ""):
            by_source.setdefault(_canonical_url(str(source)), []).append(row)

    updated_rows = 0
    updated_races = 0
    attempted = 0
    previous_by_source = {
        _canonical_url(str(item.get("source_url"))): item
        for item in (previous_failures or [])
        if isinstance(item, dict) and item.get("source_url")
    }
    failures: list[dict[str, Any]] = []
    skipped_recent_403 = 0
    for source, current_rows in sorted(by_source.items()):
        old_failure = previous_by_source.get(source)
        if old_failure and "HTTP Error 403" in str(old_failure.get("error") or ""):
            # Migrate the first run's pre-cooldown diagnostics without issuing
            # another request immediately after the known blocked attempt.
            if not old_failure.get("last_attempt_utc"):
                old_failure = {
                    **old_failure,
                    "last_attempt_utc": datetime.now(timezone.utc).isoformat(),
                }
            if (
                _is_recent_http_403_failure(old_failure)
                and source not in LIVE_VERIFIED_RETRY_URLS
            ):
                failures.append(old_failure)
                skipped_recent_403 += 1
                continue
        if attempted >= limit:
            continue
        attempted += 1
        try:
            html = fetch_html(source)
            if is_obstacle_result_page(html):
                continue
            fresh_rows = parse_result_html(html, source_url=source)
            if not fresh_rows or is_obstacle_race(fresh_rows):
                continue
            accepted, rejected = validate_complete_races(fresh_rows)
            if rejected or len(accepted) != len(fresh_rows):
                continue
            expected_race = _race_key(current_rows[0])
            if any(_race_key(row) != expected_race for row in current_rows + fresh_rows):
                continue
            current_by_number = {row.get("horse_number"): row.get("horse_name")
                                 for row in current_rows}
            fresh_by_number = {row.get("horse_number"): row.get("horse_name")
                               for row in fresh_rows}
            if (len(current_by_number) != len(current_rows)
                    or current_by_number != fresh_by_number):
                continue
            classes = {str(row.get("race_class") or "").strip()
                       for row in fresh_rows}
            if len(classes) != 1 or not next(iter(classes)):
                continue
            verified_class = next(iter(classes))
            if any(row.get("race_class") not in (None, "", verified_class)
                   for row in current_rows):
                continue
            changed = 0
            for row in current_rows:
                if row.get("race_class") in (None, ""):
                    row["race_class"] = verified_class
                    row["race_class_source"] = "verified_refetched_official_page"
                    changed += 1
            if changed:
                updated_rows += changed
                updated_races += 1
        except Exception as exc:
            failures.append({
                "source_url": source,
                "error": f"{type(exc).__name__}: {exc}",
                "last_attempt_utc": datetime.now(timezone.utc).isoformat(),
            })
    return {
        "attempted": attempted,
        "skipped_recent_403": skipped_recent_403,
        "updated_races": updated_races,
        "updated_rows": updated_rows,
        "remaining_sources": max(0, len(by_source) - attempted - skipped_recent_403),
        "failures": failures,
    }


def refresh_malformed_compact_runner_sources(
    records: list[dict[str, Any]], *, limit: int = 1,
    fetch_html=fetch_result_html,
    previous_failures: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Reparse only retained sources whose runner names still contain compact fields.

    Recent HTTP 403 failures are held for 30 days; other failures for one day.
    A refreshed source replaces old rows only when the official page is complete,
    the race identity and exact horse-number set are unchanged, and each newly
    parsed official horse name is an exact prefix of its retained compact name.
    """
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in records:
        source = row.get("source_url")
        if source:
            grouped.setdefault(_canonical_url(str(source)), []).append(row)

    malformed = {
        source: rows for source, rows in grouped.items()
        if (
            any(
                re.search(r"\d+番人気|\d{3}kg|\d{1,2}:\d{2}", str(row.get("horse_name") or ""))
                for row in rows
            )
            or (
                source.startswith("https://app.jra.jp/")
                and {_race_key(row) for row in rows} & PARSER_REFRESH_RACE_KEYS
                and not any(row.get("blinkers") is True for row in rows)
            )
            or (
                {_race_key(row) for row in rows} & PARSER_LAST3F_REFRESH_RACE_KEYS
                and any(row.get("individual_last3f") is None for row in rows)
            )
        )
    }
    previous_by_source = {
        _canonical_url(str(item.get("source_url"))): item
        for item in (previous_failures or [])
        if isinstance(item, dict) and item.get("source_url")
    }
    attempted = 0
    refreshed_sources = 0
    refreshed_rows = 0
    skipped_cooldown = 0
    failures: list[dict[str, Any]] = []

    for source, old_rows in sorted(malformed.items()):
        old_failure = previous_by_source.get(source)
        if old_failure:
            last_text = old_failure.get("last_attempt_utc")
            try:
                last_attempt = datetime.fromisoformat(str(last_text))
                if last_attempt.tzinfo is None:
                    last_attempt = last_attempt.replace(tzinfo=timezone.utc)
                age = datetime.now(timezone.utc) - last_attempt.astimezone(timezone.utc)
                cooldown = timedelta(days=30) if "HTTP Error 403" in str(old_failure.get("error") or "") else timedelta(days=1)
                if timedelta(0) <= age < cooldown:
                    failures.append(old_failure)
                    skipped_cooldown += 1
                    continue
            except (TypeError, ValueError):
                pass
        if attempted >= limit:
            continue
        attempted += 1
        try:
            html = fetch_html(source)
            if is_obstacle_result_page(html):
                raise ValueError("Official source is an obstacle-race page")
            fresh_rows = parse_result_html(html, source_url=source)
            if not fresh_rows or is_obstacle_race(fresh_rows):
                raise ValueError("No flat-race runner rows parsed from official source")
            accepted, rejected = validate_complete_races(fresh_rows)
            if rejected or len(accepted) != len(fresh_rows):
                raise ValueError("Refreshed official table failed complete-field validation")

            old_race_keys = {_race_key(row) for row in old_rows}
            new_race_keys = {_race_key(row) for row in accepted}
            old_by_number = {row.get("horse_number"): str(row.get("horse_name") or "") for row in old_rows}
            new_by_number = {row.get("horse_number"): str(row.get("horse_name") or "") for row in accepted}
            if (
                len(old_race_keys) != 1 or old_race_keys != new_race_keys
                or len(old_by_number) != len(old_rows)
                or set(old_by_number) != set(new_by_number)
                or any(not new_by_number[number] or not old_by_number[number].startswith(new_by_number[number])
                       for number in old_by_number)
            ):
                raise ValueError("Refreshed page did not preserve exact race and horse-number identity")

            records[:] = [
                row for row in records
                if _canonical_url(str(row.get("source_url") or "")) != source
            ] + accepted
            refreshed_sources += 1
            refreshed_rows += len(accepted)
        except Exception as exc:
            failures.append({
                "source_url": source,
                "error": f"{type(exc).__name__}: {exc}",
                "last_attempt_utc": datetime.now(timezone.utc).isoformat(),
            })

    return {
        "candidate_sources": len(malformed),
        "attempted": attempted,
        "refreshed_sources": refreshed_sources,
        "refreshed_rows": refreshed_rows,
        "skipped_cooldown": skipped_cooldown,
        "failures": failures,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=2)
    parser.add_argument("--class-refresh-limit", type=int, default=60)
    args = parser.parse_args()
    if args.limit < 1 or args.class_refresh_limit < 1:
        raise SystemExit("limits must be at least 1")
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    previous = json.loads(OUTPUT.read_text(encoding="utf-8")) if OUTPUT.exists() else {}
    old_records = [r for r in previous.get("records", []) if isinstance(r, dict)]
    old_by_source: dict[str, list[dict]] = {}
    for row in old_records:
        source = row.get("source_url")
        if source:
            row["source_url"] = _canonical_url(source)
            old_by_source.setdefault(row["source_url"], []).append(row)
    # Re-fetch previously imported pages once when the parser gains a verified
    # official horse-profile identity field; retain only fully refreshed sources.
    profile_complete_sources = {
        source for source, rows in old_by_source.items()
        if rows and all(re.fullmatch(r"[A-Za-z0-9]+/[A-Za-z0-9]+",
                                     str(row.get("horse_profile_id") or "")) for row in rows)
    }
    processed = {_canonical_url(url) for url in previous.get("processed_sources", [])} & profile_complete_sources
    parser_refresh_completed = {
        _canonical_url(url) for url in previous.get("parser_refresh_completed_sources", [])
        if isinstance(url, str)
    }
    pending_parser_refresh = {
        _canonical_url(url) for url in PARSER_REFRESH_SOURCE_URLS
    } - parser_refresh_completed
    failures = {_canonical_url(x["url"]): {**x, "url": _canonical_url(x["url"])}
                for x in previous.get("import_failures", [])
                if isinstance(x, dict) and x.get("url")}
    skipped_obstacles = {
        _canonical_url(url) for url in previous.get("skipped_obstacle_sources", [])
        if isinstance(url, str)
    }
    # One-time migration: JRA can label obstacle courses as 芝. Recheck retained
    # long-distance turf pages with missing class metadata against raw HTML.
    if previous.get("obstacle_detection_version", 0) < 1:
        suspect_sources = {
            source for source, rows in old_by_source.items()
            if source in processed and any(
                row.get("race_class") in (None, "")
                and row.get("surface") == "芝"
                and isinstance(row.get("distance"), int)
                and row.get("distance") >= 3000
                for row in rows
            )
        }
        for source in sorted(suspect_sources):
            html = fetch_result_html(source)
            if is_obstacle_result_page(html):
                processed.discard(source)
                skipped_obstacles.add(source)
                failures.pop(source, None)
        previous["obstacle_detection_version"] = 1
    records = [r for r in old_records if _canonical_url(r.get("source_url", "")) in processed
               and str(r.get("surface") or "") != "障害"
               and "障害" not in str(r.get("race_class") or "")]
    pdf = json.loads(PDF_INPUT.read_text(encoding="utf-8")) if PDF_INPUT.exists() else {}
    pdf_race_keys = {
        _race_key(row) for row in pdf.get("records", [])
        if all(value not in (None, "") for value in _race_key(row))
    }
    existing_html_race_keys = {
        _race_key(row) for row in records
        if all(value not in (None, "") for value in _race_key(row))
    }
    missing_pdf_race_keys = pdf_race_keys - existing_html_race_keys
    priority_source_urls: set[str] = set()
    if AUDIT_INPUT.exists():
        try:
            audit = json.loads(AUDIT_INPUT.read_text(encoding="utf-8"))
            for gap in audit.get("missing_races", []):
                if not isinstance(gap, dict):
                    continue
                for source_url in gap.get("html_catalog_urls", []):
                    if isinstance(source_url, str) and source_url:
                        priority_source_urls.add(_canonical_url(source_url))
        except (OSError, json.JSONDecodeError):
            priority_source_urls = set()
    attempted = 0
    skipped_permanent_failures = 0
    skipped_recent_403_failures = 0
    for item in prioritize_catalog_items(
        catalog.get("items", []), priority_race_keys=missing_pdf_race_keys,
        priority_urls=priority_source_urls,
    ):
        raw_url = item.get("url")
        url = _canonical_url(raw_url) if raw_url else None
        if not url or (url in processed and url not in pending_parser_refresh) or url in skipped_obstacles or attempted >= args.limit:
            continue
        previous_failure = failures.get(url, {})
        if _is_permanent_jra_parameter_error(previous_failure.get("error")):
            skipped_permanent_failures += 1
            continue
        if _should_skip_recent_403(url, previous_failure):
            skipped_recent_403_failures += 1
            continue
        attempted += 1
        try:
            html = fetch_result_html(url)
            if is_obstacle_result_page(html):
                skipped_obstacles.add(url)
                failures.pop(url, None)
                continue
            fetched = parse_result_html(html, source_url=url)
            if not fetched:
                raise ValueError("No official runner table recognized")
            if is_obstacle_race(fetched):
                skipped_obstacles.add(url)
                failures.pop(url, None)
                continue
            apply_verified_catalog_class(item, fetched)
            accepted, rejected = validate_complete_races(fetched)
            if rejected or len(accepted) != len(fetched):
                raise ValueError("Official table failed complete-field validation")
            if url in pending_parser_refresh:
                # Replace only this source after a successful full-table refresh;
                # if fetching or validation fails, the previous records survive.
                records = [row for row in records
                           if _canonical_url(str(row.get("source_url") or "")) != url]
                parser_refresh_completed.add(url)
            records.extend(accepted)
            processed.add(url)
            failures.pop(url, None)
        except Exception as exc:
            old = failures.get(url, {})
            error_text = f"{type(exc).__name__}: {exc}"
            failures[url] = {
                "url": url, "attempts": old.get("attempts", 0) + 1,
                "last_attempt_utc": datetime.now(timezone.utc).isoformat(),
                "error": error_text,
                "permanent": _is_permanent_jra_parameter_error(error_text),
            }
    compact_runner_refresh = refresh_malformed_compact_runner_sources(
        records,
        limit=3,
        previous_failures=previous.get("compact_runner_refresh", {}).get("failures", []),
    )
    records = deduplicate_runner_rows(records)
    for row in records:
        if row.get("source_url"):
            row["source_url"] = _canonical_url(row["source_url"])
    # Apply newly verified catalog metadata to retained records too; normal
    # import skipping must not prevent safe metadata backfills.
    apply_catalog_classes_to_existing_records(catalog.get("items", []), records)
    class_refresh = refresh_missing_class_rows(
        records, limit=args.class_refresh_limit,
        previous_failures=previous.get("class_refresh", {}).get("failures", []),
    )
    comparison = compare_sources(records, pdf.get("records", []))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps({
        "source": "JRA official result HTML pages",
        "processed_sources": sorted(processed),
        "parser_refresh_completed_sources": sorted(parser_refresh_completed),
        "import_failures": sorted(failures.values(), key=lambda x: x["url"]),
        "skipped_obstacle_sources": sorted(skipped_obstacles),
        "obstacle_detection_version": previous.get("obstacle_detection_version", 1),
        "last_import_attempted": attempted,
        "skipped_permanent_failures": skipped_permanent_failures,
        "skipped_recent_403_failures": skipped_recent_403_failures,
        "class_refresh": class_refresh,
        "compact_runner_refresh": compact_runner_refresh,
        "record_count": len(records),
        "records": records,
        "notes": ["Stored separately from data/race_results.json",
                  "Only complete, warning-free tables are accepted",
                  "Missing values are never inferred"],
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    COMPARISON_OUTPUT.write_text(json.dumps(comparison, ensure_ascii=False, indent=2) + "\n",
                                 encoding="utf-8")
    # Diagnostic only: preserve both source names and never alter runner identity.
    name_audit = build_horse_name_ocr_audit(comparison)
    Path("data/horse_name_ocr_audit.json").write_text(
        json.dumps(name_audit, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "html_records": len(records), "matched": comparison["matched_count"],
        "conflicts": comparison["conflict_count"], "html_only": comparison["html_only_count"],
        "pdf_only": comparison["pdf_only_count"],
        "horse_name_ocr_audit": name_audit["category_counts"],
        "class_refresh": {
            "attempted": class_refresh["attempted"],
            "skipped_recent_403": class_refresh["skipped_recent_403"],
            "updated_races": class_refresh["updated_races"],
            "updated_rows": class_refresh["updated_rows"],
            "remaining_sources": class_refresh["remaining_sources"],
            "failure_count": len(class_refresh["failures"]),
        },
        "automatic_merge_performed": False,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
