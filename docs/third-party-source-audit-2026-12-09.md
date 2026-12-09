# Third-party horse-racing data source audit (2026-12-09)

This audit distinguishes a public web page/repository from a dataset that is licensed for reuse. A public download is not, by itself, permission to copy, transform, store, or redistribute the underlying records.

## Findings

| Candidate | Observable contents / scale | License and provenance status | Decision |
|---|---|---|---|
| Kaggle: takamotoki / JRA日本中央競馬会 Horse Racing Dataset | Kaggle page describes JRA results, betting odds, lap times and corner passing orders. TURF SCOPE reports use of v1 (2021-08-16), source lineage attributed to netkeiba. | TURF SCOPE reports CC BY 4.0 on the Kaggle dataset, but the original Kaggle dataset card's machine-readable license was not independently confirmed in this audit. Underlying data lineage is attributed to netkeiba; a dataset uploader's license label does not necessarily resolve rights in underlying third-party records. | Hold. Verify original card, license version, attribution, and source rights before download/ingestion. |
| TURF SCOPE archive / methodology | Site reports 140,034 races and 1,875,657 runner rows from 1986-01-05 through 2026-10-25; JRA official PDFs integrated from 2021-08 onward. It describes normalization, substitute horse IDs, historical feature generation and separate preservation of raw blanks/text. | Bulk export and reuse license for its archive are not verified. Site's published data source notes are useful for methodology review but not permission to ingest its data. | Methodology reference only. Do not scrape or bulk-copy. |
| whitedogk/jra-condition-app | README reports 35,982 races and 497,892 runner rows (2016-01-05 through 2026-05-31), based on JRA official result HTML; has a CSV schema for date, course, surface, distance, race, class, finish, horse number/name, jockey, trainer and win payout. | GitHub API metadata returned no declared SPDX license; no LICENSE file detected in repository tree. | Schema/reference only. Do not copy CSV or code. Could independently implement a compatible CSV schema from permitted sources. |
| keibamar/keiba_ai_ver2.0 | Public repository contains venue/year average-frame CSVs and top-three average-frame CSVs for multiple JRA venues and years. | No SPDX license or LICENSE file detected; README is empty. Source lineage for each CSV is not established in the inspected metadata. | Reference only. Do not ingest its CSVs. Its aggregate-frame approach is a candidate feature idea, not verified track-bias truth. |
| matsuzawadaisuke-rgb/jra-history-db | Public repository contains JRA result CSVs for 2025-08-21 to 2026-08-20 and a later short period, plus anomaly summaries. | No SPDX license or LICENSE file detected. | Reference only. Do not ingest or redistribute. |
| Kaggle Horse Racing Prediction competition | Kaggle page exposes train/test CSVs with 227 columns. | Explicitly “Subject to Competition Rules”; user must agree to competition rules to access files. | Not an open reusable data source. Do not integrate. |

## Feature relevance

- Results and payouts: the Kaggle JRA dataset and JRA-condition-app schema are candidates for cross-checking, only after rights are established.
- Lap times and corner positions: Kaggle's dataset description claims these fields; verify column definitions and whether laps are race-level or horse-level before use.
- Track bias: average-frame aggregates can inform a research hypothesis, but must be recomputed against race date, course configuration, surface, distance, going, rail setting, and sample size. A raw frame win rate is not a causal track-bias measure.
- Workouts: none of the inspected candidate datasets establishes a complete, licensed JRA workout history. Keep this as an unresolved data acquisition gap.
- Odds: distinguish pre-race odds snapshots from final odds and payouts. Final odds must not be used as pre-race model inputs.

## Data handling decisions

1. No external CSV from the above repositories has been copied into this project.
2. No source has been approved for automated scraping by this audit.
3. Keep external CSVs in the isolated staging path only after a verified license manifest is provided.
4. Preserve raw rows and field-level provenance; do not silently normalize conflicting records.
5. Never infer horse numbers or horse identity. Use a verified registration number when available; name-only joins remain provisional.
6. Use chronological holdouts and race-date cutoffs to prevent future-result, final-odds, and post-race leakage.

## Sources inspected

- Kaggle dataset page: https://www.kaggle.com/datasets/takamotoki/jra-horse-racing-dataset
- TURF SCOPE data scope and sources: https://keiba-win-net.com/about/data
- Kaggle competition dataset: https://www.kaggle.com/competitions/horse-racing-prediction/data
- JRA condition app repository: https://github.com/whitedogk/jra-condition-app
- keibamar repository: https://github.com/keibamar/keiba_ai_ver2.0
- JRA History DB repository: https://github.com/matsuzawadaisuke-rgb/jra-history-db

Audit date: 2026-12-09. License checks are based on visible repository metadata and pages at audit time; absence of a detected license is not a legal determination, but it is a reason not to reuse the files.
