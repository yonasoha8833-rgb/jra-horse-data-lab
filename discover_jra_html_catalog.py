"""Expand the JRA official result catalog from existing official result pages."""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from jra_html_catalog_discovery import canonical_result_url, discover_result_urls
from jra_html_parser import fetch_result_html

CATALOG = Path("data/jra_html_catalog.json")
AUDIT = Path("data/pdf_html_coverage_audit.json")
DISCOVERED_LABEL = "JRA official result page discovered via verified sibling links (race metadata not asserted)"


def normalize_discovery_label(label: str) -> str:
    """Remove seed-race wording from sibling links; it is provenance, not race metadata."""
    if label.startswith("JRA official result page discovered from "):
        return DISCOVERED_LABEL
    return label


def _cname_race_date(item: dict) -> str | None:
    """Read a date token already present in an official CNAME; never construct one."""
    url = str(item.get("url") or "")
    cname_values = parse_qs(urlsplit(url).query).get("CNAME", [])
    if len(cname_values) != 1:
        return None
    dates = re.findall(r"20\d{6}(?=/|$)", cname_values[0])
    return dates[-1] if dates else None


def select_seed_items(
    items: list[dict], max_seeds: int, target_dates: list[str] | None = None
) -> list[dict]:
    """Prefer existing official seeds near audited missing-race dates, then spread coverage."""
    dated_by_date: dict[str, tuple[int, dict]] = {}
    undated = []
    for index, item in enumerate(items):
        if not item.get("url"):
            continue
        race_date = _cname_race_date(item)
        if race_date:
            # Keep the last catalog entry for a date, matching prior tie handling.
            dated_by_date[race_date] = (index, item)
        else:
            undated.append((index, item))

    dates = sorted(dated_by_date)
    selected_dates: list[str] = []
    remaining_targets = set()
    for value in target_dates or []:
        try:
            remaining_targets.add(datetime.strptime(value.replace("-", ""), "%Y%m%d").date())
        except (TypeError, ValueError):
            continue

    # A seed can expose sibling pages for its meeting. Prioritize dates that
    # are within seven days of the largest number of still-uncovered audit gaps.
    while remaining_targets and len(selected_dates) < min(max_seeds, len(dates)):
        best_date = None
        best_covered = set()
        best_distance = None
        for candidate in dates:
            if candidate in selected_dates:
                continue
            candidate_day = datetime.strptime(candidate, "%Y%m%d").date()
            covered = {
                target for target in remaining_targets
                if abs((target - candidate_day).days) <= 7
            }
            distance = sum(abs((target - candidate_day).days) for target in covered)
            if (
                covered
                and (
                    best_date is None
                    or len(covered) > len(best_covered)
                    or (len(covered) == len(best_covered) and distance < best_distance)
                    or (len(covered) == len(best_covered) and distance == best_distance and candidate < best_date)
                )
            ):
                best_date, best_covered, best_distance = candidate, covered, distance
        if best_date is None:
            break
        selected_dates.append(best_date)
        remaining_targets -= best_covered

    # Fill unused seed slots with deterministic oldest-to-newest coverage.
    available_dates = [date for date in dates if date not in selected_dates]
    slots = min(max_seeds, len(dates)) - len(selected_dates)
    if slots > 0 and available_dates:
        if slots == 1:
            positions = [len(available_dates) - 1]
        else:
            positions = [
                (i * (len(available_dates) - 1) + (slots - 1) // 2) // (slots - 1)
                for i in range(slots)
            ]
        selected_dates.extend(available_dates[position] for position in positions)

    selected = [dated_by_date[date][1] for date in selected_dates]
    for _, item in undated:
        if len(selected) >= max_seeds:
            break
        selected.append(item)
    return selected


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-seeds", type=int, default=5)
    parser.add_argument("--max-new", type=int, default=48)
    args = parser.parse_args()
    if args.max_seeds < 1 or args.max_new < 1:
        raise SystemExit("limits must be positive")

    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    raw_items = catalog.get("items", [])
    items = []
    known = set()
    normalized_catalog = False
    relabeled_items = 0
    for item in raw_items:
        raw_url = item.get("url")
        if not raw_url:
            items.append(item)
            continue
        url = canonical_result_url(raw_url)
        if url != raw_url:
            normalized_catalog = True
        if url in known:
            normalized_catalog = True
            continue
        known.add(url)
        normalized_label = normalize_discovery_label(str(item.get("label") or ""))
        if normalized_label != item.get("label"):
            relabeled_items += 1
            normalized_catalog = True
        items.append({**item, "url": url, "label": normalized_label})

    target_dates = []
    if AUDIT.exists():
        try:
            audit = json.loads(AUDIT.read_text(encoding="utf-8"))
            target_dates = [
                row.get("date", "")
                for row in audit.get("missing_races", [])
                if row.get("status") == "not_in_html_catalog" and row.get("date")
            ]
        except (OSError, json.JSONDecodeError):
            target_dates = []
    seeds = select_seed_items(items, args.max_seeds, target_dates)
    added = []
    failures = []
    for seed in seeds:
        if len(added) >= args.max_new:
            break
        url = seed["url"]
        try:
            html = fetch_result_html(url)
            candidates = discover_result_urls(html, url)
            for candidate in candidates:
                candidate = canonical_result_url(candidate)
                if candidate in known or len(added) >= args.max_new:
                    continue
                known.add(candidate)
                added.append({
                    "label": DISCOVERED_LABEL,
                    "url": candidate,
                })
        except Exception as exc:
            failures.append({
                "seed_url": url,
                "error": f"{type(exc).__name__}: {exc}",
            })

    if added:
        items.extend(added)
    if added or normalized_catalog:
        catalog["items"] = items
        CATALOG.write_text(
            json.dumps(catalog, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    print(json.dumps({
        "seed_count": len(seeds),
        "seed_dates": [_cname_race_date(item) for item in seeds],
        "target_gap_dates": len(target_dates),
        "discovered_count": len(added),
        "catalog_count": len(items),
        "catalog_normalized": normalized_catalog,
        "catalog_labels_normalized": relabeled_items,
        "failures": failures,
        "data_records_modified": False,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
