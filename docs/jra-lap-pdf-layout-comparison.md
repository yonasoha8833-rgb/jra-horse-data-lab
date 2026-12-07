# JRA individual-lap PDF layout comparison

## Scope

This document records two diagnostic-only reference PDFs. It does not authorize OCR values for production import. Coordinates are calibrated per source layout; never reuse one PDF's crop coordinates on another layout merely because both pages are A4.

## Reference A: Tokyo Japan Cup

- Source: `https://www.jra.go.jp/datafile/seiseki/laptime/2026/lap_2026-05tokyo08_12.pdf`
- Calibrated reference raster: 1464 x 1035
- Horse rows: 18
- Split-lap fields: 12
- Grid profile: `REFERENCE_COLUMNS` in `scripts/jra_individual_lap_grid.py`
- Coordinate scope: this reference PDF only

## Reference B: Chukyo Champions Cup

- Source: `https://www.jra.go.jp/datafile/seiseki/laptime/2026/lap_2026-04chukyo02_11.pdf`
- PDF SHA-256: `b9fcf8f83eebb19f1bcf1a44374193031e223c2448c0e54b8976a5757ccf2ab5`
- PDF metadata: 2 pages, A4 landscape, 841.89 x 595.28 pt
- Raster used for visual inspection: 7016 x 4961
- Visible horse rows: 16
- Visible split-lap fields: 9 (200m through 1800m)
- Direct Poppler layout text extraction: empty (2 bytes)
- OCR: PSM 4, 6, and 11 all emitted text, but the outputs contain visible recognition and alignment errors. They are diagnostic text only.
- Coordinate scope: not yet calibrated. Do not apply Tokyo's 18-row / 12-lap grid to this page.

## OCR observations

The Chukyo image visibly contains separate columns for finish order, horse number, horse name, nine split laps, official finish time, first 3F, passage at 1000m, last 4F, official last 3F, last 2F, and speed references. There is also a blank gutter between the 1800m split and the official summary fields.

The page footer explicitly distinguishes official finish time, last 3F and race lap times from other tracking-system reference values, which may contain error. Preserve that distinction in field metadata and downstream analysis.

The OCR previews show that a text-producing OCR run is not equivalent to a correctly aligned table extraction. Examples include malformed horse numbers and horse names, missing cells, and values shifted between columns. Do not infer a horse number or lap value from row order, horse name, another OCR mode, or an external result. An external result may be stored as separate corroborating evidence only.

## Shared implementation rule

The cell OCR engine may be shared, but each calibrated page profile must provide its own:
- reference raster dimensions and aspect-ratio checks;
- row count and vertical row boundaries;
- named, ordered, non-overlapping column regions;
- explicit excluded gutters;
- expected lap-field count and distance labels.

Before a Chukyo profile is used, measure its cell boundaries from the rendered source image and add independent geometry tests. Until then, Chukyo remains an image/OCR diagnostic sample and is not fed into the Tokyo cell parser.

## Safety

- No production import from either probe.
- No guessed or auto-filled horse numbers or lap values.
- No relaxation of existing validation.
- OCR candidates, external-source evidence, and human review decisions remain separate.
- A successful workflow or high OCR confidence does not establish correctness.
