# Multi-source horse-racing data strategy

## Goal

Expand JRA HORSE DATA LAB beyond JRA-only inputs while preserving traceability, lawful use, and strict data quality. The browser app remains the user-facing product; data acquisition and scheduled processing run in GitHub Actions where technically and contractually permitted.

## Source policy

Every imported or derived value must carry:
- source name and source URL or dataset identifier;
- retrieval date/time and, where available, publication date;
- race key (date, venue, race number) and horse key (registration number when verified; otherwise unresolved);
- field-level provenance and a quality/status flag;
- license/terms status and whether automated retrieval is permitted.

Never merge conflicting source values silently. Keep raw source snapshots separate from normalized records. Do not infer horse numbers, horse identities, lap times, workout values, or missing results. A value from a commercial prediction product is a prediction/feature, not an observed race fact.

## Candidate sources and intended use

| Source | Candidate fields/use | Current handling |
|---|---|---|
| JRA official | Official results, race conditions, published lap PDFs, graded-race result PDFs, horse registry | Primary reference source |
| JRA-VAN Data Lab / JV-Data | Historical race records, horse/jockey/trainer masters, workouts, odds, bloodlines, real-time updates | High-priority structured-data candidate. JV-Link is a Windows COM component and Data Lab is a paid service; do not assume it can run in GitHub Actions or on a phone. Evaluate licensed export/bridge options before integration. |
| netkeiba | Race cards, historical results, running positions, odds, horse profiles, workout-related pages where available | Research candidate. Do not scrape or republish until current terms, robots/access rules, and any API/licensing options are verified. |
| SPAIA競馬 | Workout times/ratings, pace and course tendency concepts, historical condition summaries | Use as a feature/reference research source. Do not copy paid/proprietary predictions or bulk content. Seek permission/licensed feed for structured ingestion. |
| 競馬ラボ | Race and horse information; cross-checking field definitions | Reference-only unless permission is obtained. Its FAQ states site articles, photos, data and video may not be copied/reposted. |
| Kaggle and other open-data repositories | Historical result datasets for prototyping, backtests, schema tests and external validation | Evaluate dataset-by-dataset: license, source lineage, coverage, duplicates, update date, and field definitions. Never treat an unverified upload as official truth. |
| Zenodo / academic repositories / GitHub datasets | Research datasets, feature engineering examples, reproducible baselines | Evaluate repository license and provenance individually; use only compatible licenses and retain attribution. |
| Qiita / technical blogs | Parser techniques, OCR, statistical methods, data engineering examples | Code/ideas only after checking each article's license and the original data source; not a source of race facts. |

## Priority implementation order

1. Add a source registry and provenance fields to the normalized schema.
2. Audit existing imported records for source URL, race key, and extraction status.
3. Build source-specific adapters behind a common interface; keep each adapter disabled until its access method and terms are verified.
4. Prototype open historical datasets for schema validation and backtesting, with strict train/test date separation.
5. Investigate licensed structured feeds (especially JRA-VAN) for workouts, odds, horse/jockey/trainer masters.
6. Add independent cross-source reconciliation reports; never overwrite the primary value automatically.
7. Only then connect validated fields to pace, early speed, position, final 3F, workout, track-bias, and first-time-blinkers analysis.

## Required validation gates

- Exact race identity match before comparing rows.
- Horse identity matched by verified registration number where possible; name-only matches remain provisional.
- Units and definitions normalized explicitly (e.g. race-level lap vs individual horse final 3F).
- Duplicate detection and missingness reports per source.
- Chronological holdout for model evaluation; avoid leakage from post-race or future data.
- Report coverage and accuracy by venue, surface, distance, class, and source.
- No automatic import from a source whose terms prohibit it or whose provenance is unknown.

## Immediate next tasks

- Inspect existing repository schema and identify fields already supported versus missing.
- Create a source/field coverage matrix for results, odds, workouts, pace/laps, track bias, horse/jockey/trainer masters, and blinkers.
- Assess Kaggle/open repository candidates one by one for license and provenance.
- Determine whether a user-provided licensed export from JRA-VAN can be ingested without requiring the user to operate a Windows PC.
- Keep OCR horse-number diagnostics separate from this multi-source work; do not alter production OCR based on unvalidated alternatives.
