# External racing-data source license audit — 2026-12-19

## Purpose

This project may evaluate non-JRA sources to improve historical race coverage, pace/lap analysis, horse-level last-3F data, training data, and race-class coverage. A source being publicly viewable does **not** mean its records may be automatically collected, stored in this repository, or redistributed through GitHub Pages.

This document records a conservative, point-in-time review. It is not legal advice and does not replace written permission or a provider's current terms.

## Source decisions

| Source | Publicly stated conditions reviewed | Project decision |
|---|---|---|
| netkeiba | Its terms restrict use of service data beyond private use without approval. Its support FAQ says scraping that causes service disruption may result in access restrictions. | Do not scrape or copy records into GitHub Actions, repository files, or the public site. Seek written permission or a data license first. |
| 競馬ラボ | Its FAQ says site articles, photos, data, and videos may not be copied, reprinted, or lent. Its terms also prohibit service-disrupting and rights-infringing conduct. | Do not scrape or store its records. Use only links/citations for human reference unless written permission is obtained. |
| SPAIA競馬 | Its terms state that service content may only be used within the provider's permitted scope and prohibit unauthorized copying, transmission, transfer, secondary use, commercial use, and modification. | Do not scrape or store its records. Ask the provider about a licensed data/API arrangement. |
| Kaggle datasets | Each dataset has its own owner, provenance, and license; platform availability alone is not a grant to redistribute all included data. | Evaluate one dataset at a time. Require a visible license, provenance, permitted derivative use, and redistribution terms before ingestion. |
| JRA-VAN / JV-Link | A supported structured-data route may be more appropriate than scraping consumer-facing pages, but access and downstream display/storage rights depend on the applicable product terms. | Treat as a candidate only after the exact product license and permitted use are confirmed. The current adapter does not connect to JV-Link or fetch data. |
| JRA official pages | Existing project importers use public result pages/PDFs, but automated retrieval is subject to access restrictions and source availability. | Keep the current cautious importer, cooldowns, provenance, and fail-closed validation. Do not bypass HTTP 403 or other access controls. |

## Mandatory gates before a third-party dataset is used

1. Record the provider, dataset/product name, canonical source URL, retrieval date, and exact license/terms version.
2. Confirm that automated retrieval is permitted. Do not bypass login, CAPTCHA, rate limits, HTTP 403, or other technical controls.
3. Confirm whether local processing, derived statistics, persistent storage, public display, and redistribution are each permitted. These are separate permissions.
4. Keep records in external staging with license_status=review_required until the permitted use is documented. Use restricted or unknown when appropriate.
5. Never promote data to production merely because the page is publicly accessible.
6. Require exact race identity and horse identity evidence. A race key must match date, JRA course, and race number. Horse matching must use an exact registration number where available, otherwise exact normalized name plus horse number. Ambiguous, incomplete, or conflicting matches remain quarantined.
7. Preserve source values and provenance. Do not overwrite official JRA fields with third-party values. Keep disagreements as explicit conflicts.
8. Exclude obstacle races from all production data and analytics.

## Current implementation boundary

- external_data_staging.py validates provenance and records and creates match/coverage reports; it does not merge external records into official production records.
- license_status=approved is not a substitute for a recorded license review. Approval must be based on documented rights for the intended operation.
- No source-specific scraper for netkeiba, 競馬ラボ, or SPAIA is authorized by this audit.
- The JV-Link adapter is a file adapter only; it does not retrieve licensed data automatically.

## References reviewed

- netkeiba terms: https://www.netkeiba.com/info/kiyaku.html
- netkeiba scraping/access-limit FAQ: https://support.keiba.netkeiba.com/hc/ja/articles/39720493823129-%E3%83%87%E3%83%BC%E3%82%BF%E3%83%99%E3%83%BC%E3%82%B9%E3%81%AE%E9%96%B2%E8%A6%A7%E3%81%8C%E3%81%A7%E3%81%8D%E3%81%AA%E3%81%84-%E9%80%9A%E4%BF%A1%E5%88%B6%E9%99%90%E3%81%8C%E3%81%8B%E3%81%8B%E3%81%A3%E3%81%9F-%E3%82%B9%E3%82%AF%E3%83%AC%E3%82%A4%E3%83%94%E3%83%B3%E3%82%B0%E3%81%AB%E3%81%A4%E3%81%84%E3%81%A6
- 競馬ラボ terms: https://www.keibalab.jp/info/agreement.html
- 競馬ラボ FAQ (data copying/reprinting): https://www.keibalab.jp/info/faq.html
- SPAIA競馬 terms: https://spaia-keiba.com/terms


## Additional review: JRA-VAN and Kaggle (2026-12-19)

### JRA-VAN / JV-Link: not suitable for public-page data delivery under an ordinary Data Lab. contract

The published JRA-VAN terms restrict use of information obtained through the service to the subscriber's personal/private use and prohibit publication, internet transmission, redistribution, or allowing third parties to use it. The JRA-VAN developer announcement dated 2026-07-06 further says that providing JV-Link data to end users through an app/service, including commercial delivery, is secondary redistribution and cannot be done under an ordinary Data Lab. contract; it points to a separate JRA commercial-use contract (JRADB).

**Decision:** Do not connect JV-Link data to this public GitHub Pages application or commit JV-Link records to the repository under an ordinary Data Lab. contract. Treat JRADB as a formal inquiry route only; do not assume eligibility, cost, or approval. The existing file adapter remains disconnected from JV-Link.

An official JRA-VAN posting guideline allows certain user-generated posts under defined rules, but explicitly says data obtained through JV-Link cannot be posted. That guideline is not permission to redistribute raw data through this application.

### Kaggle: platform license field is necessary but not sufficient

Kaggle's own dataset documentation lets publishers select a dataset license and explains the available license types. Kaggle's community guidelines also say datasets must not misrepresent or violate the license or other terms of their source.

The identified takamotoki JRA dataset is described in a third-party GitHub project as having been scraped from netkeiba. The Kaggle dataset landing page did not expose a verifiable license or original-source permission in the public page content reviewed here. Therefore neither its presence on Kaggle nor a permissive license shown on a downstream notebook proves that the underlying race records may be copied into this repository or redistributed.

**Decision:** Do not ingest the takamotoki dataset unless the dataset's own current data card provides a verifiable license and the publisher can establish rights to license the underlying source records. A notebook's Apache 2.0 code license does not license its input dataset.

A recent independent note describes additional Japan racing datasets and claims some are CC0/CC BY, but it does not provide enough primary dataset links and per-dataset rights evidence to approve any of them. Keep these as research leads only; no records are approved for ingestion.

### Practical consequence for this project

- Publicly viewable third-party pages are not treated as machine-readable open data.
- No netkeiba-derived Kaggle dataset or JV-Link raw data is added to GitHub Pages at this stage.
- Continue to use third-party sites as human research references only where their terms permit.
- Prioritize datasets with a primary publisher, explicit license, source provenance, and permission for the intended storage and public-display use.

Review again before any ingestion because terms and service features can change.


### Named candidate for follow-up: Japan Horse Racing Data 2010–2025

A secondary research note published in December 2026 names a dataset attributed to Noriyuki Furukawa as “Japan Horse Racing Data 2010-2025” and describes it as CC0. The note does not provide a primary dataset-card URL, a versioned license record, or evidence that the publisher controls rights to every underlying source field. A separate dataset roundup also describes broad coverage, but is likewise secondary evidence.

**Decision:** Add this as the next dataset to investigate, not as an approved input. Before downloading or staging records, locate the original publisher's dataset card and verify (a) the exact dataset version and license, (b) the provenance of race-result, odds, passing-order, and last-3F fields, and (c) the rights to publicly store and display the records or derived outputs. If any element is unclear, keep the source at review_required and do not ingest it. The claimed CC0 status in a secondary article is not sufficient approval.

Research lead: https://note.com/makomi10969/n/n2e1f26458800
