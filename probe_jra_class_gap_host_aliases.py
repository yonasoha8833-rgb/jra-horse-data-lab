"""Read-only probe of official JRA host/CNAME aliases for missing race classes.

A class is reported only when every parsed runner row matches the exact audited
(date, venue, race number). The probe never changes production data.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from jra_html_parser import fetch_result_html, parse_result_html

OFFICIAL_HOSTS = ("www.jra.go.jp", "app.jra.jp", "sp.jra.jp")


def official_host_variant(source_url: str, host: str) -> str:
    """Build an official host alias, translating the JRA CNAME prefix if needed."""
    if host not in OFFICIAL_HOSTS:
        raise ValueError(f"unapproved JRA host: {host}")
    parsed = urlsplit(source_url)
    if parsed.scheme != "https" or parsed.hostname not in OFFICIAL_HOSTS:
        raise ValueError("source must be an HTTPS JRA official result URL")
    query = parse_qsl(parsed.query, keep_blank_values=True)
    updated = []
    for key, value in query:
        if key == "CNAME":
            if host == "www.jra.go.jp" and value.startswith("sw01"):
                value = "pw01" + value[4:]
            elif host in {"app.jra.jp", "sp.jra.jp"} and value.startswith("pw01"):
                value = "sw01" + value[4:]
        updated.append((key, value))
    return urlunsplit(( "https", host, parsed.path, urlencode(updated), ""))


def probe_class_gap_sources(
    audit: dict[str, Any],
    *,
    fetch_html: Callable[[str], str] = fetch_result_html,
    parse_rows: Callable[..., list[dict[str, Any]]] = parse_result_html,
    limit: int = 44,
    hosts: tuple[str, ...] = OFFICIAL_HOSTS,
) -> dict[str, Any]:
    if limit < 1:
        raise ValueError("limit must be positive")
    if any(host not in OFFICIAL_HOSTS for host in hosts):
        raise ValueError("hosts must contain only approved official JRA hosts")
    races = audit.get("races", [])
    if not isinstance(races, list):
        raise ValueError("audit races must be an array")

    selected = [
        race for race in races
        if isinstance(race, dict)
        and race.get("source_url")
        and race.get("date")
        and race.get("track")
        and isinstance(race.get("race_number"), int)
    ][:limit]

    results: list[dict[str, Any]] = []
    for race in selected:
        source = str(race["source_url"])
        for host in hosts:
            probe_url = official_host_variant(source, host)
            item: dict[str, Any] = {
                "source_url": source,
                "probe_url": probe_url,
                "host": host,
                "expected_race": {
                    "date": race["date"],
                    "track": race["track"],
                    "race_number": race["race_number"],
                },
            }
            try:
                html = fetch_html(probe_url)
                rows = parse_rows(html, source_url=probe_url)
                actual = ({
                    "date": rows[0].get("date"),
                    "track": rows[0].get("track"),
                    "race_number": rows[0].get("race_number"),
                } if rows else None)
                if not rows or any(
                    (row.get("date"), row.get("track"), row.get("race_number"))
                    != (race["date"], race["track"], race["race_number"])
                    for row in rows
                ):
                    item.update({
                        "status": "identity_mismatch_or_no_rows",
                        "parsed_rows": len(rows),
                        "actual_race": actual,
                    })
                else:
                    classes = sorted({
                        str(row.get("race_class")).strip()
                        for row in rows if row.get("race_class")
                    })
                    item.update({
                        "status": "exact_race_verified",
                        "parsed_rows": len(rows),
                        "race_class_values": classes,
                        "race_class_consistent": len(classes) == 1,
                    })
            except Exception as exc:
                item.update({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
            results.append(item)

    return {
        "probe": "jra_class_gap_official_host_aliases",
        "read_only": True,
        "data_files_modified": False,
        "selected_races": len(selected),
        "host_count": len(hosts),
        "results": results,
        "exact_race_verified_variants": sum(
            item["status"] == "exact_race_verified" for item in results
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", default="data/jra_html_class_gap_audit.json")
    parser.add_argument("--limit", type=int, default=44)
    parser.add_argument("--output", default="jra-class-gap-host-probe.json")
    args = parser.parse_args()
    audit = json.loads(Path(args.audit).read_text(encoding="utf-8"))
    report = probe_class_gap_sources(audit, limit=args.limit)
    Path(args.output).write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "selected_races": report["selected_races"],
        "host_count": report["host_count"],
        "exact_race_verified_variants": report["exact_race_verified_variants"],
        "output": args.output,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
