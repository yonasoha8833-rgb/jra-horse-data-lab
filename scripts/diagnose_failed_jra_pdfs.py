"""Read-only diagnostics for representative failed official JRA result PDFs.

This script never writes to data/race_results.json and never changes import state.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import re
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse

from jra_pdf_parser import download_and_extract

DATA = Path("data/race_results.json")
OUTPUT = Path("diagnostics/failed-pdf-by-track")
VENUES = {
    "sapporo": "札幌", "hakodate": "函館", "fukushima": "福島",
    "niigata": "新潟", "tokyo": "東京", "nakayama": "中山",
    "chukyo": "中京", "kyoto": "京都", "hanshin": "阪神",
    "kokura": "小倉",
}
OFFICIAL_PATH = re.compile(
    r"^/datafile/seiseki/report/\\d{4}/\\d+-\\d+"
    r"(?:sapporo|hakodate|fukushima|niigata|tokyo|nakayama|chukyo|kyoto|hanshin|kokura)\\d+\\.pdf$"
)


def select_failed_sources(payload: dict, limit: int = 10) -> list[dict]:
    """Select the latest retryable 'no runner rows' PDF per venue, then cap count."""
    if not 1 <= limit <= 10:
        raise ValueError("limit must be between 1 and 10")
    latest: dict[str, dict] = {}
    for item in payload.get("import_failures", []):
        url = str(item.get("url") or "")
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname != "www.jra.go.jp":
            continue
        if not OFFICIAL_PATH.fullmatch(parsed.path):
            continue
        if not str(item.get("error") or "").startswith("No runner rows recognized"):
            continue
        match = re.search(r"/(sapporo|hakodate|fukushima|niigata|tokyo|nakayama|chukyo|kyoto|hanshin|kokura)\\d+\\.pdf$", parsed.path)
        if not match:
            continue
        venue = match.group(1)
        previous = latest.get(venue)
        stamp = str(item.get("last_attempt_utc") or "")
        if previous is None or stamp > str(previous.get("last_attempt_utc") or ""):
            latest[venue] = item
    ordered = sorted(latest.items(), key=lambda pair: (str(pair[1].get("last_attempt_utc") or ""), pair[0]), reverse=True)
    return [
        {"venue": VENUES[venue], "url": item["url"],
         "last_attempt_utc": item.get("last_attempt_utc"),
         "attempts": item.get("attempts")}
        for venue, item in ordered[:limit]
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    payload = json.loads(args.data.read_text(encoding="utf-8"))
    selected = select_failed_sources(payload, args.limit)
    args.output.mkdir(parents=True, exist_ok=True)
    summaries = []
    log_path = args.output / "parser-diagnostics.log"
    with log_path.open("w", encoding="utf-8") as log, contextlib.redirect_stdout(log):
        for source in selected:
            result = {
                **source, "status": "not_started",
                "accepted_rows": 0, "error": None,
            }
            print(f"\\n===== DIAGNOSTIC SOURCE {source['url']} =====")
            try:
                rows = download_and_extract(source["url"])
                result.update(status="completed", accepted_rows=len(rows))
            except (HTTPError, URLError, TimeoutError, ValueError, OSError, RuntimeError) as exc:
                result.update(status="download_or_parse_error", error=f"{type(exc).__name__}: {exc}")
                print(f"DIAGNOSTIC ERROR: {result['error']}")
            except Exception as exc:  # keep one bad PDF from hiding other venue diagnostics
                result.update(status="unexpected_error", error=f"{type(exc).__name__}: {exc}")
                print(f"DIAGNOSTIC UNEXPECTED ERROR: {result['error']}")
            summaries.append(result)
    report = {
        "read_only": True,
        "production_data_modified": False,
        "selected_count": len(selected),
        "sources": summaries,
    }
    (args.output / "summary.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
