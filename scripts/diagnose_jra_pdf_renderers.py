"""Compare PDF text extraction and rendering engines on a JRA official sample."""
from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

# Running a script from scripts/ puts that directory, not the repository root,
# at sys.path[0]. Add the root so the diagnostic can import project modules.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import fitz
from pdfminer.high_level import extract_text

from jra_pdf_parser import _complete_ocr_records, _runner, parse_race_text

URL = "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-3hanshin6.pdf"


def report(label: str, text: str) -> None:
    lines = text.splitlines()
    records = parse_race_text(text, source_url=URL)
    headers = sum("競走" in line and "第" in line for line in lines)
    candidates = sum(_runner(line.strip()) is not None for line in lines)
    print(
        f"{label}: chars={len(text)} lines={len(lines)} "
        f"race_header_lines={headers} parsed_records={len(records)} "
        f"runner_candidates={candidates}"
    )
    if label == "pymupdf_text":
        accepted = _complete_ocr_records(records)
        print(f"{label} complete_field_accepted={len(accepted)}")
        for record in records[:25]:
            print(
                f"{label} row: race={record.get('race_number')} "
                f"horse_no={record.get('horse_number')} name={record.get('horse_name')!r} "
                f"finish={record.get('finish')} date={record.get('date')} "
                f"track={record.get('track')} warnings={record.get('race_validation_warnings')}"
            )
    print(f"{label} sample: {[line.strip()[:180] for line in lines if line.strip()][:8]!r}")


def normalize_frame_horse_cell(value: str) -> tuple[int, int] | None:
    """Split the visually adjacent frame and horse numbers without guessing."""
    digits = re.sub(r"\s+", "", value)
    if not digits.isdigit() or len(digits) not in (2, 3):
        return None
    frame_number = int(digits[0])
    horse_number = int(digits[1:])
    if not 1 <= frame_number <= 8 or not 1 <= horse_number <= 18:
        return None
    return frame_number, horse_number


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="jra-render-diagnostic-") as tmp:
        root = Path(tmp)
        pdf = root / "sample.pdf"
        request = urllib.request.Request(
            URL,
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; JRADataLab/1.0)",
                "Referer": "https://www.jra.go.jp/",
                "Accept": "application/pdf,*/*;q=0.8",
            },
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            pdf.write_bytes(response.read())
        if not pdf.is_file() or pdf.stat().st_size < 1024:
            raise RuntimeError("Downloaded JRA PDF is empty or unexpectedly small")

        subprocess.run(
            ["pdftotext", "-layout", str(pdf), str(root / "poppler.txt")],
            check=True,
        )
        poppler_text = (root / "poppler.txt").read_text(encoding="utf-8", errors="replace")
        report("poppler_pdftotext_layout", poppler_text)

        document = fitz.open(pdf)
        pymupdf_text = "\n".join(page.get_text("text") for page in document)
        report("pymupdf_text", pymupdf_text)
        first_page = document[0]
        print("pymupdf_sorted_text_sample:", repr(first_page.get_text("text", sort=True)[:5000]))
        words = first_page.get_text("words", sort=True)
        page_width = first_page.rect.width
        midpoint = page_width / 2
        print(f"pymupdf_page_geometry width={page_width:.1f} height={first_page.rect.height:.1f} midpoint={midpoint:.1f}")
        for side, predicate in (
            ("left", lambda x: x < midpoint),
            ("right", lambda x: x >= midpoint),
        ):
            grouped = {}
            for word in words:
                x0, y0, x1, y1, token = word[:5]
                if predicate(x0):
                    key = round(y0 / 2) * 2
                    grouped.setdefault(key, []).append((round(x0, 1), token))
            for y, items in sorted(grouped.items()):
                row = " | ".join(token for _, token in sorted(items))
                if any(ch.isdigit() for ch in row) or any(ch in row for ch in "メイショウ阪神競走馬"):
                    print(f"pymupdf_positioned_{side}_row y={y}: {row[:400]}")

        page_dict = first_page.get_text("dict", sort=True)
        raw_page_dict = first_page.get_text("rawdict", sort=True)
        character_items = []
        for block in raw_page_dict.get("blocks", []):
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    for char in span.get("chars", []):
                        x0, y0, x1, y1 = char["bbox"]
                        value = char.get("c", "")
                        if value.strip() and 170 <= y0 <= 310:
                            character_items.append((x0, y0, y1, value))
        print(f"pymupdf_character_geometry_count={len(character_items)}")
        for side, x_min, x_max in (("left", 0, midpoint), ("right", midpoint, page_width)):
            print(f"pymupdf_span_geometry_{side}_begin")
            for block in page_dict.get("blocks", []):
                for line in block.get("lines", []):
                    spans = line.get("spans", [])
                    if not spans:
                        continue
                    x0 = min(span["bbox"][0] for span in spans)
                    x1 = max(span["bbox"][2] for span in spans)
                    y0 = min(span["bbox"][1] for span in spans)
                    y1 = max(span["bbox"][3] for span in spans)
                    if x1 <= x_min or x0 >= x_max or y0 < 100 or y0 > 300:
                        continue
                    line_text = "".join(span.get("text", "") for span in spans)
                    if line_text.strip():
                        print(
                            f"pymupdf_span_{side} bbox=({x0:.1f},{y0:.1f},{x1:.1f},{y1:.1f}) "
                            f"text={line_text[:300]!r}"
                        )
            print(f"pymupdf_span_geometry_{side}_end")

        # Anchor each visual row on the dedicated frame/horse-number cell.
        # Keep this diagnostic-only until every reconstructed row is verified.
        for side, x_min, x_max in (("left", 0, midpoint), ("right", midpoint, page_width)):
            visual_lines = []
            for block in page_dict.get("blocks", []):
                for line in block.get("lines", []):
                    spans = line.get("spans", [])
                    if not spans:
                        continue
                    x0 = min(span["bbox"][0] for span in spans)
                    x1 = max(span["bbox"][2] for span in spans)
                    y0 = min(span["bbox"][1] for span in spans)
                    y1 = max(span["bbox"][3] for span in spans)
                    if x1 <= x_min or x0 >= x_max or y0 < 170 or y0 > 310:
                        continue
                    value = "".join(span.get("text", "") for span in spans)
                    value = value.replace("\n", " ").replace("\x00", "").strip()
                    if value:
                        visual_lines.append((x0, (y0 + y1) / 2, value))
            anchors = []
            for x0, center, value in visual_lines:
                if x0 < x_min + 28 and normalize_frame_horse_cell(value):
                    anchors.append((center, value, normalize_frame_horse_cell(value)))
            anchors.sort()
            rows = [
                {"center": center, "anchor": value, "frame_horse": parsed, "parts": []}
                for center, value, parsed in anchors
            ]
            for x0, center, value in visual_lines:
                if not rows:
                    continue
                nearest = min(rows, key=lambda row: abs(row["center"] - center))
                if abs(nearest["center"] - center) <= 3.2:
                    nearest["parts"].append((x0, value))
            horse_numbers = [row["frame_horse"][1] for row in rows]
            duplicates = sorted({number for number in horse_numbers if horse_numbers.count(number) > 1})
            print(
                f"pymupdf_anchor_rows_{side}_begin count={len(rows)} "
                f"horse_numbers={horse_numbers} duplicate_horse_numbers={duplicates}"
            )
            # Use midpoints between adjacent horse-number anchors as row boundaries.
            # This adapts to the actual row pitch and avoids fixed vertical tolerances.
            for index, row in enumerate(rows):
                previous_center = rows[index - 1]["center"] if index else None
                next_center = rows[index + 1]["center"] if index + 1 < len(rows) else None
                row["top"] = (
                    (previous_center + row["center"]) / 2
                    if previous_center is not None else row["center"] - 3.8
                )
                row["bottom"] = (
                    (row["center"] + next_center) / 2
                    if next_center is not None else row["center"] + 3.8
                )

            for row in rows:
                ordered_parts = sorted(row["parts"])
                assembled = " | ".join(
                    f"x={x0:.1f}:{value}" for x0, value in ordered_parts
                )
                # Diagnostic column buckets based on the official two-column
                # result-sheet geometry. These strings are evidence only; no
                # record is accepted or written by this script.
                offset = x_min
                columns = {
                    "horse_name": (offset + 28, offset + 136),
                    "jockey": (offset + 136, offset + 214),
                    "trainer": (offset + 214, offset + 243),
                    "owner_breeder": (offset + 243, offset + 286),
                    "result": (offset + 286, x_max),
                }
                extracted = {}
                for column, (left, right) in columns.items():
                    fragments = [
                        value for x0, value in ordered_parts
                        if left <= x0 < right
                    ]
                    extracted[column] = "".join(fragments)
                character_extracted = {}
                for column, (left, right) in columns.items():
                    chars = [
                        (x0, value)
                        for x0, y0, y1, value in character_items
                        if left <= x0 < right
                        and y1 > row["top"]
                        and y0 < row["bottom"]
                    ]
                    character_extracted[column] = "".join(
                        value for _, value in sorted(chars)
                    )
                # Compare word-level geometry with character boxes. Word
                # centers are assigned to the anchor-derived row band; this
                # avoids including tall glyph boxes that merely overlap a
                # neighboring row boundary.
                word_extracted = {}
                for column, (left, right) in columns.items():
                    row_words = [
                        (x0, token)
                        for x0, y0, x1, y1, token, *_ in words
                        if left <= x0 < right
                        and row["top"] <= (y0 + y1) / 2 < row["bottom"]
                        and token.strip()
                    ]
                    word_extracted[column] = " ".join(
                        token for _, token in sorted(row_words)
                    )
                frame_no, horse_no = row["frame_horse"]
                print(
                    f"pymupdf_anchor_{side}_row y={row['center']:.1f} "
                    f"frame={frame_no} horse_no={horse_no} "
                    f"row_band=({row['top']:.2f},{row['bottom']:.2f}) "
                    f"raw={row['anchor']!r} fields={extracted!r} "
                    f"char_fields={character_extracted!r} "
                    f"word_fields={word_extracted!r}: {assembled[:700]}"
                )

                # OCR one runner row at a time to avoid neighboring rows and
                # the opposite race column influencing recognition.
                row_clip = fitz.Rect(
                    x_min,
                    max(0, row["center"] - 3.8),
                    x_max,
                    min(first_page.rect.height, row["center"] + 3.8),
                )
                row_image = root / f"jra-row-{side}-{horse_no:02d}.png"
                first_page.get_pixmap(
                    matrix=fitz.Matrix(10, 10),
                    clip=row_clip,
                    alpha=False,
                ).save(row_image)
                row_ocr = subprocess.run(
                    [
                        "tesseract", str(row_image), "stdout",
                        "-l", "jpn", "--psm", "7",
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                )
                print(
                    f"tesseract_runner_row_{side}_horse_{horse_no}: "
                    f"{row_ocr.stdout.strip()!r}"
                )
            print(f"pymupdf_anchor_rows_{side}_end")

        for page_index in (0, 1):
            if page_index < len(document):
                pix = document[page_index].get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                pix.save(f"jra-pdf-pymupdf-page-{page_index + 1}.png")

        # Compare Japanese OCR on a high-resolution raster independently of
        # embedded PDF text. This remains diagnostic-only.
        ocr_image = root / "jra-page-1-300dpi.png"
        first_page.get_pixmap(matrix=fitz.Matrix(4.2, 4.2), alpha=False).save(ocr_image)
        tesseract = subprocess.run(
            ["tesseract", str(ocr_image), "stdout", "-l", "jpn", "--psm", "6"],
            check=True, capture_output=True, text=True,
        )
        ocr_text = tesseract.stdout
        print(
            "tesseract_jpn_psm6:",
            repr("\\n".join(line.strip() for line in ocr_text.splitlines() if line.strip())[:12000]),
        )

        # Isolate the two race-result columns and exclude page headers/footers.
        # Compare block-oriented and sparse-text OCR modes on each crop.
        table_top = 125
        table_bottom = 325
        for side, x0, x1 in (
            ("left", 0, midpoint),
            ("right", midpoint, page_width),
        ):
            crop_path = root / f"jra-page-1-{side}-race-table.png"
            clip = fitz.Rect(x0, table_top, x1, table_bottom)
            first_page.get_pixmap(
                matrix=fitz.Matrix(6, 6),
                clip=clip,
                alpha=False,
            ).save(crop_path)
            for psm in (4, 6, 11):
                result = subprocess.run(
                    [
                        "tesseract", str(crop_path), "stdout",
                        "-l", "jpn", "--psm", str(psm),
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                )
                compact = "\\n".join(
                    line.strip() for line in result.stdout.splitlines()
                    if line.strip()
                )
                print(f"tesseract_jpn_{side}_psm{psm}:", repr(compact[:9000]))

        pdfminer_text = extract_text(str(pdf), laparams=None)
        report("pdfminer_text", pdfminer_text)
        subprocess.run(
            ["pdftoppm", "-f", "1", "-l", "1", "-r", "120", "-png", str(pdf), "jra-pdf-poppler"],
            check=True,
        )
        print(f"PDF pages: {len(document)}")


if __name__ == "__main__":
    main()
