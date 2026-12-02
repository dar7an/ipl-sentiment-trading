# Cricsheet IPL provenance ingestion coverage, 2016-2026

This is a coverage and provenance prototype, not an empirical odds or sentiment dataset.
Missing values remain absent; no ball clock, odds print, comment, timestamp, or match statistic is imputed.

## Immutable source artifact

- Source URL: `https://cricsheet.org/downloads/ipl_json.zip`
- Retrieval time: `2026-12-02T16:03:49+00:00`
- SHA-256: `46ff2f5e41147510a55502e52ea8761b216a319974cad907d6ff2d8c2d4be495`
- Bytes: 5214168
- Zip entries: 1245; JSON match files: 1243
- README declaration: 1243 IPL matches
- Data versions observed: 1.3.0
- LICENSE.txt present: yes
- Delivery keys observed: `actual_delivery`, `batter`, `bowler`, `extras`, `non_striker`, `replacements`, `review`, `runs`, `wickets`
- Time-like delivery keys observed: none
- Files with `info.missing`: 0

Data attribution: Cricsheet, Open Data Commons Attribution License (ODC-By);
see `LICENSE.txt` in the immutable archive and <https://cricsheet.org/licensing/>.

## Coverage denominator caveat

Prototype structural denominator inferred inside the immutable Cricsheet artifact: league numbers are expected through 56 for 2016-2021 and through 70 for 2022-2026, plus four canonical playoff keys. This is not an independent official season denominator and must be replaced when one is validated.

## Season coverage summary

| Season | Label(s) | Dates observed | Denominator | Files | Missing league numbers | Structure observed | Ball-by-ball clock-quarantined | Odds observed | Sentiment text observed |
|---:|---|---|---:|---:|---|---:|---:|---:|---:|
| 2016 | 2016 | 2016-04-09 to 2016-05-29 | 60 (inference) | 60 | none | 60/60 | 60/60 | 0/60 | 0/60 |
| 2017 | 2017 | 2017-04-05 to 2017-05-21 | 60 (inference) | 59 | 29 | 59/60 | 59/60 | 0/60 | 0/60 |
| 2018 | 2018 | 2018-04-07 to 2018-05-27 | 60 (inference) | 60 | none | 60/60 | 60/60 | 0/60 | 0/60 |
| 2019 | 2019 | 2019-03-23 to 2019-05-12 | 60 (inference) | 60 | none | 60/60 | 60/60 | 0/60 | 0/60 |
| 2020 | 2020/21 | 2020-09-19 to 2020-11-10 | 60 (inference) | 60 | none | 60/60 | 60/60 | 0/60 | 0/60 |
| 2021 | 2021 | 2021-04-09 to 2021-10-15 | 60 (inference) | 60 | none | 60/60 | 60/60 | 0/60 | 0/60 |
| 2022 | 2022 | 2022-03-26 to 2022-05-29 | 74 (inference) | 74 | none | 74/74 | 74/74 | 0/74 | 0/74 |
| 2023 | 2023 | 2023-03-31 to 2023-05-29 | 74 (inference) | 74 | none | 74/74 | 74/74 | 0/74 | 0/74 |
| 2024 | 2024 | 2024-03-22 to 2024-05-26 | 74 (inference) | 71 | 63,66,70 | 71/74 | 71/74 | 0/74 | 0/74 |
| 2025 | 2025 | 2025-03-22 to 2025-06-03 | 74 (inference) | 74 | none | 74/74 | 74/74 | 0/74 | 0/74 |
| 2026 | 2026 | 2026-03-28 to 2026-05-31 | 74 (inference) | 74 | none | 74/74 | 74/74 | 0/74 | 0/74 |

## Explicit missingness and quarantine

- `726` ball-by-ball observations carry an active missing-event-time quarantine for clock-ordered replay because Cricsheet has no delivery clock.
- `2198` missingness records are persisted: league-number gaps visible in the archive are `source-not-found`; odds and sentiment absences are `not-collected`, not claims that the sources lack data.
- No paid data was ingested.

## Access limitations

- Scripted retrieval can fail closed when Cricsheet returns an access-verification HTML response; the ingester validates zip bytes and never treats interstitial HTML as data.
- Cricsheet supplies date-only match dates and no per-delivery wall-clock times; ball-by-ball use for clock-ordered replay is quarantined rather than repaired.
- Candidate match denominators are inferred structural denominators, not independently verified official season manifests.
- No historical odds or social sentiment are ingested by this prototype.
