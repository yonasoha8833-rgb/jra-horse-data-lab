"""Read-only probe of official JRA host aliases for remaining HTTP 403 pages."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from collections import defaultdict
from typing import Any, Callable

from audit_pdf_html_coverage import KNOWN_TRACK_CODE_NAMES, _cname_parts
from import_jra_html_results import validate_complete_races
from jra_html_parser import fetch_result_html, parse_result_html
from probe_jra_class_gap_host_aliases import official_host_variant

HOSTS = ("app.jra.jp", "sp.jra.jp")
RACE_LABEL_RE = re.compile(
    r"(20\d{2}-\d{2}-\d{2})\s+"
    r"(札幌|函館|福島|新潟|東京|中山|中京|京都|阪神|小倉)\s+"
    r"(\d{1,2})R"
)


def probe_403_sources(
    results_data: dict[str, Any],
    catalog: dict[str, Any],
    *,
    fetch_html: Callable[[str], str] = fetch_result_html,
    parse_rows: Callable[..., list[dict[str, Any]]] = parse_result_html,
    limit: int = 12,
) -> dict[str, Any]:
    """Probe only failed URLs with an exact date/venue/race catalog identity."""
    if not 1 <= limit <= 12:
        raise ValueError("limit must be between 1 and 12")
    catalog_urls = {
        str(item.get("url"))
        for item in catalog.get("items", [])
        if isinstance(item, dict) and item.get("url")
    }
    # Resolve CNAME venue codes only from existing official runner records;
    # conflicting code-to-track observations are deliberately left unresolved.
    track_names_by_code: dict[str, set[str]] = defaultdict(set)
    for row in results_data.get("records", []):
        if not isinstance(row, dict):
            continue
        parts = _cname_parts(str(row.get("source_url") or ""))
        track = str(row.get("track") or "").strip()
        if parts and track:
            track_names_by_code[parts[0]].add(track)
    track_names = dict(KNOWN_TRACK_CODE_NAMES)
    for code, names in track_names_by_code.items():
        if len(names) == 1:
            track_names[code] = next(iter(names))
        elif len(names) > 1:
            track_names.pop(code, None)

    candidates = []
    skipped_unidentified = 0
    for failure in results_data.get("import_failures", []):
        if not isinstance(failure, dict) or "HTTP Error 403" not in str(failure.get("error") or ""):
            continue
        source = str(failure.get("url") or "")
        parts = _cname_parts(source) if source in catalog_urls else None
        if not parts or parts[0] not in track_names:
            skipped_unidentified += 1
            continue
        code, date, race_number = parts
        candidates.append((source, (date, track_names[code], race_number)))

    probed = []
    for source, expected in candidates:
        for host in HOSTS:
            url = official_host_variant(source, host)
            record: dict[str, Any] = {
                "source_url": source,
                "probe_url": url,
                "host": host,
                "expected_race": {
                    "date": expected[0], "track": expected[1], "race_number": expected[2]
                },
            }
            try:
                rows = parse_rows(fetch_html(url), source_url=url)
                accepted, rejected = validate_complete_races(rows)
                exact_identity = bool(rows) and all(
                    (row.get("date"), row.get("track"), row.get("race_number")) == expected
                    for row in rows
                )
                record.update({
                    "parsed_rows": len(rows),
                    "accepted_rows": len(accepted),
                    "rejected_races": rejected,
                    "exact_identity": exact_identity,
                    "complete_table_verified": exact_identity and len(accepted) == len(rows) and not rejected,
                    "race_class_values": sorted({
                        str(row.get("race_class")).strip()
                        for row in rows if row.get("race_class")
                    }),
                })
                record["status"] = "verified" if record["complete_table_verified"] else "rejected"
            except Exception as exc:
                record.update({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
            probed.append(record)

    return {
        "probe": "jra_remaining_403_official_host_aliases",
        "read_only": True,
        "production_data_modified": False,
        "eligible_sources": len(candidates),
        "skipped_without_exact_catalog_identity": skipped_unidentified,
        "hosts_probed": list(HOSTS),
        "results": probed,
        "verified_variants": sum(item["status"] == "verified" for item in probed),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", default="data/jra_html_results.json")
    parser.add_argument("--catalog", default="data/jra_html_catalog.json")
    parser.add_argument("--limit", type=int, default=12)
    parser.add_argument("--output", default="jra-403-host-probe.json")
    args = parser.parse_args()
    results_data = json.loads(Path(args.results).read_text(encoding="utf-8"))
    catalog = json.loads(Path(args.catalog).read_text(encoding="utf-8"))
    report = probe_403_sources(results_data, catalog, limit=args.limit)
    Path(args.output).write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "eligible_sources": report["eligible_sources"],
        "skipped_without_exact_catalog_identity": report["skipped_without_exact_catalog_identity"],
        "hosts_probed": report["hosts_probed"],
        "verified_variants": report["verified_variants"],
        "output": args.output,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
