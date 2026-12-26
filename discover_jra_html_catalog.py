"""Expand the JRA official result catalog from existing official result pages."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from jra_html_catalog_discovery import canonical_result_url, discover_result_urls
from jra_html_parser import fetch_result_html

CATALOG = Path("data/jra_html_catalog.json")
DISCOVERED_LABEL = "JRA official result page discovered via verified sibling links (race metadata not asserted)"


def _cname_race_date(item: dict) -> str | None:
    """Read a date token already present in an official CNAME; never construct one."""
    url = str(item.get("url") or "")
    cname_values = parse_qs(urlsplit(url).query).get("CNAME", [])
    if len(cname_values) != 1:
        return None
    dates = re.findall(r"20\d{6}(?=/|$)", cname_values[0])
    return dates[-1] if dates else None


def select_seed_items(items: list[dict], max_seeds: int) -> list[dict]:
    """Choose dated official seeds spread across the full catalog date range."""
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
    selected = []
    dated_count = min(max_seeds, len(dates))
    if dated_count == 1:
        positions = [len(dates) - 1]
    elif dated_count > 1:
        # Evenly sample oldest through newest, with deterministic half-up rounding.
        positions = [
            (i * (len(dates) - 1) + (dated_count - 1) // 2) // (dated_count - 1)
            for i in range(dated_count)
        ]
    else:
        positions = []

    for position in positions:
        selected.append(dated_by_date[dates[position]][1])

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
        items.append({**item, "url": url})
    seeds = select_seed_items(items, args.max_seeds)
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
        "discovered_count": len(added),
        "catalog_count": len(items),
        "catalog_normalized": normalized_catalog,
        "failures": failures,
        "data_records_modified": False,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
