# Adversarial review response — 2026-12-02

An independent SWE-2.1 reviewer attempted to invalidate the integrated research platform at commit `467861a`. The original review found three critical defects, three high-severity defects, four medium-severity defects, and two documentation/UI defects. This file records the disposition so the critique is not lost or selectively summarized.

## Critical findings and disposition

| Finding | Disposition |
|---|---|
| C1. Post-outcome intervals were scored as live predictions | **Fixed.** Terminal intervals are now censored at the terminal canonical delivery update proxy, and counts are exposed in experiment reports. Exact completion time remains unverified because the frozen feed does not store it. |
| C2. Market and ball inputs at exactly the decision timestamp violated the strict `< t` boundary | **Fixed conservatively.** Market snapshots and ball updates must now be strictly earlier than the decision boundary. Equality is admitted only at a later boundary. This materially reduces market freshness and is a data-provenance limitation, not evidence that the data were truly unavailable. |
| C3. Jev text extraction was structurally exposed to cricket and market context | **Fixed architecturally.** The default Jev mode is now `separate`: comment attribution is text-only, while market/cricket judgments occur in a distinct context-only call. `text_only` is stricter; `legacy_joint` remains only for explicit replication/contamination comparisons. Historical-memory contamination cannot be ruled out. |

## High-severity findings and disposition

| Finding | Disposition |
|---|---|
| H1. `core_ready` could be true with one row per modality | **Fixed.** Presence is now exposed separately as `has_any_core_evidence`; `core_ready` requires explicit positive sufficiency thresholds for every core facet. |
| H2. Stake sizing used cash plus original stake exposure rather than marked equity | **Fixed.** Percentage-of-equity sizing now uses the latest marked equity path. |
| H3. Cross-innings correction rows could violate causal ordering | **Fixed.** Innings reconstruction now groups deliveries by batting team in first-appearance order rather than relying on contiguous file segments. Super-over/multi-innings-per-team formats remain outside the current IPL replay contract. |

## Medium/low findings and disposition

| Finding | Disposition |
|---|---|
| M1. Latency-delayed fills were booked immediately | **Fixed.** Positive-latency proposals now remain pending simulated orders until the first replay boundary at or after their execution timestamp. They do not affect cash, exposure, equity, or no-pyramiding before activation; activation revalidates account and market-availability constraints, and orders still pending at replay end expire unfilled. The remaining limitation is replay-boundary granularity rather than immediate booking. |
| M2. Gate-veto accounting under-reported unfilled stake after capacity reduction | **Fixed earlier.** Vetoes now report the full requested stake as unfilled. |
| M3. Jev aggregation used hard argmax attribution despite claiming probability attribution | **Fixed.** Team probability mass now contributes to the corresponding team even when another team is the argmax; hard volume remains a separate count. |
| M4. One-match paired comparisons emitted zero-width confidence intervals | **Fixed.** Single-cluster uncertainty intervals are now reported as not estimable. |
| L1. README presented a stale gate-on final-match example as current evidence | **Fixed.** The README now labels it as a historical exploratory example and points readers to versioned experiment reports. |
| L2. UI revealed the frozen winner during early replay inspection | **Fixed.** Settlement winner text is hidden until the final replay position. |

## Scientific consequences

The strict-timestamp correction is deliberately conservative. Because frozen bookmaker updates often coincide exactly with interval ends, market inputs are now effectively carried forward to a later decision boundary. This protects the strict information-ordering rule but can make the market baseline look worse than a truly contemporaneous market feed. The correct interpretation is not “the market is weak”; it is that this corpus cannot prove precise quote availability.

The terminal-censoring and strict-boundary corrections do not rescue the frozen corpus for confirmatory inference. They reduce known leakage paths while leaving unresolved provenance problems: bookmaker `last_update` is not archived receipt time, timestamps are naive local wall times, exact match completion is not stored, some matches have irreconcilable date alignment, and Reddit collection artifacts remain imperfectly understood.

The LLM controls reduce independent failure modes but cannot prove non-contamination. Jev can still recognize matches from players, scorelines, memes, venues, or distinctive events; anonymization and counterfactual arms are therefore necessary experimental controls rather than certifications.
