# Historical IPL betting-market odds audit, 2016-2026

Audit date: 2026-12-02. Scope: research-only; no repository edits, no paid API calls, and no purchases. I treated vendor coverage statements as claims unless I could inspect documentation or a free artifact.

## Bottom line

**No verified free/public source provides research-grade point-in-time IPL odds for all eleven 2016-2026 seasons.** The only plausible all-season primary source is **Betfair Historical Data Advanced/Pro**, because Betfair's own data-science documentation says cricket Exchange stream history exists from 2016 and the format contains millisecond publish times, market status, in-play state, and volume in paid tiers. However, I could **not verify per-season IPL catalog coverage**, especially post-2023, because the Betfair historic-data site and specification URL are geo/account restricted from this research environment. That must be verified before spending money.

For **2020-2026 only**, The Odds API is a documented and operationally proven fallback: IPL history starts at `2020-09-18T11:55:00Z`, one day before the IPL 2020 opener, with 10-minute snapshots before September 2022 and 5-minute snapshots thereafter. It is not an exchange feed: fixed-odds books only, mainly `h2h`, no liquidity/volume, and no explicit suspension state. It cannot cover 2016-2019.

## Severity-ranked findings

| Severity | Finding | Consequence |
|---|---|---|
| Critical | Betfair's sport-level documentation claims cricket history since 2016, but that is not proof that every IPL match/season is present. A 2026 BetAngel thread contains conflicting user claims about cricket data after 2023. | Do not budget or promise all-season coverage until the catalog is enumerated for actual IPL events. |
| Critical | The Odds API IPL history starts `2020-09-18T11:55:00Z`. | 2016-2019 are impossible from this source. |
| Critical | Public web archives and closing-odds pages generally retain only a closing or near-closing price, not a time series. | They cannot support in-play interval replay or point-in-time sentiment/odds alignment. |
| High | Betfair Basic is free but only one-minute last-traded price and no volume; Betfair's own guide says Pro is required for robust simulations/backtesting. | Basic can pilot joins/coverage, but it is not the research-grade market feed. |
| High | The Odds API response has several distinct times: nominal request date, snapshot timestamp, event `commence_time`, and bookmaker/market `last_update`. It does not inherently preserve retrieval time. | Using one field for all meanings creates look-ahead/staleness errors. Retrieval time must be logged by the collector. |
| High | Betfair stream files omit match score, race/match state, cross-matching/virtual bets, persistence types, race type, and competition id. | IPL identification and ball-by-ball alignment require an external schedule/match key; market prices are not cricket-state timestamps. |
| Medium | YorkerAPI documents IPL-inclusive match-winner line movement and in-play snapshots from mid-2020, but this is vendor documentation plus one embedded example, not independently verified bulk coverage. | Useful secondary/commercial cross-check after a free-tier sample audit; not yet a primary provenance source. |
| Medium | Existing 2024 corpus proves in-play The Odds API collection is feasible, but has corpus-level defects: files 63/66/70 absent, files 31/32 byte-identical duplicates, and four snapshots with no bookmakers. | Even a valid API source needs immutable raw capture plus match-level validation. |
| Low | Betfair canonical documentation and data site returned HTTP 403 country restriction here. | Access, exact current prices, and licensing remain unverified from this environment. |

## Meaning of time and market fields by source

| Source | Event time | Source/update time | Retrieval time | Volume/liquidity | Odds type/depth | Suspension/status |
|---|---|---|---|---|---|---|
| Betfair Historical Data | `marketTime`, `suspendTime`, `openDate`; not actual ball events | `pt` in milliseconds since epoch on each market-change message | Not embedded as a per-record field; collector must log download time and package metadata | Basic: no volume. Advanced/Pro: runner `tv`/`trd`; Advanced top-3 ladder, Pro full ladder per Betfair guide | Exchange decimal prices; `ltp` in all tiers. LTP is not necessarily executable depth | `marketDefinition.status` (`OPEN`, `SUSPENDED`, `CLOSED`, etc.), `inPlay`, `betDelay`, runner statuses |
| The Odds API historical | `commence_time`; docs warn it can reflect start of game play/live betting rather than advertised start | response `timestamp`, `previous_timestamp`, `next_timestamp`; market/bookmaker `last_update` is when the system last saw odds | Not supplied by API; caller must store it | None | Sportsbook prices, chiefly `h2h` for cricket; decimal or American | No explicit suspension flag. Docs say `last_update` stops when suspended/closed and market disappears after about 15 minutes |
| YorkerAPI | Match `start_date`; Cricsheet-aligned match id | `snapshot_at`, `first_at`, `last_at` in documented examples | Not shown | None documented | Match-winner fixed odds by bookmaker, opening/closing plus snapshots | No explicit suspension state documented |
| Odds1x2/OddsPortal-style archive | Match date/start date | Only “last price before start” or opening/closing labels; no complete time series | Page retrieval/crawl time could be logged by collector, but source update time remains weak | None | Best/average or per-bookmaker closing fixed odds | Not exposed |
| Wayback Machine web captures | Page/event start only if rendered | Crawl timestamp is precise; odds' source update time usually absent | Crawl timestamp is the retrieval time | Usually absent | Whatever is rendered, if anything | Usually absent or dynamic |

## Per-season coverage matrix

Legend: **Verified artifact** means I inspected data or a concrete free artifact; **documented claim** means primary vendor documentation says it; **unverified** means no trustworthy per-season proof. “Closing only” is not research-grade point-in-time in-play coverage.

| IPL season | Betfair Historical Data | The Odds API | YorkerAPI | Public closing/web sources | Season verdict |
|---|---|---|---|---|---|
| 2016 | Cricket archive claimed since 2016; IPL catalog/matches unverified | No: predates IPL start of history | No: starts mid-2020 | None verified | Betfair is the only plausible route; unproven |
| 2017 | Same unverified catalog status | No | No | IPLBench claims 2017 pre-match odds, but data/license/artifact not reproducible | Betfair only plausible route; unproven |
| 2018 | Same unverified catalog status | No | No | IPLBench claim only, not reproducible | Betfair only plausible route; unproven |
| 2019 | Same unverified catalog status | No | No | IPLBench claim only, not reproducible | Betfair only plausible route; unproven |
| 2020 | Same unverified catalog status | Documented claim: IPL history starts 2020-09-18; official IPL schedule says season began 2020-09-19. 10-minute snapshots | Claimed from mid-2020; IPL-specific completeness unverified | None verified | 2020+ possible without Betfair, but validate events |
| 2021 | Stronger existence signal: forum user reported free Betfair IPL 2021/2022 downloads; no artifact inspected | Documented claim; 10-minute snapshots | Claimed | Odds1x2 page claims 31 finished games, closing only | Multi-source partial; point-in-time still source-dependent |
| 2022 | Same 2021/2022 existence signal; no artifact inspected | Documented claim; 10-minute snapshots | Claimed | Odds1x2 claims 74 games, closing only | Multi-source partial |
| 2023 | Forum user reported March-May 2023 Advanced/Pro cricket giveaway; no artifact inspected | Documented claim; 5-minute snapshots | Claimed | Odds1x2 claims 73 games, closing only | Multi-source partial |
| 2024 | Post-2023 Betfair catalog availability unresolved | **Verified local 2024 artifacts**; 5-minute snapshots | Claimed; docs example is IPL 2025 final | Odds1x2 claims 70 games, closing only | Best-verified season, but existing corpus needs cleaning |
| 2025 | Post-2023 Betfair catalog availability unresolved | Documented claim; 5-minute snapshots | Documented example for IPL 2025 final | Odds1x2 claims 71 games, closing only | Likely reconstructable from paid APIs; verify completeness |
| 2026 | Post-2023 Betfair catalog availability unresolved | Documented claim; 5-minute snapshots | Vendor coverage table includes 2026; IPL-specific completeness unverified | Odds1x2 claims 73 games, closing only; Odds.School lists only 69 IPL games total | Likely reconstructable from paid APIs; verify completeness |

## Source assessments

### 1. Betfair Historical Data — best potential primary source, but catalog proof is mandatory

Primary/official-adjacent references verified:

- Betfair Data Scientists, “Pricing Data Sources”: says historical Stream API data covers cricket and “all Exchange markets” since the Stream API was introduced in 2016; JSON in TAR files; Basic free at 1-minute intervals with odds but no volume; Advanced paid at 1-second intervals with volume; Pro paid at 50-ms/API-tick granularity with volume. URL: https://betfair-datascientists.github.io/modelling/dataSources/
- Betfair Data Scientists, “Using the Historic Data site”: says nearly all Exchange markets since 2016, filtering by sport/date/event/market type is possible, even free data must be “purchased” through a Betfair account, and downloads are TARs of `.bz2` newline-JSON files. URL: https://betfair-datascientists.github.io/data/usingHistoricDataSite/
- Betfair Data Scientists, “Making Sense of the Stream Files”: says Basic is free, Advanced/Pro paid, Pro is required for robust simulations/backtesting, and stream files omit cross-matching/virtual bets, persistence types, match score/race status, race type, and competition id. URL: https://betfair-datascientists.github.io/data/historicStreamFiles/
- Official Betfair workbook repository says Basic data is free after purchase workflow and extracts Date & Time, MarketId, Market Status, In-Play, SelectionId, LastPriceTraded. URL: https://github.com/betfair/historic-data-workbook
- Historic download API sample/client, official Betfair repository: https://github.com/betfair/historicdata

Direct format artifact inspected:

- `252161052.json`, linked by the Betfair Data Scientists tutorial: https://github.com/betfair-datascientists/betfair-datascientists.github.io/blob/master/src/tutorials/resources/252161052.json
- It is a horse-racing Pro-style stream sample, **format evidence only, not IPL evidence**. I inspected 20,419 newline-JSON messages. The first had `pt=1766988791945` (`2025-12-29T06:13:11.945Z`); the final had `pt=1767168806500` (`2025-12-31T08:13:26.500Z`). Fields observed include `ltp`, `tv`, `trd`, full `atb`/`atl` ladders, BSP fields, `OPEN`/`SUSPENDED`/`CLOSED`, `inPlay`, `betDelay`, runner statuses, and final `settledTime`.

Specification caveat:

- Canonical PDF URL advertised by Betfair Data Scientists: https://historicdata.betfair.com/files/Betfair-Historical-Data-Feed-Specification.pdf
- That URL returned HTTP 403 country restriction here. I inspected a mirrored copy at https://github.com/u0-blip/quant-betting/blob/master/Betfair-Historical-Data-Feed-Specification.pdf. The mirror describes `pt` as published time in milliseconds since epoch, `marketTime`, `suspendTime`, `status`, `inPlay`, `betDelay`, `openDate`, runner statuses, `ltp`, `tv`, `trd`, `batb`/`batl`, and full `atb`/`atl` fields. Because it is a mirror, treat exact table details as corroborating but not authoritative.

Coverage/access evidence and conflict:

- A 2023 WellDoneSoft forum post says Betfair was offering free IPL 2021/2022 historical match-odds data and the poster had downloaded TARs: https://community.welldonesoft.com/marketfeeder-time-machine/betfair-historical-data-ipl-(free)/
- A 2024 BetAngel post says Betfair was giving away March-May 2023 Advanced/Pro cricket data: https://forum.betangel.com/viewtopic.php?t=29039
- A 2026 BetAngel thread is contradictory: one user says the historic-data cricket page seems to stop in 2023 and another says it works; no resolution: https://forum.betangel.com/viewtopic.php?t=32564
- I could not resolve this because both `https://historicdata.betfair.com/` and `https://historicdata.betfair.com.au/` returned Betfair's country-restriction page.

Cost constraints:

- Basic is documented as free but still requires Betfair login and a one-time “purchase” claim of a period.
- Advanced/Pro are paid. Exact current cricket prices were not directly verifiable here. A secondary 2026 summary claims cricket is £49/month Advanced and £150/month Pro, with annual-block discounts, but I did not use that unverified pricing as fact: https://botblog.co.uk/betfair-api-key/

### 2. The Odds API — strongest documented fallback for 2020-2026, not all seasons

Primary documentation verified:

- Historical overview: https://www.the-odds-api.com/historical-odds-data/
  - Featured-market history starts 2020-06-06.
  - Snapshots were 10-minute before September 2022 and 5-minute from September 2022.
  - Additional markets start 2023-05-03 at 5-minute intervals.
  - Historical odds are documented as paid-plan-only; coverage discovery endpoints are available on all plans at 1 credit/request.
  - Historical odds endpoint cost: 10 credits per region per market per snapshot request; historical event-odds endpoint cost: 10 per region per market per event.
- Cricket coverage page: https://the-odds-api.com/sports/cricket-odds.html
  - `cricket_ipl` earliest historical timestamp: `2020-09-18T11:55:00Z`.
  - Match winner is the main cricket market.
- v4 guide: https://www.the-odds-api.com/liveapi/guides/v4/
  - `/odds` returns only events for which bookmakers list odds.
  - `commence_time` can reflect the start of game play/live betting rather than the advertised start.
  - market-level `last_update` is when their system last saw odds; it stops advancing on suspension/closure and the market is removed after about 15 minutes.
- Homepage prices observed directly: free Starter 500 credits/month; 20K at $30/month; 100K at $59/month; 5M at $119/month; 15M at $249/month. URL: https://the-odds-api.com/
- Documentation conflict: the homepage bullets display “Historical Odds” even under Starter, while the historical documentation says historical odds are only available on paid plans. Treat the stricter historical documentation as operative until tested with a key.

Official IPL schedule cross-check:

- IPL's own schedule announcement says IPL 2020 began on 19 September 2020: https://www.iplt20.com/news/article/bcci-announces-schedule-for-dream11-ipl-2020. Thus The Odds API's first IPL timestamp precedes the season opener by about a day.

Direct local artifact audit, already in this repository:

- Raw sample: `archive/data_collection/the_odds_api/2024/1.json`
- Collector notebook: `archive/data_collection/the_odds_api/extractor/odds.ipynb`
- Trimming script: `archive/data_collection/the_odds_api/extractor/trimmed_odds.py`

In `1.json`, the first record distinguishes four times:

- collector-requested nominal `timestamp`: `2024-03-22T14:30:00Z`
- API snapshot `odds.timestamp`: `2024-03-22T14:25:39Z`
- event `commence_time`: `2024-03-22T14:30:00Z`
- market `last_update`: `2024-03-22T14:25:30Z`

Across the archived 2024 raw files:

- 71 files exist; match numbers 63, 66, and 70 are absent.
- 3,195 total requested snapshots; 3,122 adjacent request intervals are exactly 5 minutes, with one 10-minute and one 25-minute gap.
- request time minus API snapshot time: median 261 seconds, p95 262 seconds, max 1,762 seconds.
- API snapshot time minus market `last_update`: median 42 seconds, p95 180 seconds, max 882 seconds.
- Four snapshots had no bookmaker rows: match 10 at `2024-03-29T16:00:00Z`, match 52 at `2024-05-04T16:35:00Z` and `17:00:00Z`, and match 62 at `2024-05-12T17:35:00Z`.
- Files 31 and 32 are byte-identical and both contain the same Gujarat Titans vs Delhi Capitals event id `505e44f44d4a9146243ed0409b9c2622`; this is a corpus collection/join defect, not proof of an API absence.
- The collector requested `regions=us`, `markets=h2h`, and `bookmakers=draftkings`, yet responses sometimes contain FanDuel; the trimmer then keeps only `bookmakers[0]`. That design can silently switch books and must not be interpreted as one continuous bookmaker series.

Cost scale: reconstructing the existing 3,195-snapshot 2024 corpus at the currently documented 10 credits/region/market would be 31,950 credits before discovery calls, retries, additional regions, or additional markets.

### 3. YorkerAPI — promising commercial cricket-specific cross-check, not yet independently proven

Verified documentation:

- Dataset page: https://yorkerapi.com/data/cricket-historical-odds-api
  - claims match-winner prices by sportsbook from mid-2020, with line movement and in-play prices, including IPL.
  - explicitly says nothing before mid-2020.
  - says pre-start and in-play prices are separated.
  - coverage table counted 2026-12-02 lists cricket matches/prices by year 2020-2026, but not IPL-specific match completeness.
  - match winner only; no spreads/totals/player props for cricket.
- `get_odds` docs: https://yorkerapi.com/docs/get-odds
  - 5 credits/call.
  - embedded real-looking IPL 2025 final example (`match_id=1473511`) includes bookmaker keys such as Betfair exchange regions, open/close, snapshot count, `first_at`, and `last_at`.
- `get_line_movement` docs: https://yorkerapi.com/docs/get-line-movement
  - 10 credits/call.
  - documents `pregame[].snapshot_at`, bookmaker, outcome, decimal price, consensus fair probabilities, and optional `include_in_play`.
- Pricing embedded in docs: 500 free credits/month; Starter $19/10,000 credits; Pro $49/30,000; Scale $149/125,000.
- Terms explicitly warn data may be wrong, late, incomplete, duplicated or changed after the fact, and prohibit redistribution as a raw/bulk feed: https://yorkerapi.com/terms

Assessment: this is the most cricket-specific commercial alternative I found, but I did not call the API or validate an actual bulk artifact. Its snapshot interval, upstream provenance, suspension semantics, per-season IPL completeness, and independence from other aggregators remain unverified.

### 4. Public datasets and free archives — none adequate for the mandate

- Kaggle “One week of Betfair data: 23 sports”: https://www.kaggle.com/datasets/zygmunt/betfair-sports/data
  - one week from 2014, before the target period; license is vague “Other”; not an IPL source.
- Hugging Face/Kaggle “Closing Odds vs Results: 14 Sports Leagues”: https://huggingface.co/datasets/edushinka/closing-odds-vs-results-14-leagues
  - license is CC-BY-4.0 and artifact download works, but I inspected `cricket_2023_2026_closing_prices_vs_results.csv`: 424 rows, formats are ODIs, T20Is, CPL, and The Hundred; zero IPL rows. Even if IPL appeared, it has date-level closing probabilities, not in-play timestamps.
- OpenReward IPLBench: https://openreward.ai/GeneralReasoning/IPLBench
  - claims 971 IPL matches from 2010-2024 with betting odds “recorded around match time.” I found no clearly downloadable dataset, license, exact bookmaker source, or timestamp schema. It is a benchmark environment, not a reproducible research data source.
- Odds1x2 IPL archive, example: https://www.odds1x2.com/cricket/ipl/results/2026
  - direct page claims 73 finished 2026 games and gives best closing prices. Season navigation covers only 2021-2026.
  - I fetched the lazy-loaded record `/closing-record/cricket/18995101`; it showed one bookmaker (Bet365) for the 2026 opener, prices 1.73/2.10, average payout 94.8%, and says each price is the bookmaker's last before start. There is no exact odds timestamp, in-play series, volume, or suspension state.
- OddsPortal IPL archive, example: https://www.oddsportal.com/cricket/india/ipl-2017/results/
  - season tabs exist for 2010-2026, but the rendered 2017 page returned “no matches can be displayed because there are no odds available from your selected bookmakers” in this geography/configuration. Terms prohibit embedding/aggregating/scraping/recreating content without express consent and prohibit burdensome automated requests: https://www.oddsportal.com/terms/; the current terms PDF also says website content is for personal use and not commercial purposes: https://backend.oddsportal.com/files/tou_2_web_en_v2.pdf
- Odds.School cricket archive: https://odds.school/cricket/archive
  - says each game keeps only the last bookmaker odds recorded before kickoff, approximately the closing line; only 69 IPL games total. Not point-in-time.
- Wayback Machine:
  - CDX search found no captures for exact OddsPortal IPL season-result URLs tested.
  - CDX did find 2,025 digest-collapsed captures under `www.betfair.com/exchange/plus/cricket*` across 2017-2025, but none in 2016 or 2026 and sparse/uneven coverage by month.
  - I inspected capture `https://web.archive.org/web/20240526151149id_/https://www.betfair.com/exchange/plus/cricket/event/33275320`; the HTML was the generic Betfair application shell and contained no event id, teams, runners, or odds payload. Wayback crawl timestamps are reliable, but the dynamic odds API responses are not reliably archived.

## Recommended source hierarchy

1. **Betfair Pro** if catalog inspection confirms IPL event coverage: best time granularity, source-native `pt`, market status/suspension, exchange depth, and volume.
2. **Betfair Advanced** as the minimum research-grade Betfair tier when Pro cost/size is unjustified: 1-second data, top-3 ladder, volume.
3. **Betfair Basic** only for free catalog/join validation or a lower-resolution pilot: one-minute LTP, no volume. Do not present it as exchange microstructure or robust execution evidence.
4. **The Odds API** for 2020-2026 reconstruction/cross-validation where fixed-odds bookmaker prices are acceptable. Preserve raw responses and collector metadata.
5. **YorkerAPI** as a cricket-specific secondary cross-check for 2020-2026 after free-sample validation; do not treat it as independent provenance until its upstream/collection semantics are understood.
6. **Odds1x2/OddsPortal/other closing-line pages** only as coarse sanity checks. Never use them as in-play point-in-time data.
7. **Wayback Machine** only for exceptional manual corroboration when a capture demonstrably contains the odds payload; it is not a systematic source.

## Minimum validation protocol before expansion

1. Pick known matches spanning every season and including playoff/doubleheader cases.
2. For Betfair, before buying anything, authenticate from a permitted jurisdiction and enumerate/download free Basic candidates by event name/id and date. Record exact catalog queries and package metadata. Confirm that the event is actually IPL, the market is the intended match-odds market, timestamps cover pregame and in-play, and statuses are present. Then inspect one paid sample/month before bulk purchase.
3. For every source, store immutable raw payloads plus: retrieval timestamp, request parameters, response snapshot time, event id, bookmaker key, market key, timezone, source license/terms, and preprocessing hash.
4. Validate monotonicity and gaps separately for event time, source update time, and retrieval time; never collapse them into one `timestamp`.
5. Reconcile match count and event ids against official IPL/Cricsheet schedules before feature generation. Treat missing matches as missing, not as neutral observations.
6. Do not use `bookmakers[0]` as a stable series. Either select one consistent bookmaker key or model bookmaker identity explicitly.
7. Report unusable seasons honestly. In particular, 2016-2019 currently depend entirely on unverified Betfair catalog availability.

## What remains unverifiable without credentials or payment

- Whether Betfair's catalog actually contains complete IPL markets for every 2016-2026 season, especially 2024-2026.
- Current Betfair Advanced/Pro prices, package licensing, redistribution rights, and whether IPL promotions remain available.
- Whether Basic files truly omit every form of volume in practice; documentation says “no volume,” while the mirrored specification's common-field table is ambiguous about market-level `Tv`.
- The Odds API's actual per-match/per-season completeness before collection, because historical odds endpoints were not called; documentation only proves earliest possible coverage.
- YorkerAPI's upstream provenance, snapshot cadence, per-season IPL completeness, and behavior around suspended markets.
- Whether any bookmaker-authorized free archive exists for in-play IPL odds. I did not verify one.
