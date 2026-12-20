"""Create a coordinate-preserving, review-only JSON index from Tesseract hOCR."""
from __future__ import annotations

import argparse
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

_BBOX_RE = re.compile(r"\bbbox\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)")
_CONF_RE = re.compile(r"\bx_wconf\s+(-?\d+)")
_NUMBERISH_RE = re.compile(r"(?=.*\d)[0-9０-９OoIl|｜.．_\-ー]{5,}")
_JAPANESE_RE = re.compile(r"[ぁ-んァ-ヶ一-龯]")


class _HocrParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.page_index = 0
        self.line_index = 0
        self.current_word: dict[str, Any] | None = None
        self.words: list[dict[str, Any]] = []

    @staticmethod
    def _classes(attrs: list[tuple[str, str | None]]) -> set[str]:
        values = dict(attrs)
        return set((values.get("class") or "").split())

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        classes = self._classes(attrs)
        values = dict(attrs)
        title = values.get("title") or ""
        if "ocr_page" in classes:
            self.page_index += 1
            self.line_index = 0
        if "ocr_line" in classes:
            self.line_index += 1
        if "ocrx_word" in classes:
            box = _BBOX_RE.search(title)
            if not box:
                self.current_word = None
                return
            confidence = _CONF_RE.search(title)
            self.current_word = {
                "page": self.page_index,
                "line": self.line_index,
                "text": "",
                "bbox": [int(value) for value in box.groups()],
                "confidence": int(confidence.group(1)) if confidence else None,
            }

    def handle_data(self, data: str) -> None:
        if self.current_word is not None:
            self.current_word["text"] += data

    def handle_endtag(self, tag: str) -> None:
        if tag == "span" and self.current_word is not None:
            word = self.current_word
            self.current_word = None
            word["text"] = " ".join(word["text"].split())
            if word["text"]:
                self.words.append(word)


def build_hocr_layout_report(hocr: str, *, source_url: str = "") -> dict[str, Any]:
    parser = _HocrParser()
    parser.feed(hocr)
    words = parser.words
    numberish = [word for word in words if _NUMBERISH_RE.search(word["text"])]
    japanese = [word for word in words if _JAPANESE_RE.search(word["text"])]
    return {
        "report_type": "review_only_jra_registry_hocr_coordinate_index",
        "source_url": source_url,
        "page_count": parser.page_index,
        "word_count": len(words),
        "number_like_token_count": len(numberish),
        "japanese_token_count": len(japanese),
        "number_like_tokens": numberish,
        "japanese_tokens": japanese,
        "words": words,
        "automatic_name_number_pairing": False,
        "automatic_identity_assignment": False,
        "race_result_data_modified": False,
        "notes": [
            "Coordinates and OCR confidence are preserved for manual review.",
            "Number-like tokens are not validated registration numbers.",
            "Japanese tokens are not validated horse names.",
            "No horse-name/registration-number pairing or race-row identity assignment is performed.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hocr-file", required=True)
    parser.add_argument("--source-url", default="")
    parser.add_argument("--output", default="registry_hocr_layout_audit.json")
    args = parser.parse_args()
    report = build_hocr_layout_report(
        Path(args.hocr_file).read_text(encoding="utf-8"),
        source_url=args.source_url,
    )
    Path(args.output).write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"hOCR coordinate audit: pages={report['page_count']} "
        f"words={report['word_count']} number_like={report['number_like_token_count']} "
        f"japanese={report['japanese_token_count']}"
    )
    print("Review-only coordinate index created; no identities were assigned.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
