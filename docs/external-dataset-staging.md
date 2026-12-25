# External dataset staging

## Why this is a staging path, not a production importer

External race datasets can have different definitions, incomplete race keys, synthetic horse IDs, changed age conventions, and uncertain source lineage. This repository therefore stores imported third-party data in a separate sidecar first. It is never automatically merged into `data/race_results.json`.

## Candidate dataset: Kaggle JRA Horse Racing Dataset

- Dataset page: https://www.kaggle.com/datasets/takamotoki/jra-horse-racing-dataset
- The Kaggle description identifies results, odds, lap times, and corner passing orders.
- A third-party downstream site reports a CC BY 4.0 label for a dataset with this name, but that is not proof of the original Kaggle dataset's current license or the rights to the underlying source data.
- **Current decision: do not ingest yet.** Verify the original dataset card's license, version, attribution requirements, source lineage, and whether the included data may be used in this project.
- Kaggle competition datasets can be subject to competition rules rather than an open license; do not treat a notebook's Apache license as the dataset's license.

## Source registry

`data/source_registry.json` records candidate sources and their review status. Null means not verified, not permission.

## Staging a permitted CSV

1. Review the dataset's own license and source lineage.
2. Create a manifest JSON with `approved_for_ingestion: true`, the source URL, license name, and license URL. Only set approval after verifying that the project may use the data.
3. Create an explicit CSV-header-to-normalized-field mapping JSON. Required normalized fields are `date`, `track`, `race_number`, `horse_number`, and `horse_name`.
4. Run:

```bash
python scripts/stage_external_csv.py --csv input.csv --mapping mapping.json --manifest manifest.json --output data/external_staging/example.json
```

The tool rejects missing or malformed race identity, non-ASCII or out-of-range horse numbers, and duplicate runner identities. It does not infer values. Accepted rows retain the raw CSV row, field mapping, source URL, license, retrieval time, and source row number. All staged rows remain `external_staged_unverified` until cross-source validation.

## Validation before analysis

- Match by exact date, venue, race number, horse number, and horse name.
- Keep source conflicts and missing values visible; never overwrite official records.
- Treat synthetic dataset horse IDs as source-local identifiers unless independently verified.
- Separate race-level lap times from individual horse final 3F values.
- Exclude future/post-race fields from pre-race model features to prevent leakage.
- Report coverage and mismatch rates by venue, surface, distance, class, and year.
