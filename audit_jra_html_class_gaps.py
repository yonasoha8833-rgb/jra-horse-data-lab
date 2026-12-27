"""Read-only audit for missing race-class metadata in official JRA HTML rows.

This tool reports source/catalog inconsistencies. It never infers a class from
horse age, race number, distance, neighboring catalog labels, or horse names.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Any


def _load(path: str | Path) -> dict[str, Any]:
    with Path(path).open(encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def audit_class_gaps(results: dict[str, Any], catalog: dict[str, Any]) -> dict[str, Any]:
    rows = results.get("records", [])
    items = catalog.get("items", [])
    if not isinstance(rows, list) or not isinstance(items, list):
        raise ValueError("records and items must be arrays")

    catalog_by_url: dict[str, list[str]] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        label = str(item.get("label") or "").strip()
        if url:
            catalog_by_url.setdefault(url, []).append(label)

    grouped: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        race_class = str(row.get("race_class") or "").strip()
        if race_class and race_class != "(不明)":
            continue
        date = str(row.get("date") or "")
        track = str(row.get("track") or "")
        race_number = str(row.get("race_number") or "")
        source_url = str(row.get("source_url") or "")
        key = (date, track, race_number, source_url)
        group = grouped.setdefault(key, {
            "date": date,
            "track": track,
            "race_number": int(race_number) if race_number.isdigit() else None,
            "source_url": source_url,
            "runner_rows": 0,
            "horse_profile_ids_present": 0,
            "horse_numbers": [],
            "ages": [],
        })
        group["runner_rows"] += 1
        if row.get("horse_profile_id"):
            group["horse_profile_ids_present"] += 1
        horse_number = row.get("horse_number")
        if isinstance(horse_number, int) and not isinstance(horse_number, bool):
            group["horse_numbers"].append(horse_number)
        age = row.get("age")
        if age is not None and str(age) not in group["ages"]:
            group["ages"].append(str(age))

    class_refresh = results.get("class_refresh", {})
    refresh_failures = {
        str(item.get("source_url") or ""): item
        for item in class_refresh.get("failures", [])
        if isinstance(item, dict) and item.get("source_url")
    }

    races = []
    for key, group in sorted(grouped.items()):
        labels = catalog_by_url.get(group["source_url"], [])
        refresh_failure = refresh_failures.get(group["source_url"])
        refresh_error = str(refresh_failure.get("error") or "") if refresh_failure else ""
        if "HTTP Error 403" in refresh_error:
            refresh_status = "blocked_http_403_cooldown"
        elif refresh_failure:
            refresh_status = "refresh_failed"
        else:
            refresh_status = "not_attempted_or_no_failure_recorded"
        expected_prefix = " ".join(
            part for part in (group["date"], group["track"],
                              f'{group["race_number"]}R' if group["race_number"] else "")
            if part
        )
        # A catalog URL proves only that the URL was discovered. Generic
        # discovery labels carry no race identity and must not be counted as
        # mismatches. Only labels that explicitly claim a date, track and race
        # number can be checked against the parsed result page.
        label_has_race_claim = any(
            re.search(r"20\\d{2}-\\d{2}-\\d{2}", label)
            and any(track in label for track in ("札幌", "函館", "福島", "新潟", "東京", "中山", "中京", "京都", "阪神", "小倉"))
            and re.search(r"(?<!\\d)\\d{1,2}R", label)
            for label in labels
        )
        label_mentions_race = any(
            group["date"] in label
            and group["track"] in label
            and (not group["race_number"] or re.search(
                rf"(?<!\\d){group['race_number']}R", label))
            for label in labels
        )
        races.append({
            **group,
            "horse_numbers": sorted(set(group["horse_numbers"])),
            "ages": sorted(group["ages"], key=lambda value: int(value) if value.isdigit() else 999),
            "catalog_labels": labels,
            "catalog_url_match": bool(labels),
            "catalog_label_matches_this_race": label_mentions_race if label_has_race_claim else None,
            "catalog_label_has_race_claim": label_has_race_claim,
            "class_refresh_status": refresh_status,
            "class_refresh_error": refresh_error or None,
            "review_reason": (
                "catalog_label_points_to_different_race"
                if label_has_race_claim and not label_mentions_race
                else "official_race_class_missing"
            ),
        })

    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "policy": {
            "read_only": True,
            "class_inference_performed": False,
            "horse_name_matching_performed": False,
            "age_or_distance_class_inference_performed": False,
            "obstacle_races_added": False,
        },
        "summary": {
            "missing_class_runner_rows": sum(race["runner_rows"] for race in races),
            "missing_class_races": len(races),
            "races_with_catalog_url": sum(race["catalog_url_match"] for race in races),
            "races_with_catalog_label_mismatch": sum(
                race["review_reason"] == "catalog_label_points_to_different_race"
                for race in races
            ),
            "races_without_catalog_url": sum(not race["catalog_url_match"] for race in races),
            "age_counts": dict(sorted(Counter(
                age for race in races for age in race["ages"]
            ).items())),
            "class_refresh_attempted": int(class_refresh.get("attempted", 0) or 0),
            "class_refresh_skipped_recent_403": int(class_refresh.get("skipped_recent_403", 0) or 0),
            "class_refresh_updated_races": int(class_refresh.get("updated_races", 0) or 0),
            "class_refresh_updated_rows": int(class_refresh.get("updated_rows", 0) or 0),
            "class_refresh_blocked_403_races": sum(
                race["class_refresh_status"] == "blocked_http_403_cooldown"
                for race in races
            ),
        },
        "races": races,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", default="data/jra_html_results.json")
    parser.add_argument("--catalog", default="data/jra_html_catalog.json")
    parser.add_argument("--output", default="data/jra_html_class_gap_audit.json")
    args = parser.parse_args()
    report = audit_class_gaps(_load(args.results), _load(args.catalog))
    Path(args.output).write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report["summary"], ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
