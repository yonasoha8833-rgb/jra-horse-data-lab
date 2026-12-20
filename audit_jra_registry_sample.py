"""Create a review-only audit of JRA registry PDF text/OCR extraction."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from typing import Any
from jra_registry_parser import (build_unique_name_index, find_ambiguous_registration_lines, find_duplicate_registration_candidates, parse_registry_text)

def audit_text(text: str) -> dict[str, Any]:
    rows = parse_registry_text(text)
    duplicate_candidates = find_duplicate_registration_candidates(text)
    ambiguous = find_ambiguous_registration_lines(text)
    number_counts: dict[str, int] = {}
    name_counts: dict[str, int] = {}
    for row in rows:
        number = row["horse_registration_number"]
        name = row["horse_name"]
        number_counts[number] = number_counts.get(number, 0) + 1
        name_counts[name] = name_counts.get(name, 0) + 1
    unique_name_index = build_unique_name_index(rows)
    return {
        "parsed_pair_count": len(rows),
        "unique_registration_number_count": sum(1 for count in number_counts.values() if count == 1),
        # Count duplicate OCR candidates before the production parser's
        # uniqueness filter; otherwise this diagnostic would always be zero.
        "duplicate_registration_number_count": len(duplicate_candidates),
        "duplicate_registration_candidates": duplicate_candidates,
        "duplicate_name_count": sum(1 for count in name_counts.values() if count > 1),
        "unique_name_count": len(unique_name_index),
        "ambiguous_ocr_line_count": len(ambiguous),
        "records": rows,
        "ambiguous_lines": ambiguous,
    }

def build_report(ocr_text: str, extracted_text: str, *, source_url: str, first_page: int, last_page: int) -> dict[str, Any]:
    if first_page < 1 or last_page < first_page or last_page - first_page > 4:
        raise ValueError("Page range must be ordered and contain at most five pages")
    return {
        "report_type": "review_only_jra_registry_extraction_audit",
        "source_url": source_url,
        "page_range": {"first": first_page, "last": last_page},
        "automatic_identity_assignment": False,
        "race_result_data_modified": False,
        "ocr": audit_text(ocr_text),
        "pdftotext": audit_text(extracted_text),
        "notes": [
            "Parsed name/number pairs are candidates for manual source review only.",
            "This report does not assign registration numbers to historical race rows.",
            "OCR-confused digits are reported for review and are never corrected automatically.",
            "Bloodline registration numbers and JRA horse registration numbers must remain separate.",
        ],
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ocr-file", required=True)
    parser.add_argument("--text-file", required=True)
    parser.add_argument("--source-url", required=True)
    parser.add_argument("--first-page", type=int, required=True)
    parser.add_argument("--last-page", type=int, required=True)
    parser.add_argument("--output", default="registry_extraction_audit.json")
    args = parser.parse_args()
    report = build_report(
        Path(args.ocr_file).read_text(encoding="utf-8"),
        Path(args.text_file).read_text(encoding="utf-8"),
        source_url=args.source_url,
        first_page=args.first_page,
        last_page=args.last_page,
    )
    Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for method in ("ocr", "pdftotext"):
        section = report[method]
        print(f"{method}: parsed={section['parsed_pair_count']} unique_names={section['unique_name_count']} ambiguous_ocr_lines={section['ambiguous_ocr_line_count']}")
    print("Review-only report created; race-result data was not modified.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
