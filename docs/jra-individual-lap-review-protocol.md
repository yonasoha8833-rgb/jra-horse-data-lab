# JRA individual-lap OCR review protocol

## Purpose

Keep OCR output, independent source checks, and human decisions separate. This protocol is diagnostic only. A review record does not authorize production import.

## Required record fields

Each reviewed cell must have a separate append-only record with:

- `source_pdf_url`: official JRA PDF URL
- `source_sha256`: SHA-256 of the downloaded PDF
- `row_index` and `field`: 1-based horse row and field name
- `crop_path`: diagnostic crop path
- `ocr_candidates`: every material OCR candidate, including confidence and preprocessing family
- `external_source_check`: `not_checked`, `confirmed`, or `conflict`
- `external_source_url`: official independent source, when checked
- `external_source_value`: value shown by that source
- `human_review_status`: `pending`, `confirmed`, or `rejected`
- `human_reviewer`, `reviewed_at`, and `review_note`: required for a human decision
- `production_eligible`: must remain `false` in this diagnostic workflow

Never overwrite OCR candidates with a reviewed value. Store a decision as a separate record. A source cross-check is not a human review, and neither changes the raw OCR.

## Example: row 13 horse number

Source PDF: https://www.jra.go.jp/datafile/seiseki/laptime/2026/lap_2026-05tokyo08_12.pdf

- Diagnostic row: 13
- Horse name printed in the PDF crop: エシカルダイヤモンド
- OCR families disagree: some attempts return `13`, while other attempts return `18`
- Independent JRA result page: https://jra.jp/datafile/seiseki/g1/jc/result/jc2026.html
- The official JRA result lists エシカルダイヤモンド as horse number `18` (13th place).
- External source check: `confirmed`, value `18`
- Human review status: `pending` (no human sign-off recorded here)
- Production eligibility: `false`

This resolves the factual horse-number lookup for this sample row through an independent official source. It does not resolve the OCR algorithm disagreement: the OCR family split remains a diagnostic failure and must remain visible in metrics.

## Release rule

Do not use a value in production solely because it appears in one OCR attempt, wins a visual comparison, or is corroborated in this one sample. Production use requires the normal race/runner identity checks and a separately documented approval policy. Never infer missing values or weaken validation.


## Separate external-source evidence artifact

The diagnostic workflow also emits `external_source_evidence.json`. It records the independent JRA official result-page check for the fixed sample row 13 (horse number 18) separately from OCR candidates and the human-review templates. The record is explicitly limited to this sample; `human_review_status` remains `pending`, and `production_eligible` remains `false`. This corroboration does not change the horse-number OCR family ambiguity or its benchmark metrics.
