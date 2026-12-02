# Frozen corpus integrity audit

This audit measures the stored files as they are. It does not repair timestamps or infer missing provenance.

## Summary

- Corpus: frozen IPL 2024
- Matches available: 71
- Missing match ids: 63, 66, 70
- Intervals: 3423
- Comments: 567567
- Comments outside their assigned interval window: 30289 (5.34%)
- Odds snapshots: 3122
- Odds snapshots for the wrong pair of teams: 51
- Ball rows: 17103
- Ball timestamp inversions: 94
- Duplicate ball timestamps: 5
- Balls whose own update time is earlier than a prior ball's update (causal-order delay): 1975; maximum 1234.2 minutes
- Boundary quotes without archived proof of availability at the decision boundary: 3122 of 3122
- Matches without comments: 69, 71
- Bookmakers in archived source: draftkings (5 matches); fanduel (66 matches)

## Matches requiring quarantine or manual review

| Match | Teams | Issues | Comments outside window |
|---:|---|---|---:|
| 1 | Royal Challengers Bengaluru vs Chennai Super Kings | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 2 | Delhi Capitals vs Punjab Kings | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 3 | Kolkata Knight Riders vs Sunrisers Hyderabad | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 7 | Chennai Super Kings vs Gujarat Titans | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 9 | Rajasthan Royals vs Delhi Capitals | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 10 | Royal Challengers Bengaluru vs Kolkata Knight Riders | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 11 | Lucknow Super Giants vs Punjab Kings | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 12 | Sunrisers Hyderabad vs Gujarat Titans | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 13 | Delhi Capitals vs Chennai Super Kings | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 15 | Lucknow Super Giants vs Royal Challengers Bengaluru | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 16 | Kolkata Knight Riders vs Delhi Capitals | comments-outside-interval-window, nonmonotonic-ball-timestamps, ball-causality-delay | 2 |
| 17 | Gujarat Titans vs Punjab Kings | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 20 | Mumbai Indians vs Delhi Capitals | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 21 | Lucknow Super Giants vs Gujarat Titans | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 22 | Kolkata Knight Riders vs Chennai Super Kings | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 24 | Rajasthan Royals vs Gujarat Titans | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 26 | Lucknow Super Giants vs Delhi Capitals | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 27 | Punjab Kings vs Rajasthan Royals | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 28 | Lucknow Super Giants vs Kolkata Knight Riders | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 30 | Sunrisers Hyderabad vs Royal Challengers Bengaluru | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 31 | Kolkata Knight Riders vs Rajasthan Royals | odds-team-mismatch, nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 32 | Gujarat Titans vs Delhi Capitals | inverted-interval-times, nonmonotonic-interval-times, comments-outside-interval-window, nonmonotonic-ball-timestamps, ball-causality-delay | 3176 |
| 33 | Mumbai Indians vs Punjab Kings | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 35 | Sunrisers Hyderabad vs Delhi Capitals | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 36 | Kolkata Knight Riders vs Royal Challengers Bengaluru | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 38 | Mumbai Indians vs Rajasthan Royals | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 39 | Chennai Super Kings vs Lucknow Super Giants | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 40 | Delhi Capitals vs Gujarat Titans | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 44 | Lucknow Super Giants vs Rajasthan Royals | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 45 | Gujarat Titans vs Royal Challengers Bengaluru | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 46 | Chennai Super Kings vs Sunrisers Hyderabad | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 47 | Delhi Capitals vs Kolkata Knight Riders | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 48 | Mumbai Indians vs Lucknow Super Giants | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 50 | Sunrisers Hyderabad vs Rajasthan Royals | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 51 | Kolkata Knight Riders vs Mumbai Indians | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 52 | Gujarat Titans vs Royal Challengers Bengaluru | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 53 | Chennai Super Kings vs Punjab Kings | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 58 | Royal Challengers Bengaluru vs Punjab Kings | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 59 | Gujarat Titans vs Chennai Super Kings | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 60 | Kolkata Knight Riders vs Mumbai Indians | comments-outside-interval-window, nonmonotonic-ball-timestamps, ball-causality-delay | 12 |
| 61 | Rajasthan Royals vs Chennai Super Kings | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 62 | Royal Challengers Bengaluru vs Delhi Capitals | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 64 | Delhi Capitals vs Lucknow Super Giants | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 65 | Rajasthan Royals vs Punjab Kings | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 67 | Lucknow Super Giants vs Mumbai Indians | comments-outside-interval-window | 10 |
| 68 | Royal Challengers Bengaluru vs Chennai Super Kings | inverted-interval-times, nonmonotonic-interval-times, comments-outside-interval-window, nonmonotonic-ball-timestamps, ball-causality-delay | 27089 |
| 69 | Punjab Kings vs Sunrisers Hyderabad | inverted-interval-times, nonmonotonic-interval-times, no-comments | 0 |
| 71 | Sunrisers Hyderabad vs Kolkata Knight Riders | inverted-interval-times, nonmonotonic-interval-times, no-comments, nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 72 | Royal Challengers Bengaluru vs Rajasthan Royals | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |
| 73 | Sunrisers Hyderabad vs Rajasthan Royals | nonmonotonic-ball-timestamps, ball-causality-delay | 0 |

## Standing limitations

Every match currently lacks playing-XI data and machine-readable source provenance. Timestamps are stored as naive local wall times, and comment upvotes were captured retrospectively rather than as they appeared at decision time.

