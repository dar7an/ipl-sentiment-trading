# Cricsheet player-list linkage and coverage

Generated: 2026-12-02T20:13:30.540998+00:00

## Source interpretation

- Players field: Cricsheet info.players lists players officially involved in a match, including the starting eleven and replacements; it is not treated as a validated pure playing XI.
- Timing: Cricsheet supplies date-only match metadata and no XI announcement or player-list publication time.
- Delivery clock: No per-delivery wall-clock time is present or inferred.

## Immutable artifact

| Field | Value |
|---|---|
| Source URL | `https://cricsheet.org/downloads/ipl_json.zip` |
| SHA-256 | `46ff2f5e41147510a55502e52ea8761b216a319974cad907d6ff2d8c2d4be495` |
| Bytes | 5214168 |

## Frozen 2024 structural join validation

| Quantity | Count/value |
|---|---:|
| Frozen matches | 71 |
| Cricsheet 2024 matches | 71 |
| Validated joins | 71 |
| Mismatched joins | 0 |
| Missing Cricsheet joins | 0 |
| Structural denominator | 74 |
| Frozen gaps absent from both sources | [63, 66, 70] |
| Frozen gaps present in Cricsheet | [] |

Validation rule: exact structural league number or playoff stage, exact date, and exact canonical two-team set must all agree. Failures remain unjoined.

## Player-feature coverage

| Quantity | Count/value |
|---|---:|
| Matches with causal lagged features | 71 |
| Matches with first-ball scenario features | 71 |
| Target joins validated | 71 |
| Official players-list size range | 11–13 |
| Eligible history matches per target | 1024–1094 |
| Post-2024 seasons present but excluded | [2025, 2026] |

Larger than eleven player-list sizes are expected because Cricsheet includes replacements; they are not interpreted as invalid and are not reclassified as pure XIs.

## Non-validated join rows

None. All frozen corpus rows that were present passed strict validation.

## Limitations

- This report validates structural joins only; it does not validate XI announcement or replacement publication times.
- The first-ball scenario is not proof that the complete official players list was public at the first ball.
- Cricsheet's date-only metadata is conservative for cross-date history but cannot resolve same-day visibility without the frozen terminal-ball proxy.
