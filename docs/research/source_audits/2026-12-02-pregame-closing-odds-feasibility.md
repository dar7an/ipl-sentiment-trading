# Free/public pregame and closing IPL odds feasibility audit, 2016-2026

Audit date: 2026-12-02. Scope: pregame/closing match-winner odds, not necessarily in-play odds; no paid access, no login, no bulk scraping, no fabrication. This audit is independent of, but consistent with, the broader in-play-oriented `2026-12-02-historical-odds-audit.md` already on this branch.

## Bottom line

**No verified free/public source provides research-grade pregame or closing IPL odds for all seasons 2016-2026.** I do not recommend implementing ingestion from any audited source.

The nearest public closing-line source is **Odds1x2**, but it starts only in 2021, its 2021 page covers only the UAE portion of that split season, its finished-game tables are below the 74-match denominator in 2023-2026, many rows leave one team name blank (the pattern is consistent with Gujarat Titans rows when checked against the fixture spine), one 2024 row explicitly has no closing price, odds timestamps are absent, per-bookmaker detail endpoints are robots-disallowed, and no reuse license was found. It is a partial sanity-check source, not a research-grade acquisition source.

The nearest dataset claim is **IPLBench**, which says 971 IPL matches from 2010-2024 include betting odds “recorded around match time.” That is not reproducible research provenance: the public page does not name the odds source, bookmaker, exact collection/closing time, opening-versus-closing semantics, license, or downloadable raw artifact, and it excludes abandoned/no-result matches. It also ends at 2024.

For 2016-2020, the only plausible authoritative lineage remains **Betfair Historical Data**, because Betfair Data Scientists documentation says cricket Exchange stream history begins in 2016. That evidence is sport-level rather than IPL-event-level. Basic is documented as free but requires an account/purchase workflow and is not a public unauthenticated archive; Advanced/Pro are paid. No IPL event catalog coverage was verified.

## Request budget and evidence preservation

- Cap: 35 targeted research HTTP requests.
- Used: **33/35** targeted research requests: 4 discovery searches plus 29 direct target retrievals.
- Conservative total including the mandatory source-branch `git fetch`: **34/35**. The final mandated git push is transport for the deliverable, not a research target request.
- No redirect hop occurred in the 29 direct retrievals. No pagination, iterative crawling, or bulk downloading was performed.
- Evidence directory: `docs/research/source_audits/2026-12-02-pregame-closing-odds-evidence/`
  - `direct-http-manifest.jsonl`: exact URL, final URL, status, headers, byte count, uncompressed SHA-256, gzip SHA-256, and retrieval metadata for each direct response.
  - `research-request-log.json`: concise request-budget log.
  - `*.html.gz`, `*.json.gz`, `*.txt.gz`, `*.bin.gz`: immutable compressed response captures.
  - `web-search-*.txt.gz`: exact discovery-search output captures; these are tool-output captures, not raw HTTP bodies.
  - `odds1x2-season-parse.json.gz`: offline parse of already-captured Odds1x2 pages; no additional HTTP was used.
  - `SHA256SUMS`: hashes of the committed evidence files.
- These captures are audit evidence only, not a redistributable odds corpus.

Robots caveat: the Odds1x2 `/closing-record/cricket/18995101` probe was issued in the same concurrent batch as the Odds1x2 robots.txt retrieval, before the `/closing-record/` disallow rule had been parsed. No further closing-record endpoint was fetched. That single response is retained only to document the access/semantics limitation; it is not a seed for ingestion.

## Research-grade criteria used

A source had to provide, or credibly expose for validation:

1. exact match attribution: season/stage/date/start time and both team names;
2. exact decimal odds and whether they are opening, closing, or in-play;
3. for “closing,” explicit last-pregame semantics and ideally an odds observation/update timestamp distinct from match start;
4. bookmaker identity or documented aggregation methodology;
5. season coverage reconcilable to a fixture denominator, including explicit treatment of no-result/abandoned matches;
6. licensing/robots permission for systematic research retention; and
7. independently verifiable raw artifacts rather than an unprovenanced scraped table.

## Source assessments

| Source | Verified evidence | Coverage and semantics | Licensing/robots | Verdict |
|---|---|---|---|---|
| OddsPortal | `bd900ebf923875e1.txt.gz` robots.txt; `be0caa4f6056e1c1.html.gz` terms; `2718b60b59e32f98.html.gz` current IPL page | Current IPL page exposed no historical rows. It primarily showed navigation/marketing copy and said next matches would appear when bookmaker odds became available. | Robots disallows archive URLs matching years 1998-2024 and multiple AJAX archive endpoints. Terms limit use to personal/non-commercial use, prohibit scraping/embedding/aggregating/recreating content without express consent, and prohibit burdensome automated requests. | **Do not acquire.** Even if season tables exist in a browser, systematic research extraction is not permitted and closing/update timestamps are not established. |
| BetExplorer | `c2d530058687c9d3.txt.gz` robots.txt; `f5bb300e2ef6ec1b.html.gz` homepage; `cc3fba5a6694cc28.bin.gz` sitemap index; `fea609a55f8420ba.html.gz` terms; IPL path probes `9dc8a046ddf2bd28.bin.gz`, `ab6f59ced08363d0.bin.gz` | Negative result: the active homepage/sitemap sport set is football, basketball, hockey, tennis, baseball, volleyball, and handball; cricket/IPL does not occur. `/cricket/india/ipl/` and `/cricket/india/ipl-2024/results/` returned HTTP 404 with empty bodies. | Same Livesport-style personal-use/no-scraping restrictions as OddsPortal. | **No IPL cricket source exists to acquire** on the current BetExplorer site. A paid third-party scraping actor advertised in search results would not create authoritative coverage or solve licensing. |
| Odds1x2 | `28f23f7ac6dc34cf.txt.gz` robots.txt; six season pages; `odds1x2-season-parse.json.gz` | Explicitly labels season rows as “best closing price” and “the last price before the start”; decimal odds; exact ISO match-start datetimes; scores and usually both teams. Best-price rows are visible on allowed season pages. No odds update/capture timestamp or opening price is exposed. | robots.txt allows `/` but expressly disallows `/closing-record/`, where per-bookmaker detail is loaded. `/terms` returned 404; footer says all rights reserved. No reuse license found. | **Closest public closing table, but not research-grade or clearly acquirable.** Season pages alone lack bookmaker identity; detail endpoints are robots-disallowed. Use only as a small manual sanity check if the user accepts the all-rights-reserved risk. |
| IPLBench / OpenReward | `69c4ed920ab0777e.html.gz`; GitHub repository probe `84c43885aafd0668.json.gz` | Claims 971 IPL matches from 2010-2024 with team names, scores, wickets, betting odds, match type, and results. Says odds are “sourced from public odds recorded around match time,” winners are checked against Cricsheet, and abandoned/no-result matches are excluded. Tasks cover seasons through 2024. | No license or download link found on the page. `GeneralReasoning/IPLBench` GitHub probe returned 404. | **Unverifiable provenance.** Potentially valuable if the authors publish the raw artifact, schema, license, and upstream odds provenance; not usable under the current mandate. |
| Kaggle | `0f189863de979086.html.gz` search-page capture; discovery-search evidence | The direct Kaggle search page was only a JavaScript/captcha shell and contained no retrievable IPL/odds/dataset result text. Discovery search found ordinary IPL match/ball datasets, not verified bookmaker closing odds. | Kaggle access/result verification was not available from the public shell in this environment. | **No verified Kaggle IPL odds dataset.** Absence here is a failure to verify, not proof that no obscure dataset exists. |
| GitHub repositories | `9cc7c79031109abd.json.gz` repository search; `0f3334c867a1e329.json.gz` README; `472b6a506e6b70d3.json.gz` rate-limit failure | Repository search found 18 `ipl odds` repositories, dominated by win-probability predictors, playoff simulators, live/current scrapers, or prediction-market research. The verified `aakash98/IPL_Odds_Predictor` README says its data came from Kaggle `manasgarg/ipl` for ball-by-ball odds prediction of the 2017 final; that is model/cricket data, not bookmaker closing odds. | Most relevant repositories had no license. One README probe was blocked by GitHub API rate limiting. | **No verified GitHub historical bookmaker-odds dataset.** |
| Hugging Face | `7816a1f5063727a4.json.gz` | `lavmauryaa/porqsport-indian-sportsbook` is MIT-licensed but is a 1,078-example question-answering/text dataset about sportsbook concepts, not timestamped IPL odds observations. | MIT for that text dataset. | **Not applicable as odds data.** |
| Betfair Historical Data | `2279c85444f8ffb2.html.gz` documentation; `0ae79d1100706151.html.gz` portal shell | Official-adjacent documentation says historical Stream API data covers cricket and all Exchange markets since 2016; Basic is free one-minute odds without volume, Advanced one-second with volume, Pro 50-ms with volume. The portal returned HTTP 200 but only a JavaScript application shell, not public catalog rows or IPL evidence. | Basic still requires Betfair account/purchase workflow per prior official documentation; Advanced/Pro are paid. No unauthenticated IPL catalog was exposed. | **Not a free/public dataset as accessed.** It remains the only plausible authoritative route for 2016-2020, but first requires an explicitly approved account-based coverage probe. |
| Odds.School | `d32c3a60d9c60f9c.html.gz` | States each game keeps the last bookmaker odds recorded before kickoff, approximately the closing line. The archive listed only **69 IPL games total**. | No license found in the inspected page. | **Far too sparse** for 2016-2026 and independently unverifiable. |

## Exact Odds1x2 season audit

Denominators are the local independently validated fixture denominators in `docs/research/reddit-thread-census-denovo-2016-2026/denominators.json.gz`: 60 fixtures per season for 2016-2021 and 74 per season for 2022-2026. Odds1x2 pages describe their rows as “finished games,” so no-result/abandoned fixtures are outside the presented rows even though those fixtures can still have pregame odds.

I also cross-checked the captured rows offline against the tracked Cricsheet zip (`research-output/cricsheet-player-xi/ipl_json.zip`), normalizing only Royal Challengers Bangalore/Bengaluru spelling; the exact result artifact is `odds1x2-cricsheet-crosscheck.json.gz`. Every Odds1x2 row for 2022-2026 matched a Cricsheet file by date and teams when blank cells were allowed to follow the Gujarat Titans pattern. The 2023, 2025, and 2026 row-count gaps are exactly explained by no-result fixtures. In 2024, all 70 Odds1x2 rows matched available Cricsheet files, but the outcome-bearing Delhi Capitals vs Sunrisers Hyderabad match on 2024-04-20 (match 35) was absent; the reference Cricsheet zip itself lacks league files 63, 66, and 70, so coverage of those three fixtures cannot be adjudicated offline.

| IPL season | Fixture denominator | Odds1x2 rows | Date span in rows | Rows with two decimal prices | Rows with blank home/away team | Other exact defects |
|---|---:|---:|---|---:|---:|---|
| 2016 | 60 | 0 verified | none | 0 | n/a | No Odds1x2 season navigation before 2021. |
| 2017 | 60 | 0 verified | none | 0 | n/a | Same. |
| 2018 | 60 | 0 verified | none | 0 | n/a | Same. |
| 2019 | 60 | 0 verified | none | 0 | n/a | Same. |
| 2020 | 60 | 0 verified | none | 0 | n/a | Same. |
| 2021 | 60 | 31 | 2021-09-19 to 2021-10-15 UTC | 31 | 0 | Only the UAE/resumed portion of the split season is present; April-May fixtures are absent. |
| 2022 | 74 | 74 | 2022-03-26 to 2022-05-29 UTC | 74 | 16 | All 74 rows matched outcome-bearing Cricsheet files; blank team cells follow the Gujarat Titans pattern, but the source itself leaves the team unnamed. |
| 2023 | 74 | 73 | 2023-03-31 to 2023-05-29 UTC | 73 | 17 | Same blank-team defect; the only unmatched fixture is the no-result Lucknow Super Giants vs Chennai Super Kings match on 2023-05-03. |
| 2024 | 74 | 70 | 2024-03-22 to 2024-05-26 UTC | 69 | 12 | Punjab Kings vs Rajasthan Royals on 2024-04-13 explicitly says “no closing price”; outcome-bearing Delhi Capitals vs Sunrisers Hyderabad on 2024-04-20 is absent; three other denominator fixtures cannot be adjudicated because the reference zip lacks them. |
| 2025 | 74 | 71 | 2025-03-22 to 2025-06-03 UTC | 71 | 15 | Same blank-team defect; the three unmatched fixtures are exactly the three Cricsheet no-result matches. |
| 2026 | 74 | 73 | 2026-03-28 to 2026-05-31 UTC | 73 | 3 | Same blank-team defect; the only unmatched fixture is the Cricsheet no-result Kolkata Knight Riders vs Punjab Kings match on 2026-04-06. |

Additional Odds1x2 limitations:

- The visible `datetime` is the match start time, not an odds observation time.
- “Last price before the start” is explicit closing semantics, but there is no exact minute/second at which the last price was captured.
- Season rows expose best closing price by outcome, not opening prices, full bookmaker identity, volume, suspension state, or a time series.
- robots.txt disallows `/closing-record/`; the single inadvertently probed record showed per-bookmaker columns and repeated the “last price before the start” semantics, confirming that the bookmaker-level layer exists but is not robots-accessible for systematic collection.
- Because team names are sometimes blank, exact attribution requires an external schedule join. That repair would be derivative enrichment, not source-native exact attribution.

## Season acquisition matrix

| IPL season | Free/public recovery verdict | Best available evidence |
|---|---|---|
| 2016 | **Unrecoverable/unverified** | IPLBench aggregate claim includes the season range but has no provenance artifact; Betfair cricket-since-2016 claim is sport-level only and not public catalog proof. |
| 2017 | **Unrecoverable/unverified** | IPLBench has a 2017 task claim, but no raw/licensed/timestamped odds artifact. |
| 2018 | **Unrecoverable/unverified** | Same IPLBench limitation. |
| 2019 | **Unrecoverable/unverified** | Same IPLBench limitation. |
| 2020 | **Unrecoverable/unverified** | Same IPLBench limitation; no verified free closing archive. |
| 2021 | **Partial only, not research-grade** | Odds1x2 has 31 UAE-leg rows out of 60; IPLBench claim remains unverifiable. |
| 2022 | **Near-complete row count, defective and unlicensed** | Odds1x2 has 74 rows but 16 blank team cells, no odds timestamps, no accessible bookmaker layer, and unclear reuse rights. |
| 2023 | **Partial only, not research-grade** | Odds1x2 has 73 rows with 17 blank team cells and the same provenance/licensing defects. |
| 2024 | **Partial only, not research-grade** | Odds1x2 has 70 rows, 12 blank team cells, and one explicit no-closing-price row; IPLBench claim ends here but remains unverifiable. |
| 2025 | **Partial only, not research-grade** | Odds1x2 has 71 rows with 15 blank team cells and the same provenance/licensing defects. |
| 2026 | **Partial only, not research-grade** | Odds1x2 has 73 rows with 3 blank team cells and the same provenance/licensing defects. |

## Acquisition recommendation

1. **Do not implement ingestion now.** No source satisfies the data-quality mandate.
2. **Do not manufacture completeness.** Treat 2016-2020 as currently unrecovered from verified free/public sources; treat 2021-2026 as at best partial closing-line evidence.
3. **If the project stays strictly free/public:** stop acquisition and report coverage honestly. The only realistic no-cost path is advocacy/permission: ask the IPLBench authors to publish the raw odds artifact with license, schema, upstream source, bookmaker identity, exact timestamps, and opening/closing semantics; or ask Odds1x2 for written permission and a provenance/export mechanism.
4. **If account-based but zero-price access is approved later:** run the smallest Betfair Basic one-month coverage probe from a permitted jurisdiction, using known IPL fixtures. This is not “public” and was outside this audit, but it is the smallest legitimate test of whether Betfair can cover 2016-2020. Basic should validate catalog/join/closing-transition existence only; it is one-minute last-traded price without volume.
5. **If paid acquisition later becomes acceptable:** evaluate Betfair Advanced/Pro or a documented fixed-odds API only after the free catalog probe proves exact IPL event coverage. Paid sources remain outside this task's mandate.
6. **Odds1x2 use, if any, should be manual sanity checking only.** Do not crawl `/closing-record/`; do not represent its best-price rows as bookmaker-specific or timestamped closes; do not silently fill blank team names without recording the external schedule join.

## Negative results and unresolved items

- BetExplorer currently has no cricket/IPL section in its active sport inventory; tested IPL URLs returned empty HTTP 404 responses.
- OddsPortal year-archive paths for 2016-2024 are robots-disallowed, and its terms prohibit the required extraction/reuse. Therefore possible browser-visible coverage was not and should not be harvested.
- Kaggle public search was not independently usable from this environment; no verified IPL odds dataset was located.
- GitHub API rate limiting blocked one secondary README probe. That does not affect the primary result because the completed repository search and verified README did not reveal a licensed historical bookmaker-odds dataset.
- The Hugging Face sportsbook dataset is text QA, not odds observations.
- Odds.School has only 69 IPL games total.
- No public bookmaker/official archive with complete IPL closing match odds was verified.
- Commercial/account APIs do not close the all-season gap: the prior branch audit documents The Odds API IPL history as beginning only on 2020-09-18 and historical access as paid-plan-only, while YorkerAPI claims cricket coverage only from mid-2020. Neither can cover 2016-2019, and neither is a free/public research archive.
- Wayback results are not re-litigated here; the prior branch audit found that exact OddsPortal season URLs lacked captures and that a Betfair capture was only a dynamic application shell without odds payloads. Nothing in this audit contradicts that negative result.
