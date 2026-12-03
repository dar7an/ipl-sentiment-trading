# Independent validation of Cricsheet IPL structural denominators

Generated: `2026-12-02T17:14:45.536332+00:00`
Public-source retrieval date recorded for the curated evidence: `2026-12-02`

Scope: scheduled-match structure only. This report does not validate delivery clocks, score correctness, historical odds, social sentiment, or official persistent match IDs. The repository keys remain prototype join keys, even when their cardinality and shape are corroborated.

## Season-level result

| Season | Status | Independent denominator | Prototype denominator | Cricsheet files / expected files | League gaps | Zero-ball evidence | Partial-play no-results |
|---:|---|---:|---:|---:|---|---|---|
| 2016 | corroborated | 60 | 60 | 60/60 | none | none | none |
| 2017 | corroborated | 60 | 60 | 59/59 | 29 | 29 | none |
| 2018 | corroborated | 60 | 60 | 60/60 | none | none | none |
| 2019 | corroborated | 60 | 60 | 60/60 | none | none | 49 |
| 2020 | corroborated | 60 | 60 | 60/60 | none | none | none |
| 2021 | corroborated | 60 | 60 | 60/60 | none | none | none |
| 2022 | corroborated | 74 | 74 | 74/74 | none | none | none |
| 2023 | corroborated | 74 | 74 | 74/74 | none | none | 45 |
| 2024 | corroborated | 74 | 74 | 71/71 | 63,66,70 | 63,66,70 | none |
| 2025 | corroborated | 74 | 74 | 74/74 | none | none | 44,55,58 |
| 2026 | corroborated | 74 | 74 | 74/74 | none | none | 12 |

## Interpretation

- A zero-ball abandonment is a real scheduled match but has no deliveries for a ball-by-ball artifact to contain. Its absence from Cricsheet is therefore consistent with a real scheduling/cancellation artifact rather than an unexplained Cricsheet omission.
- A partial-play no-result can still have deliveries. Such matches should remain present in Cricsheet and do not reduce the structural denominator.
- The canonical playoff shape is Qualifier 1, Eliminator, Qualifier 2, Final in every validated season. Cricsheet's 2016 `Elimination Final` label is a naming variant normalized to `Eliminator`; official IPL copy sometimes says `Grand Final` rather than `Final`.
- Official IPL schedule tables may number playoff rows (for example 71-74 in 2024), while Cricsheet playoff events omit `event.match_number`; stage keys are therefore prototype structural keys, not official IDs.

## Contradictions and unresolved uncertainty

- 2019: uncertainty — The official article supports the 56-match league denominator through eight teams in home-and-away format; ESPNcricinfo's enumeration is the direct independent numbering cross-check.

## Source evidence

### 2016
- `ipl2016-m56-playoffs` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/preview-m56-dd-vs-rcb-1djq1chj>
  - Establishes: Calls match 56 the final league fixture of IPL 2016. Lists the playoff sequence as Qualifier 1, Eliminator, Qualifier 2, and Grand Final.
  - Does not establish: Does not enumerate every league fixture or prove the correctness of any ball-by-ball payload.
- `espn-schedule-2016` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2016-968923/match-schedule-fixtures-and-results>
  - Establishes: Season schedule/results enumerate league matches numbered through 56, followed by Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not assign the repository's prototype match keys, validate Cricsheet payload contents, or explain source omissions by itself.

### 2017
- `ipl2017-fixtures` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/vivo-indian-premier-league-2017-fixtures-announced>
  - Establishes: Says each IPL 2017 team was scheduled for 14 matches, seven at home.
  - Does not establish: Does not by itself enumerate all match numbers or prove which matches were abandoned.
- `ipl2017-60-matches` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/vivo-ipl-lines-up-the-best-global-broadcasters-for-fans-across-the-world-6lwx3kia>
  - Establishes: Describes IPL 2017 as a 60-match tournament.
  - Does not establish: Does not split the total into league and playoff matches.
- `ipl2017-playoffs` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/venues-for-vivo-ipl-2017-playoff-matches-confirmed>
  - Establishes: Lists four IPL 2017 playoff matches: Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not establish league-stage numbering or total season count.
- `ipl2017-match29-official` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/matches/0c42ae3c-bcfd-4240-bdcf-69f59788eef4/royal-chal-bangalore-vs-sunrisers-hyderabad/match-details>
  - Establishes: Official match centre identifies RCB vs SRH as Match 29 on 25 Apr 2017 and says it was abandoned without a ball bowled.
  - Does not establish: Does not state whether a Cricsheet JSON should exist.
- `ipl2017-match29-espn` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2017-1078425/royal-challengers-bangalore-vs-sunrisers-hyderabad-29th-match-1082619/match-report>
  - Establishes: Independently reports Match 29 as abandoned without a toss after rain.
  - Does not establish: Does not state whether a Cricsheet JSON should exist.
- `espn-schedule-2017` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2017-1078425/match-schedule-fixtures-and-results>
  - Establishes: Season schedule/results enumerate league matches numbered through 56, followed by Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not assign the repository's prototype match keys, validate Cricsheet payload contents, or explain source omissions by itself.

### 2018
- `ipl2018-60-matches` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/vivo-ipl-lines-up-the-best-global-broadcasters-for-fans-across-the-world>
  - Establishes: Describes IPL 2018 as a 60-match tournament.
  - Does not establish: Does not split the total into league and playoff matches.
- `ipl2018-m56` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/preview-m56-csk-vs-kxip>
  - Establishes: Calls match 56 the final league fixture of IPL 2018.
  - Does not establish: Does not enumerate every league fixture.
- `ipl2018-playoffs` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/two-playoff-matches-to-be-played-at-eden-gardens-kolkata>
  - Establishes: Lists four IPL 2018 playoff matches: Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not establish league-stage numbering or total season count.
- `espn-schedule-2018` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2018-1131611/match-schedule-fixtures-and-results>
  - Establishes: Season schedule/results enumerate league matches numbered through 56, followed by Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not assign the repository's prototype match keys, validate Cricsheet payload contents, or explain source omissions by itself.

### 2019
- `ipl2019-league-schedule` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-full-schedule-for-league-stage-of-vivo-ipl-2019>
  - Establishes: Announces the full IPL 2019 league-stage schedule and says each of the eight franchises would play seven home games in a home-and-away format.
  - Does not establish: The article itself does not print the arithmetic result 56 or enumerate playoff matches.
- `ipl2019-playoffs` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/ipl-announces-venues-for-the-vivo-ipl-2019-playoffs-and-final>
  - Establishes: Lists four IPL 2019 playoff matches: Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not establish league-stage numbering or total season count.
- `nr2019-49` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2019-1165643/royal-challengers-bangalore-vs-rajasthan-royals-49th-match-1178424/full-scorecard>
  - Establishes: IPL 2019 Match 49 was a no-result after partial play, so ball-by-ball records can exist despite no result.
  - Does not establish: Does not bear on whether unrelated zero-ball matches should have Cricsheet JSON files.
- `espn-schedule-2019` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2019-1165643/match-schedule-fixtures-and-results>
  - Establishes: Season schedule/results enumerate league matches numbered through 56, followed by Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not assign the repository's prototype match keys, validate Cricsheet payload contents, or explain source omissions by itself.

### 2020
- `ipl2020-league-schedule` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-schedule-for-dream11-ipl-2020>
  - Establishes: Allocates the IPL 2020 league-stage fixtures as 24 matches in Dubai, 20 in Abu Dhabi, and 12 in Sharjah, totaling 56 league matches.
  - Does not establish: Does not itself enumerate playoff stages or prove every fixture was completed.
- `ipl2020-playoffs` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-schedule-and-venue-details-for-playoffs-and-womens-t20-challenge-2020>
  - Establishes: Lists four IPL 2020 playoff matches: Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not establish league-stage numbering or total season count.
- `espn-schedule-2020` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2020-21-1210595/match-schedule-fixtures-and-results>
  - Establishes: Season schedule/results enumerate league matches numbered through 56, followed by Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not assign the repository's prototype match keys, validate Cricsheet payload contents, or explain source omissions by itself.

### 2021
- `ipl2021-schedule` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-schedule-for-vivo-ipl-2021>
  - Establishes: Explicitly says IPL 2021 had 56 league matches in the original schedule.
  - Does not establish: Does not reflect the later UAE resumption or establish actual completion.
- `ipl2021-remainder` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-schedule-for-remainder-of-vivo-ipl-2021-in-uae>
  - Establishes: Says 31 remaining matches were scheduled after suspension, names the final league game, and lists Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not enumerate all 56 league match numbers in the article text.
- `espn-schedule-2021` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2021-1249214/match-schedule-fixtures-and-results>
  - Establishes: Season schedule/results enumerate league matches numbered through 56, followed by Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not assign the repository's prototype match keys, validate Cricsheet payload contents, or explain source omissions by itself.

### 2022
- `ipl2022-schedule` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-schedule-for-tata-ipl-2022>
  - Establishes: Explicitly says IPL 2022 would have 70 league matches and 4 playoff games.
  - Does not establish: At announcement time it did not name all playoff venues or prove actual completion.
- `ipl2022-playoffs` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-schedule-and-venue-details-for-tata-ipl-playoffs-and-womens-t20-challenge-2022>
  - Establishes: Lists four IPL 2022 playoff matches: Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not establish league-stage numbering.
- `espn-schedule-2022` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/indian-premier-league-2022-1298423/match-schedule-fixtures-and-results>
  - Establishes: Season schedule/results enumerate league matches numbered through 70, followed by Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not assign the repository's prototype match keys, validate Cricsheet payload contents, or explain source omissions by itself.

### 2023
- `ipl2023-schedule` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-schedule-for-tata-ipl-2023>
  - Establishes: Explicitly says IPL 2023 would have 70 league-stage matches.
  - Does not establish: At announcement time it did not name playoff venues or prove actual completion.
- `ipl2023-playoffs` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-schedule-and-venue-details-for-tata-ipl-2023-playoffs-and-final>
  - Establishes: Lists four IPL 2023 playoff matches: Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not establish league-stage numbering.
- `nr2023-45` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/indian-premier-league-2023-1345038/lucknow-super-giants-vs-chennai-super-kings-45th-match-1359519/match-report>
  - Establishes: IPL 2023 Match 45 was a no-result after 19.2 overs of the first innings.
  - Does not establish: Does not bear on whether unrelated zero-ball matches should have Cricsheet JSON files.
- `espn-schedule-2023` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/indian-premier-league-2023-1345038/match-schedule-fixtures-and-results>
  - Establishes: Season schedule/results enumerate league matches numbered through 70, followed by Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not assign the repository's prototype match keys, validate Cricsheet payload contents, or explain source omissions by itself.

### 2024
- `ipl2024-schedule-pdf` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/cms/files/jot2qw8s50z1/5IJ3WQSvV6qNcSdb9SmK80/1eb887bd527570021a74ea2f08123150/1711346895837_TATA_IPL_2024_Schedule_F.pdf>
  - Establishes: The official schedule table numbers rows 1-70 as league fixtures and rows 71-74 as Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: It is a schedule, not proof that every fixture was played; rows may change under BCCI discretion.
- `ipl2024-match63-official` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/tata-ipl-2024-match-63-gt-vs-kkr-match-report>
  - Establishes: Says IPL 2024 Match 63, GT vs KKR, was abandoned without a ball bowled after persistent rain.
  - Does not establish: Does not state whether a Cricsheet JSON should exist.
- `ipl2024-match66-official` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/tata-ipl-2024-match-66-srh-vs-gt-match-report>
  - Establishes: Says IPL 2024 Match 66, SRH vs GT, was washed out without a ball bowled and without a toss.
  - Does not establish: Does not state whether a Cricsheet JSON should exist.
- `ipl2024-match70-official` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/tata-ipl-2024-match-70-rr-vs-kkr-match-report>
  - Establishes: Says IPL 2024 Match 70, RR vs KKR, was abandoned without a ball bowled; unlike matches 63/66, a toss occurred and the match had been reduced to seven overs a side.
  - Does not establish: Does not state whether a Cricsheet JSON should exist.
- `ipl2024-match70-espn` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/indian-premier-league-2024-1410320/rajasthan-royals-vs-kolkata-knight-riders-70th-match-1426308/match-report>
  - Establishes: Independently confirms the Match 70 washout, late toss, and no play.
  - Does not establish: Does not state whether a Cricsheet JSON should exist.
- `espn-schedule-2024` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/indian-premier-league-2024-1410320/match-schedule-fixtures-and-results>
  - Establishes: Season schedule/results enumerate league matches numbered through 70, followed by Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not assign the repository's prototype match keys, validate Cricsheet payload contents, or explain source omissions by itself.

### 2025
- `ipl2025-schedule` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-schedule-for-tata-ipl-2025>
  - Establishes: Explicitly describes IPL 2025 as a 74-match season and names the playoff stages.
  - Does not establish: The original playoff venues/dates were later revised after suspension; the count claim remains separate.
- `ipl2025-playoffs` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/schedule-for-tata-ipl-2025-playoffs-announced>
  - Establishes: Says the playoffs followed 70 league-stage matches and lists Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not enumerate league match numbers.
- `nr2025-44` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2025-1449924/kolkata-knight-riders-vs-punjab-kings-44th-match-1473481/match-report>
  - Establishes: IPL 2025 Match 44 was a no-result after partial play, so ball-by-ball records can exist despite no result.
  - Does not establish: Does not bear on whether unrelated zero-ball matches should have Cricsheet JSON files.
- `nr2025-55` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2025-1449924/sunrisers-hyderabad-vs-delhi-capitals-55th-match-1473492/match-report>
  - Establishes: IPL 2025 Match 55 was abandoned after the first innings, leaving a no-result with ball data.
  - Does not establish: Does not bear on whether unrelated zero-ball matches should have Cricsheet JSON files.
- `nr2025-58` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/story/ipl-2025-pbks-dc-match-in-dharamsala-abandoned-after-floodlight-failure-1485421>
  - Establishes: IPL 2025 Match 58 was abandoned after 10.1 overs because of a significant technical/floodlight failure.
  - Does not establish: Does not bear on whether unrelated zero-ball matches should have Cricsheet JSON files.
- `espn-schedule-2025` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2025-1449924/match-schedule-fixtures-and-results>
  - Establishes: Season schedule/results enumerate league matches numbered through 70, followed by Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not assign the repository's prototype match keys, validate Cricsheet payload contents, or explain source omissions by itself.

### 2026
- `ipl2026-first-phase` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-schedule-for-first-phase-of-tata-ipl-2026>
  - Establishes: Says the first IPL 2026 league-schedule phase contained 20 matches.
  - Does not establish: Does not alone establish the full-season denominator.
- `ipl2026-second-phase` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-schedule-for-second-phase-of-tata-ipl-2026>
  - Establishes: Says the remainder of the IPL 2026 league stage comprised 50 matches.
  - Does not establish: Does not name playoff stages or prove final completion.
- `ipl2026-playoffs` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/schedule-for-tata-ipl-2026-playoffs-announced-ahmedabad-to-host-grand-finale>
  - Establishes: Refers to 70 IPL 2026 league-stage matches and lists Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not enumerate league match numbers.
- `nr2026-12` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2026-1510719/kolkata-knight-riders-vs-punjab-kings-12th-match-1527685/full-scorecard>
  - Establishes: IPL 2026 Match 12 was a no-result after 3.4 overs, so ball-by-ball records can exist despite no result.
  - Does not establish: Does not bear on whether unrelated zero-ball matches should have Cricsheet JSON files.
- `espn-schedule-2026` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2026-1510719/match-schedule-fixtures-and-results>
  - Establishes: Season schedule/results enumerate league matches numbered through 70, followed by Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not assign the repository's prototype match keys, validate Cricsheet payload contents, or explain source omissions by itself.
