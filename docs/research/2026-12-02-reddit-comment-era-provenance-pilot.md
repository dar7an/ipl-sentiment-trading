# Season-wide Reddit comment-era provenance pilot: 2016-2026

**Date:** 2026-12-02  
**Scope:** opening-match and playoff-final validated thread containers from the author-era census; bounded Arctic Shift `/api/comments/search` probes only. This is not sentiment ingestion, not a crawler, and not a licensing/deletion-compliance clearance.

## Conservative verdict

**Archived comments are not adequate for causal point-in-time sentiment research across the full 2016-2026 IPL panel.** Do not use this archive sample as causal point-in-time sentiment evidence across the full 2016-2026 IPL panel. Treat any returned comments as bounded surviving-text provenance diagnostics until thread completeness, deletion/edit compliance, and retrieval-lag heterogeneity are independently resolved.

This pilot does **not** change the central scientific findings. At most it sharpens comment-provenance evidence; it does not establish complete thread coverage, original point-in-time text, deletion/edit completeness, usable point-in-time scores, or rights-compliant ingestion.

## Exact denominator and thread selection

| Measure | Count |
|---|---:|
| Opening/final target slots across 11 seasons | 22 |
| Selected validated targets | 20 |
| Excluded target slots | 2 |
| Hypothetical count if every slot validated | 22 |

No benchmark IDs were inputs and no missing row was manually patched. Target slots required exactly one fixture-spine role row, exactly one coverage row in state `validated-thread-observed`, exactly one validated thread/candidate identity, matching spine/candidate hashes, and a valid thread creation timestamp.

| Slot | State | Evidence |
|---|---|---|
| ipl-2016-opening | selected-validated-thread-observed | thread `4e1916`, candidate `224155774274…` |
| ipl-2016-final | selected-validated-thread-observed | thread `4lkhuk`, candidate `c50963a08591…` |
| ipl-2017-opening | selected-validated-thread-observed | thread `63liq6`, candidate `96fbc882f603…` |
| ipl-2017-final | excluded-no-unambiguous-validated-thread | coverage-state-not-validated-thread-observed; validated-thread-identity-not-exactly-one; validated-candidate-identity-not-exactly-one; validated-candidate-row-not-unique; validated-thread-created-utc-missing-or-invalid |
| ipl-2018-opening | selected-validated-thread-observed | thread `8ai1pm`, candidate `691454db7851…` |
| ipl-2018-final | selected-validated-thread-observed | thread `8mhggt`, candidate `732b8b2d1cdb…` |
| ipl-2019-opening | selected-validated-thread-observed | thread `b4je4k`, candidate `f298c246c21b…` |
| ipl-2019-final | selected-validated-thread-observed | thread `bnp3x5`, candidate `540c2d93f373…` |
| ipl-2020-opening | selected-validated-thread-observed | thread `ivrdtv`, candidate `550e7a6a2d26…` |
| ipl-2020-final | selected-validated-thread-observed | thread `jrjwwl`, candidate `276fd59e017c…` |
| ipl-2021-opening | selected-validated-thread-observed | thread `mng5mo`, candidate `f50defe561cf…` |
| ipl-2021-final | selected-validated-thread-observed | thread `q8on8c`, candidate `14b01075848e…` |
| ipl-2022-opening | selected-validated-thread-observed | thread `tonm2n`, candidate `62c808a0fac0…` |
| ipl-2022-final | selected-validated-thread-observed | thread `v0bbgg`, candidate `a7253263a146…` |
| ipl-2023-opening | selected-validated-thread-observed | thread `127lb8q`, candidate `967c68cba33f…` |
| ipl-2023-final | excluded-no-unambiguous-validated-thread | coverage-state-not-validated-thread-observed; validated-thread-identity-not-exactly-one; validated-candidate-identity-not-exactly-one; validated-candidate-row-not-unique; validated-thread-created-utc-missing-or-invalid |
| ipl-2024-opening | selected-validated-thread-observed | thread `1bkyp43`, candidate `70833974f496…` |
| ipl-2024-final | selected-validated-thread-observed | thread `1d10tre`, candidate `9ceef6031aec…` |
| ipl-2025-opening | selected-validated-thread-observed | thread `1jh7dqs`, candidate `0cbca79e7438…` |
| ipl-2025-final | selected-validated-thread-observed | thread `1l2anes`, candidate `eaa5e97f306c…` |
| ipl-2026-opening | selected-validated-thread-observed | thread `1s5z2g9`, candidate `351f8de1f245…` |
| ipl-2026-final | selected-validated-thread-observed | thread `1tsu256`, candidate `7b736d3dd94b…` |

## Request accounting

| Measure | Value |
|---|---:|
| Hard cap | 30 |
| Planned primary requests | 20 |
| Requests attempted | 17 |
| Retry requests | 0 |
| Exploratory probe requests | 0 |
| Minimum spacing policy, seconds | 10.0 |
| Observed minimum start spacing, seconds | 10.000076963999845 |
| Budget exhausted | False |
| Circuit open | consecutive-failure-circuit-open-during-initial-pass |

Pacing was real time-based spacing after success and failure. Retryable HTTP 429/timeout outcomes were deferred behind exponential backoff; persistent failure or hard-cap exhaustion stopped the runner and left explicit missingness. No PullPush or bulk fallback was mixed into the endpoint population.

## Exact request URLs and status evidence

| Seq | Target | Attempt | Status | Outcome | Payloads | Exact URL |
|---:|---|---:|---:|---|---:|---|
| 1 | ipl-2016-opening | 1 | 200 | success-with-payloads | 10 | `https://arctic-shift.photon-reddit.com/api/comments/search?link_id=4e1916&after=2016-04-09+14%3A30%3A31&before=2016-04-09+16%3A30%3A31&limit=10&sort=asc` |
| 2 | ipl-2016-final | 1 | 200 | success-zero-payloads | 0 | `https://arctic-shift.photon-reddit.com/api/comments/search?link_id=4lkhuk&after=2016-05-29+14%3A52%3A14&before=2016-05-29+16%3A52%3A14&limit=10&sort=asc` |
| 3 | ipl-2017-opening | 1 | 200 | success-with-payloads | 10 | `https://arctic-shift.photon-reddit.com/api/comments/search?link_id=63liq6&after=2017-04-05+14%3A30%3A28&before=2017-04-05+16%3A30%3A28&limit=10&sort=asc` |
| 4 | ipl-2018-opening | 1 | 422 | api-timeout | 0 | `https://arctic-shift.photon-reddit.com/api/comments/search?link_id=8ai1pm&after=2018-04-07+14%3A32%3A00&before=2018-04-07+16%3A32%3A00&limit=10&sort=asc` |
| 5 | ipl-2018-final | 1 | 200 | success-with-payloads | 10 | `https://arctic-shift.photon-reddit.com/api/comments/search?link_id=8mhggt&after=2018-05-27+13%3A31%3A32&before=2018-05-27+15%3A31%3A32&limit=10&sort=asc` |
| 6 | ipl-2019-opening | 1 | 422 | api-timeout | 0 | `https://arctic-shift.photon-reddit.com/api/comments/search?link_id=b4je4k&after=2019-03-23+14%3A52%3A50&before=2019-03-23+16%3A52%3A50&limit=10&sort=asc` |
| 7 | ipl-2019-final | 1 | 200 | success-with-payloads | 10 | `https://arctic-shift.photon-reddit.com/api/comments/search?link_id=bnp3x5&after=2019-05-12+14%3A45%3A56&before=2019-05-12+16%3A45%3A56&limit=10&sort=asc` |
| 8 | ipl-2020-opening | 1 | 422 | api-timeout | 0 | `https://arctic-shift.photon-reddit.com/api/comments/search?link_id=ivrdtv&after=2020-09-19+13%3A08%3A05&before=2020-09-19+15%3A08%3A05&limit=10&sort=asc` |
| 9 | ipl-2020-final | 1 | 200 | success-with-payloads | 10 | `https://arctic-shift.photon-reddit.com/api/comments/search?link_id=jrjwwl&after=2020-11-10+13%3A13%3A02&before=2020-11-10+15%3A13%3A02&limit=10&sort=asc` |
| 10 | ipl-2021-opening | 1 | 200 | success-with-payloads | 10 | `https://arctic-shift.photon-reddit.com/api/comments/search?link_id=mng5mo&after=2021-04-09+13%3A30%3A35&before=2021-04-09+15%3A30%3A35&limit=10&sort=asc` |
| 11 | ipl-2021-final | 1 | 200 | success-with-payloads | 10 | `https://arctic-shift.photon-reddit.com/api/comments/search?link_id=q8on8c&after=2021-10-15+14%3A38%3A53&before=2021-10-15+16%3A38%3A53&limit=10&sort=asc` |
| 12 | ipl-2022-opening | 1 | 422 | api-timeout | 0 | `https://arctic-shift.photon-reddit.com/api/comments/search?link_id=tonm2n&after=2022-03-26+13%3A36%3A39&before=2022-03-26+15%3A36%3A39&limit=10&sort=asc` |
| 13 | ipl-2022-final | 1 | 422 | api-timeout | 0 | `https://arctic-shift.photon-reddit.com/api/comments/search?link_id=v0bbgg&after=2022-05-29+14%3A34%3A48&before=2022-05-29+16%3A34%3A48&limit=10&sort=asc` |
| 14 | ipl-2023-opening | 1 | 200 | success-with-payloads | 10 | `https://arctic-shift.photon-reddit.com/api/comments/search?link_id=127lb8q&after=2023-03-31+14%3A21%3A17&before=2023-03-31+16%3A21%3A17&limit=10&sort=asc` |
| 15 | ipl-2024-opening | 1 | 422 | api-timeout | 0 | `https://arctic-shift.photon-reddit.com/api/comments/search?link_id=1bkyp43&after=2024-03-22+14%3A02%3A06&before=2024-03-22+16%3A02%3A06&limit=10&sort=asc` |
| 16 | ipl-2024-final | 1 | 422 | api-timeout | 0 | `https://arctic-shift.photon-reddit.com/api/comments/search?link_id=1d10tre&after=2024-05-26+13%3A59%3A21&before=2024-05-26+15%3A59%3A21&limit=10&sort=asc` |
| 17 | ipl-2025-opening | 1 | 422 | api-timeout | 0 | `https://arctic-shift.photon-reddit.com/api/comments/search?link_id=1jh7dqs&after=2025-03-22+13%3A30%3A55&before=2025-03-22+15%3A30%3A55&limit=10&sort=asc` |

Machine-readable response SHA-256 values, byte sizes, media types, API/transport/JSON errors, rate-limit headers, retry lineage, and pacing sleeps are preserved in `http-request-ledger.jsonl.gz`.

## Overall results

| Measure | Count |
|---|---:|
| Successful requests | 9 |
| Failed requests | 8 |
| Returned payload objects | 80 |
| Derived privacy-minimized comment records | 80 |
| Top-level records | 57 |
| Reply records | 23 |
| Unknown-parent records | 0 |
| Edited records | 0 |
| Deleted/removed records | 7 |
| Records with retrieval time | 80 |
| Records with second retrieval time | 0 |
| Targets endpoint-unavailable | 8 |
| Targets with successful zero-payload fixed windows | 1 |

### HTTP status distribution

| Status | Requests |
|---|---:|
| 200 | 9 |
| 422 | 8 |

### Season retrieval summaries

| Season | Requests | Successes | Payloads | Records | Retrieval times | Second retrievals | Retrieval-lag median seconds |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2016 | 2 | 2 | 10 | 10 | 10 | 0 | 3114562.0 |
| 2017 | 1 | 1 | 10 | 10 | 10 | 0 | 2414071.0 |
| 2018 | 2 | 1 | 10 | 10 | 10 | 0 | 590282.0 |
| 2019 | 2 | 1 | 10 | 10 | 10 | 0 | 4307557.0 |
| 2020 | 2 | 1 | 10 | 10 | 10 | 0 | 11562711.0 |
| 2021 | 2 | 2 | 20 | 20 | 20 | 0 | 11825511.0 |
| 2022 | 2 | 0 | 0 | 0 | 0 | 0 | None |
| 2023 | 1 | 1 | 10 | 10 | 10 | 0 | 892312.0 |
| 2024 | 2 | 0 | 0 | 0 | 0 | 0 | None |
| 2025 | 1 | 0 | 0 | 0 | 0 | 0 | None |
| 2026 | 0 | 0 | 0 | 0 | 0 | 0 | None |

## Negative results and explicit missingness

- Excluded before retrieval: ipl-2017-final (coverage-state-not-validated-thread-observed;validated-thread-identity-not-exactly-one;validated-candidate-identity-not-exactly-one;validated-candidate-row-not-unique;validated-thread-created-utc-missing-or-invalid), ipl-2023-final (coverage-state-not-validated-thread-observed;validated-thread-identity-not-exactly-one;validated-candidate-identity-not-exactly-one;validated-candidate-row-not-unique;validated-thread-created-utc-missing-or-invalid)
- Endpoint/response failures preserved as missingness: ipl-2018-opening (api-timeout), ipl-2019-opening (api-timeout), ipl-2020-opening (api-timeout), ipl-2022-opening (api-timeout), ipl-2022-final (api-timeout), ipl-2024-opening (api-timeout), ipl-2024-final (api-timeout), ipl-2025-opening (api-timeout)
- Targets not requested because the bounded runner stopped: ipl-2025-final, ipl-2026-opening, ipl-2026-final
- Timeout-like failures occurred on 8 request(s); this is not comment absence.

Endpoint unavailability and absence are deliberately distinguished. A successful HTTP 200 with an empty valid data list is the only zero-payload-in-window observation; HTTP 429, timeouts, transport errors, malformed JSON, API errors, and non-success statuses are retrieval missingness.

## Privacy and integrity validation

Offline validation valid: **True**. Compressed artifacts valid: 8/8; privacy scan: no forbidden keys; raw scan: no raw directory; input hash scan: all exact uncompressed hashes match.

No raw comment bodies, author names/IDs, comment IDs, parent IDs, permalinks, raw response bodies, or HMAC keys are committed. Schema field names such as `body` or `author` may occur only as values inside schema-frequency metadata because they describe payload shape; they are not author/content values.

## Limitations

- The fixed window and limit=10 design supports cross-era provenance comparison only; it does not estimate thread-complete sentiment or volume.
- Exactly-at-limit responses are potentially truncated and are never treated as complete windows.
- Archive endpoint window boundary inclusivity is not assumed; intended half-open UTC windows are enforced during transient derivation.
- Response SHA-256 values are integrity evidence for what was retrieved, but raw response bytes are intentionally not committed, so independent byte-level audit requires a fresh equivalent retrieval.
- HMAC tokens are valid only inside this artifact set because the ephemeral key is not retained.
- The pilot does not resolve Reddit licensing, deletion-compliance, private/quarantined-content, or user-content retention constraints.
- Opening/final targets are thread-container samples, not season-wide comment coverage; no central scientific finding is overturned by this bounded probe.

## Machine artifacts

Immutable deterministic-gzip artifacts are under `docs/research/reddit-comment-era-provenance-pilot-2016-2026/` and indexed in `docs/research/artifact-index.jsonl`:

- `input-artifact-manifest.json.gz` — exact compressed-input logical paths, uncompressed SHA-256 values, and sizes
- `target-selection.jsonl.gz` — all 22 denominator slots, including excluded-row evidence
- `validated-targets.jsonl.gz` — privacy-minimized selected thread containers and fixed half-open windows
- `http-request-ledger.jsonl.gz` — exact URLs/queries, statuses, errors, response hashes/sizes/counts, retry lineage, and pacing evidence
- `comment-provenance-records.jsonl.gz` — privacy-minimized per-comment schema/edit/deletion/retrieval/lag/length/hash/VADER/parent-category records
- `target-outcomes.jsonl.gz` — final per-target success/failure/missingness categories
- `season-summaries.jsonl.gz` — season-level schema, payload, composition, deletion/edit, retrieval, and lag summaries
- `summary.json.gz` — overall summary, request accounting, causal assessment, negative results, and limitations
- `artifact-validation.json.gz` — offline integrity/privacy/input-hash validation
