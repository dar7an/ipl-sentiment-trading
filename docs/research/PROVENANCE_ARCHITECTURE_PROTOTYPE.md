# Provenance-first multi-season architecture prototype

Date: 2026-12-02  
Branch: `devin/1796222428-provenance-architecture`  
Status: architecture prototype, not an empirical multi-season dataset

## Executive result

A small additive prototype now defines the contracts needed to build season panels without inventing missing history: source manifests, immutable artifacts, raw observations, field-level timestamp semantics, quarantine decisions, missingness records, explicit season denominators, derived records, and per-match coverage panels. The implementation is in `src/ipl_sentiment_trading/provenance/`; tests are in `tests/test_provenance_panel.py` and use synthetic fixtures only.

The public-source review supports a narrow conclusion: Cricsheet can supply strong ball-by-ball structure for most of IPL 2016-2026, but not per-delivery wall-clock times; zero-cost historical odds recovery is plausible only through Betfair Basic after authenticated package access and match-market joining validation; The Odds API cannot be used under the no-paid-cost constraint; point-in-time weighted Reddit sentiment is not recoverable retrospectively because scores are mutable and deletion/edit state is incompletely preserved.

## What was implemented

- `schemas.py` — explicit provenance contracts:
  - `SourceManifest`
  - `ArtifactRef`
  - `RawObservation`
  - `TemporalProvenance` and `FieldProvenance`
  - `DerivedRecord`
  - `QuarantineDecision`
  - `MissingnessRecord`
  - `MatchCoverageDenominator`
- `manifests.py` — source manifests for Cricsheet, Betfair Historical Basic, The Odds API historical data, Reddit's Data API, and Arctic Shift.
- `panel.py` — offline season-panel builder:
  - requires an explicit match denominator;
  - rejects observations outside that denominator;
  - partitions supplied observations into eligible, quarantined, and absent;
  - emits generated missingness only as metadata with `UNEXPLAINED_ABSENCE` and `UNKNOWN` confidence;
  - never manufactures an odds print, comment, score, timestamp, or cricket statistic;
  - renders a per-match Markdown coverage report.
- `tests/test_provenance_panel.py` — synthetic-only tests covering manifest validity, denominator validation, retrospective-score quarantine, missingness behavior, out-of-denominator rejection, hash computation, and report rendering.

No files under `data/`, `archive/`, or `examples/` were edited. `README.md` and `docs/research/RESEARCH_LEDGER.md` were not edited.

## Source-validation evidence

### Verified facts

| Source | Verified fact | Evidence |
|---|---|---|
| Cricsheet | IPL JSON download is public and ODC-By licensed. The inspected archive had 1,243 JSON files, all format version 1.3.0. | <https://cricsheet.org/downloads/> plus direct zip inspection |
| Cricsheet | JSON `dates` are date-only. Delivery objects contain cricket fields such as batter/bowler/runs/wickets but no wall-clock or date field. | <https://cricsheet.org/format/json/> plus inspection of all delivery keys |
| Cricsheet | `meta.created` and `meta.revision` describe the data file version, not the researcher's retrieval time. | <https://cricsheet.org/format/json/> |
| Betfair | Historical Stream API data is documented back to 2016, includes cricket, and has timestamped odds. Basic is free, one-minute granularity, no volume; Advanced/Pro are paid finer-grained tiers. | <https://betfair-datascientists.github.io/modelling/dataSources/> |
| Betfair | Betfair documentation says Pro-level files are required for robust simulations/backtesting across a series of markets. Stream files omit match score, competition id, and race type. | <https://betfair-datascientists.github.io/data/historicStreamFiles/> |
| The Odds API | Historical odds are paid-plan only. IPL historical coverage is documented from `2020-09-18T11:55:00Z`. Featured-market snapshots were 10-minute before September 2022 and 5-minute afterward. | <https://www.the-odds-api.com/historical-odds-data/> and <https://www.the-odds-api.com/sports/cricket-odds.html> |
| The Odds API | A historical query returns the closest snapshot at or before the requested time; request time, snapshot time, and bookmaker `last_update` are distinct semantics. | <https://www.the-odds-api.com/historical-odds-data/> |
| Reddit | User Content remains user-owned; the API license is purpose-limited and revocable. Data beyond the approved use case must be deleted. | <https://redditinc.com/policies/data-api-terms> |
| Pushshift | Current API access is moderator-oriented and requires an application describing moderation activities. | <https://api.pushshift.io/guide> |
| Arctic Shift | Archive documentation says `retrieved_on` was added for 2023-04+ dumps; from 2023-11+ mutable score/count fields may be updated in a second retrieval roughly 36 hours later; deletion/edit state is represented in `_meta`. | <https://github.com/ArthurHeitmann/arctic_shift/blob/master/file_content_explanations.md> |
| Arctic Shift | The API explicitly has no uptime or performance guarantee. | <https://github.com/ArthurHeitmann/arctic_shift/blob/master/api/README.md> |

### Direct source inspection performed here

The public Cricsheet archive was downloaded once, at no cost, for structural inspection only. It was not committed to the repository.

- URL: `https://cricsheet.org/downloads/ipl_json.zip`
- Size: 5,214,168 bytes
- SHA-256: `46ff2f5e41147510a55502e52ea8761b216a319974cad907d6ff2d8c2d4be495`
- Entries: 1,245 including `README.txt` and `LICENSE.txt`; 1,243 match JSON files
- Across the inspected IPL files, no delivery key contained `time` or `date`; observed delivery keys were `actual_delivery`, `batter`, `bowler`, `extras`, `non_striker`, `replacements`, `review`, `runs`, and `wickets`.
- No inspected match in the target range omitted `players` or `registry`.
- No `info.missing` entries were present in the archive, so absent matches are not self-described by Cricsheet.

Small metadata-only Arctic Shift API spot checks were also performed. They did not retrieve comment bodies. One 2019 thread record had `retrieved_on` months after creation; one 2025 thread record had `retrieved_on` seconds after creation while already reporting hundreds of comments, consistent with later merging of mutable count fields. Several other queries returned HTTP 422 timeout responses. This is evidence for provenance risk and API unreliability, not evidence of season-wide coverage.

### Inference, not verified fact

- Because Betfair documents cricket Stream recordings back to 2016, IPL markets may be recoverable for all eleven seasons. Actual IPL market existence, market type, in-play coverage, and event joining were not verified because access requires authenticated package selection.
- Cricsheet's file count is evidence of files present, not an official season denominator. Missing match numbers suggest gaps, but the denominator must come from an independent season manifest.
- Arctic Shift/Pushshift-derived records before 2023-04 may often have been ingested near-contemporaneously, but retrieval-time coverage is heterogeneous. Arctic Shift does not normalize or add `retrieved_on` to those older records; one 2019 API spot-check record did contain it, so presence and meaning must be validated field by field rather than assumed.

## Cricsheet target-season inspection

| IPL season requested | Cricsheet season label | Files observed | Date range observed | Notable structural finding |
|---:|---|---:|---|---|
| 2016 | `2016` | 60 | 2016-04-09 to 2016-05-29 | League match numbers 1-56 plus four playoff entries observed |
| 2017 | `2017` | 59 | 2017-04-05 to 2017-05-21 | League match number 29 absent |
| 2018 | `2018` | 60 | 2018-04-07 to 2018-05-27 | No match-number gap detected |
| 2019 | `2019` | 60 | 2019-03-23 to 2019-05-12 | No match-number gap detected |
| 2020 | `2020/21` | 60 | 2020-09-19 to 2020-11-10 | Label is `2020/21` even though all observed dates are in 2020 |
| 2021 | `2021` | 60 | 2021-04-09 to 2021-10-15 | No match-number gap detected |
| 2022 | `2022` | 74 | 2022-03-26 to 2022-05-29 | No match-number gap detected |
| 2023 | `2023` | 74 | 2023-03-31 to 2023-05-29 | No match-number gap detected |
| 2024 | `2024` | 71 | 2024-03-22 to 2024-05-26 | League match numbers 63, 66, and 70 absent |
| 2025 | `2025` | 74 | 2025-03-22 to 2025-06-03 | No match-number gap detected |
| 2026 | `2026` | 74 | 2026-03-28 to 2026-05-31 | No match-number gap detected |

Interpretation limits: playoff rows do not carry `event.match_number`, so match-number gap analysis applies to league matches. Rows with very low delivery counts can still be valid observations of shortened or incomplete matches; no attempt was made to repair or explain them.

## Season-by-season feasibility matrix

Legend: **verified** means directly documented or inspected here; **potential** means plausible but not validated end-to-end; **blocked** means unavailable under this session's no-paid-cost constraint; **weak** means provenance or coverage is inadequate for point-in-time empirical use without further work.

| IPL season | Cricket structure | Betfair Basic odds | The Odds API historical | Reddit sentiment | Prototype verdict |
|---:|---|---|---|---|---|
| 2016 | verified, 60 files; no ball clocks | potential; archive starts in 2016 but IPL market coverage unverified | blocked; IPL coverage starts 2020 and historical access is paid | weak; old archive retrieval/deletion/score provenance incomplete | partial structure only |
| 2017 | verified, 59 files; match 29 absent | potential, unverified | blocked | weak | partial structure only |
| 2018 | verified, 60 files | potential, unverified | blocked | weak | partial structure only |
| 2019 | verified, 60 files | potential, unverified | blocked | weak | partial structure only |
| 2020 | verified, 60 files under `2020/21` | potential, unverified | documented IPL coverage begins before season start, but paid and unvalidated per match | weak | structure strong; odds unresolved |
| 2021 | verified, 60 files | potential, unverified | theoretical coverage, paid and unvalidated | weak | structure strong; odds unresolved |
| 2022 | verified, 74 files | potential, unverified | theoretical 10-minute featured-market coverage, paid and unvalidated | weak | structure strong; odds unresolved |
| 2023 | verified, 74 files | potential, unverified | theoretical 5-minute featured-market coverage, paid and unvalidated | weak-to-moderate for text after April because `retrieved_on` exists; scores remain non-point-in-time | structure strong; sentiment methodology unresolved |
| 2024 | verified, 71 files; matches 63/66/70 absent | potential, unverified | theoretical 5-minute coverage, paid; existing repository archive lacks complete capture-time proof | moderate for thread text if licensed and mapped; weighted scores invalid as historical measurements | incomplete season; do not claim full coverage |
| 2025 | verified, 74 files | potential, unverified | theoretical 5-minute coverage, paid and unvalidated | moderate for thread text if licensed and mapped; weighted scores invalid | structure strong; empirical readiness unproven |
| 2026 | verified, 74 files | potential, unverified | theoretical 5-minute coverage, paid and unvalidated | moderate for thread text if licensed and mapped; weighted scores invalid | structure strong; empirical readiness unproven |

## Architectural decisions

1. **The denominator comes first.** A season panel cannot be built from a count alone. It needs explicit match keys, each traceable to a denominator source and verification status.
2. **Retrieval is evidence, not metadata gloss.** Every artifact and observation carries retrieval time separately from event time. Cricsheet `meta.created` is not a retrieval timestamp.
3. **Raw observations stay verbatim.** Normalization is a derived record with explicit inputs, transformation identity, version, time, and output hash.
4. **Fields have separate temporal semantics.** A Reddit comment body is anchored at `created_utc`; its score is a mutable measurement at retrieval/second-retrieval time. They must not share one timestamp by implication.
5. **Quarantine is additive.** Quarantine decisions never edit raw observations. Consumers exclude only the target facet/field for point-in-time use.
6. **Missingness is not zero.** Absent data becomes a `MissingnessRecord` with a reason and confidence. If the reason is unknown, the record says `UNEXPLAINED_ABSENCE` rather than pretending the source had no observation.
7. **No silent completeness claims.** Coverage ratios are computed against explicit denominators, not against whatever files happen to be present.

## Unresolved uncertainties

- Exact official per-season match denominators and canonical match keys still need a maintained source. Cricsheet files can supply candidates, not the denominator itself.
- Betfair IPL market coverage, event IDs, market types, in-play continuity, and package availability remain unverified because authenticated access was not used.
- Whether Basic one-minute Betfair data is sufficient for the intended interval decisions is an empirical question; Betfair itself recommends Pro for robust backtesting.
- The Odds API per-match bookmaker coverage cannot be inspected without paid calls.
- Historical Reddit match-thread discovery is unsolved. Thread titles, subreddits, and numbering conventions vary; no season-wide mapping was validated.
- Reddit/Arctic Shift licensing and retention for a permanent research corpus remain unresolved. Reddit's terms are purpose-limited, and Arctic Shift documentation indicates deleted text may be restored with metadata.
- For pre-2023-04 archive records, retrieval-time presence and semantics are heterogeneous, so even unweighted text has incomplete provenance unless the field is present and independently validated record by record.
- Cricsheet has no delivery wall-clock times. A separate verified timing source is required for intra-match ordering; using ball order as a proxy for clock time is a modeling assumption and must be labeled as such.

## Immediate next experiment

Build a read-only denominator-and-join prototype for one carefully chosen season, preferably 2025 or 2026:

1. establish official match keys and dates;
2. join Cricsheet files structurally without assigning clock times;
3. authenticate separately to inspect a small Betfair Basic package, still without paid data;
4. map a small sample of Reddit match threads and store only IDs, timestamps, retrieval metadata, deletion/edit metadata, and license-relevant fields;
5. produce coverage reports before any sentiment or trading evaluation.

That experiment should stop at coverage if any join cannot be validated.
