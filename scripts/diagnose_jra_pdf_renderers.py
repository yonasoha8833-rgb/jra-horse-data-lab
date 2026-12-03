"""Compare PDF text extraction and rendering engines on a JRA official sample."""
from __future__ import annotations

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
        # Inspect positioned text on the first result page. Some JRA PDFs expose
        # each Japanese glyph as a separate text span; word coordinates retain
        # the table's actual row and column geometry.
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
        # Inspect PyMuPDF's native block/line/span geometry before attempting
        # any row reconstruction. Keep this diagnostic-only: no values are
        # merged or sent to the production importer.
        page_dict = first_page.get_text("dict", sort=True)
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

        # Reassemble text fragments by vertical bbox overlap, not center
        # distance. JRA tables place some small-font fields (e.g. weight) up to
        # ~2pt above/below the horse-name baseline while adjacent runner rows
        # remain separated by a visible vertical gap. This remains diagnostic-
        # only: no values are parsed or accepted by the production importer.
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
                    value = "".join(span.get("text", "") for span in spans).replace("\\n", " ")
                    if value.strip():
                        visual_lines.append((y0, y1, x0, value.strip()))
            visual_lines.sort(key=lambda item: ((item[0] + item[1]) / 2, item[2]))
            rows = []
            for y0, y1, x0, value in visual_lines:
                center = (y0 + y1) / 2
                target = next(
                    (
                        row
                        for row in reversed(rows)
                        if min(y1, row["y1"]) - max(y0, row["y0"]) >= 0.5
                    ),
                    None,
                )
                if target is None:
                    rows.append({"y0": y0, "y1": y1, "center": center, "parts": [(x0, value)]})
                else:
                    target["parts"].append((x0, value))
                    target["y0"] = min(target["y0"], y0)
                    target["y1"] = max(target["y1"], y1)
                    target["center"] = (target["y0"] + target["y1"]) / 2
            print(f"pymupdf_visual_rows_{side}_begin")
            for row in rows:
                assembled = " | ".join(value for _, value in sorted(row["parts"]))
                print(f"pymupdf_visual_{side}_row y={row['center']:.1f}: {assembled[:500]}")
            print(f"pymupdf_visual_rows_{side}_end")

        for page_index in (0, 1):
            if page_index < len(document):
                pix = document[page_index].get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                pix.save(f"jra-pdf-pymupdf-page-{page_index + 1}.png")

        pdfminer_text = extract_text(str(pdf), laparams=None)
        report("pdfminer_text", pdfminer_text)

        subprocess.run(
            ["pdftoppm", "-f", "1", "-l", "1", "-r", "120", "-png", str(pdf), "jra-pdf-poppler"],
            check=True,
        )
        print(f"PDF pages: {len(document)}")


if __name__ == "__main__":
    main()
