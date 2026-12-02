# Reddit/Arctic Shift all-season opening/final benchmark census

**Date:** 2026-12-02  
**Scope:** opening and final benchmark threads for IPL seasons 2016-2026 only. This is not full-match sentiment coverage.

## Result

A bounded live census used **22 targeted Arctic Shift `posts/search` requests** (one per opening/final benchmark target; cap 30). Across the full structural denominator of **730 matches**, **708 rows remain explicitly not scanned**.

| Outcome | Targets |
|---|---:|
| Canonical benchmark thread rediscovered | 13/22 |
| Candidate(s) observed but conservatively unvalidated | 7/22 |
| Scan failed with HTTP 422 | 2/22 |

| Season | Opening | Final | Interpretation |
|---:|---|---|---|
| 2016 | unvalidated candidates | unvalidated candidates | benchmark IDs appeared, but legacy titles lack sufficient structural validation; final also has a duplicate/alternate candidate |
| 2017 | unvalidated candidates | unvalidated candidates | benchmark IDs appeared, but title structure is legacy/insufficient |
| 2018 | unvalidated candidates | unvalidated candidates | benchmark IDs appeared, but title structure is legacy/insufficient |
| 2019 | unvalidated candidate | scan failed (HTTP 422) | incomplete benchmark validation |
| 2020 | canonical | scan failed (HTTP 422) | partial coverage |
| 2021 | canonical | canonical | opening/final benchmark coverage |
| 2022 | canonical | canonical | opening/final benchmark coverage |
| 2023 | canonical | canonical | opening/final benchmark coverage |
| 2024 | canonical | canonical | opening/final benchmark coverage; the final succeeded in this run after failing in the smaller pilot |
| 2025 | canonical | canonical | opening/final benchmark coverage |
| 2026 | canonical | canonical | opening/final benchmark coverage |

Machine-readable artifacts are preserved in [`reddit-thread-census-all-season-benchmarks/`](reddit-thread-census-all-season-benchmarks/): targets, probes, candidates, structural denominators, coverage rows, missingness rows, and the summary JSON. Probe records preserve retrieval timestamps, endpoints, statuses, and response hashes. Raw response bodies are not retained.

## Interpretation

This improves the evidence for **thread-container existence** in later seasons, especially 2021-2026. It does not establish complete match-thread coverage, comment completeness, comment availability at event time, licensing retention rights, or point-in-time upvotes. The 2016-2018 legacy-title scans show why simple benchmark-ID rediscovery is not enough: conservative validation keeps them unvalidated rather than manufacturing certainty.

No comment bodies were ingested and no sentiment analysis was run.

## Limitations

1. Only opening and final benchmark targets were scanned; 708/730 denominator rows are explicitly `not-scanned`.
2. Scan windows are audit-derived parameters, not independently verified scheduled start instants.
3. Arctic Shift inherits pre-2023-03 data from Pushshift and has no completeness guarantee.
4. Alternate subreddits, deleted/private content, and threads missing from the archive are outside coverage.
5. Thread scores and comment counts are mutable archive-time diagnostics, not point-in-time measurements.
6. Reddit user-content licensing and deletion obligations remain unresolved for long-term corpus retention.
