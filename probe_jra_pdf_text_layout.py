"""Read-only diagnostic of text extraction for one official JRA result PDF."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import tempfile
from typing import Any
from urllib.request import Request, urlopen

from jra_pdf_parser import RACE_RE, _runner, parse_race_text, extract_pdf

SOURCE_URL = "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-4tokyo8.pdf"


def summarize_text(text: str, source_url: str = SOURCE_URL) -> dict[str, Any]:
    lines = [line.rstrip() for line in text.replace("\x00", "").splitlines()]
    race_headers = [line.strip() for line in lines if RACE_RE.search(line)]
    runner_lines = [line.strip() for line in lines if _runner(line.strip())]
    parsed = parse_race_text(text, source_url=source_url)
    return {
        "line_count": len(lines),
        "race_header_count": len(race_headers),
        "race_headers": race_headers[:20],
        "runner_candidate_count": len(runner_lines),
        "runner_samples": runner_lines[:20],
        "parsed_runner_rows": len(parsed),
        "parsed_race_count": len({
            (row.get("date"), row.get("track"), row.get("race_number"))
            for row in parsed
        }),
        "parsed_sample": parsed[:5],
    }


def diagnose_pdf(source_url: str, output_dir: Path) -> dict[str, Any]:
    request = Request(source_url, headers={"User-Agent": "JRA-HORSE-DATA-LAB/1.0"})
    with urlopen(request, timeout=60) as response:
        payload = response.read()
    if not payload.startswith(b"%PDF"):
        raise ValueError("Official source did not return a PDF")
    output_dir.mkdir(parents=True, exist_ok=True)
    results: dict[str, Any] = {
        "source_url": source_url,
        "read_only": True,
        "production_data_modified": False,
        "pdf_bytes": len(payload),
        "modes": {},
    }
    with tempfile.TemporaryDirectory(prefix="jra-pdf-text-probe-") as temp:
        pdf_path = Path(temp) / "source.pdf"
        pdf_path.write_bytes(payload)
        for mode in ("-layout", "-raw"):
            txt_path = Path(temp) / f"{mode[1:]}.txt"
            completed = subprocess.run(
                ["pdftotext", mode, str(pdf_path), str(txt_path)],
                check=True, capture_output=True, text=True,
            )
            text = txt_path.read_text(encoding="utf-8", errors="replace")
            (output_dir / f"{mode[1:]}.txt").write_text(text, encoding="utf-8")
            results["modes"][mode] = summarize_text(text, source_url)
            results["modes"][mode]["stderr"] = completed.stderr[:1000]

        # Run existing production OCR fallback in diagnostic-only mode.
        # Accepted rows remain in this artifact and never touch production data.
        ocr_rows = extract_pdf(payload, source_url=source_url)
        rows_by_race = {}
        for row in ocr_rows:
            key = f"{row.get('date')}|{row.get('track')}|{row.get('race_number')}"
            rows_by_race[key] = rows_by_race.get(key, 0) + 1
        results["ocr_fallback"] = {
            "returned_rows": len(ocr_rows),
            "race_count": len(rows_by_race),
            "rows_by_race": rows_by_race,
            "sample": ocr_rows[:8],
        }
    (output_dir / "diagnostic.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=SOURCE_URL)
    parser.add_argument("--output-dir", default="jra-pdf-text-probe")
    args = parser.parse_args()
    result = diagnose_pdf(args.url, Path(args.output_dir))
    print(json.dumps({
        "source_url": result["source_url"],
        "pdf_bytes": result["pdf_bytes"],
        "modes": {
            mode: {
                "line_count": data["line_count"],
                "race_header_count": data["race_header_count"],
                "runner_candidate_count": data["runner_candidate_count"],
                "parsed_runner_rows": data["parsed_runner_rows"],
                "parsed_race_count": data["parsed_race_count"],
            }
            for mode, data in result["modes"].items()
        },
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
