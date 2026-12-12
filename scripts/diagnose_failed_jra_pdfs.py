"""Read-only diagnostics for representative failed official JRA result PDFs."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

DATA = Path("data/race_results.json")
OUTPUT = Path("diagnostics/failed-pdf-by-track")
PER_SOURCE_TIMEOUT_SECONDS = 600
VENUES = {
    "sapporo": "札幌", "hakodate": "函館", "fukushima": "福島",
    "niigata": "新潟", "tokyo": "東京", "nakayama": "中山",
    "chukyo": "中京", "kyoto": "京都", "hanshin": "阪神",
    "kokura": "小倉",
}
OFFICIAL_PATH = re.compile(
    r"^/datafile/seiseki/report/\d{4}/\d+-\d+(?:sapporo|hakodate|fukushima|niigata|tokyo|nakayama|chukyo|kyoto|hanshin|kokura)\d+\.pdf$"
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
        match = re.search(
            r"\d+-\d+(sapporo|hakodate|fukushima|niigata|tokyo|nakayama|chukyo|kyoto|hanshin|kokura)\d+\.pdf$",
            parsed.path,
        )
        if not match:
            continue
        venue = match.group(1)
        previous = latest.get(venue)
        stamp = str(item.get("last_attempt_utc") or "")
        if previous is None or stamp > str(previous.get("last_attempt_utc") or ""):
            latest[venue] = item
    ordered = sorted(
        latest.items(),
        key=lambda pair: (str(pair[1].get("last_attempt_utc") or ""), pair[0]),
        reverse=True,
    )
    return [
        {
            "venue": VENUES[venue],
            "url": item["url"],
            "last_attempt_utc": item.get("last_attempt_utc"),
            "attempts": item.get("attempts"),
        }
        for venue, item in ordered[:limit]
    ]


def run_one(url: str) -> int:
    # Child process: parser/OCR hangs are bounded by the parent's timeout.
    from jra_pdf_parser import download_and_extract

    rows = download_and_extract(url, timeout=45)
    print(json.dumps({"status": "completed", "accepted_rows": len(rows)}))
    return 0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--single-url", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.single_url:
        raise SystemExit(run_one(args.single_url))

    payload = json.loads(args.data.read_text(encoding="utf-8"))
    selected = select_failed_sources(payload, args.limit)
    args.output.mkdir(parents=True, exist_ok=True)
    summaries: list[dict] = []
    summary_path = args.output / "summary.json"

    def save_summary() -> None:
        report = {
            "read_only": True,
            "production_data_modified": False,
            "selected_count": len(selected),
            "completed_count": len(summaries),
            "sources": summaries,
        }
        summary_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    save_summary()
    for index, source in enumerate(selected, start=1):
        result = {
            **source,
            "status": "running",
            "accepted_rows": 0,
            "error": None,
        }
        summaries.append(result)
        save_summary()
        try:
            child_env = os.environ.copy()
            child_env["JRA_OCR_DIAGNOSTIC_IMAGE_DIR"] = str(args.output / "images")
            completed = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "scripts.diagnose_failed_jra_pdfs",
                    "--single-url",
                    source["url"],
                ],
                capture_output=True,
                text=True,
                timeout=PER_SOURCE_TIMEOUT_SECONDS,
                check=False,
                env=child_env,
            )
            log_path = args.output / f"{index:02d}-{source['venue']}.log"
            log_path.write_text(
                completed.stdout + "\n--- STDERR ---\n" + completed.stderr,
                encoding="utf-8",
            )
            if completed.returncode == 0:
                lines = [line for line in completed.stdout.splitlines() if line.strip()]
                parsed = json.loads(lines[-1]) if lines else {}
                result.update(
                    status="completed",
                    accepted_rows=int(parsed.get("accepted_rows", 0)),
                )
            else:
                result.update(
                    status="process_error",
                    error=f"child_exit_code={completed.returncode}",
                )
        except subprocess.TimeoutExpired as exc:
            result.update(
                status="timed_out",
                error=f"exceeded_{PER_SOURCE_TIMEOUT_SECONDS}_seconds",
            )
            partial_stdout = exc.stdout or ""
            partial_stderr = exc.stderr or ""
            if isinstance(partial_stdout, bytes):
                partial_stdout = partial_stdout.decode("utf-8", errors="replace")
            if isinstance(partial_stderr, bytes):
                partial_stderr = partial_stderr.decode("utf-8", errors="replace")
            (args.output / f"{index:02d}-{source['venue']}.log").write_text(
                partial_stdout + "\n--- PARTIAL STDERR ---\n" + partial_stderr
                + "\n[TIMEOUT] OCR process stopped\n",
                encoding="utf-8",
            )
        except Exception as exc:
            result.update(status="unexpected_error", error=f"{type(exc).__name__}: {exc}")
        save_summary()

    print(summary_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
