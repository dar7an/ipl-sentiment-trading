import React from 'react'
import * as stylex from '@stylexjs/stylex'
import { tokens, global as g } from './theme.stylex'

const fmt = (v, digits = 4) => v == null ? '—' : Number(v).toFixed(digits)
const pct = (v, digits = 1) => v == null ? '—' : `${(v * 100).toFixed(digits)}%`
const signed = (v, digits = 4) => v == null ? '—' : `${v >= 0 ? '+' : ''}${Number(v).toFixed(digits)}`

function Row({ label, value }) {
  return (
    <div {...stylex.props(st.row)}>
      <span {...stylex.props(st.rowLabel)}>{label}</span>
      <span {...stylex.props(st.rowValue)}>{value}</span>
    </div>
  )
}

export default function ResearchPanel({ summary }) {
  if (!summary) return null
  const predictive = summary.predictive ?? {}
  const incremental = predictive.incremental_text_brier ?? {}
  const cricketVsMarket = predictive.cricket_market_vs_market_brier ?? {}
  const teamStrength = predictive.team_strength_incremental_brier ?? {}
  const playerLagged = predictive.player_lagged_incremental_brier ?? {}
  const playerFirstball = predictive.player_firstball_incremental_brier ?? {}
  const pregame = summary.pregame_strength ?? {}
  const pregameFull = pregame.team_plus_player_vs_intercept_brier ?? {}
  const pregamePlayer = pregame.player_lagged_vs_intercept_brier ?? {}
  const phase = summary.phase_heterogeneity ?? {}
  const phaseText = phase.second_innings_incremental_text_brier ?? {}
  const phaseMarket = phase.second_innings_cricket_market_vs_market_brier ?? {}
  const timing = summary.timing ?? {}
  const reaction = timing.strongest_reaction ?? {}
  const reddit = summary.reddit_census ?? {}
  const redditAll = summary.reddit_all_season_census ?? {}
  const redditDenovo = summary.reddit_denovo_census ?? {}
  const redditAuthorEra = summary.reddit_author_era_census ?? {}
  const constructValidity = summary.sentiment_construct_validity ?? {}
  const teamConstruct = summary.team_attributed_construct ?? {}
  const commentEra = summary.reddit_comment_era_pilot ?? {}
  const teamConstructVerdict = teamConstruct.verdict?.team_attributed_construct ?? '—'
  const teamConstructPredictive = teamConstruct.predictive_sensitivity?.implemented ? 'predictive test run' : 'no predictive test'
  const aggregateVerdict = (constructValidity.verdicts?.product_consequence ?? '—').split('.')[0]
  const retrievalMedianSeconds = commentEra.overall?.retrieval_lag_seconds_distribution?.median
  const retrievalMedianDays = retrievalMedianSeconds == null ? '—' : `~${(retrievalMedianSeconds / 86400).toFixed(1)} days`
  const causalAdequate = commentEra.causal_provenance_assessment?.adequate_for_causal_point_in_time_research_across_2016_2026
  const denovoBenchmarks = redditDenovo.benchmark_evaluation ?? {}
  const benchmarks = redditAll.benchmarks ?? reddit.benchmarks ?? {}
  const models = predictive.models ?? []
  const market = models.find(row => row.label === 'Market only')
  const cricketMarket = models.find(row => row.label === 'Cricket + market')
  const full = models.find(row => row.label === 'Cricket + market + text')

  return (
    <div {...stylex.props(g.card)}>
      <div {...stylex.props(g.cardTitle)}>Current research evidence — exploratory, not confirmatory</div>
      <div {...stylex.props(st.headline)}>{summary.headline}</div>
      <div {...stylex.props(st.grid)}>
        <div>
          <div {...stylex.props(st.section)}>Forecast quality</div>
          <Row label="market Brier/log loss" value={market ? `${fmt(market.match_mean_brier)} / ${fmt(market.match_mean_log_loss)}` : '—'} />
          <Row label="cricket+market" value={cricketMarket ? `${fmt(cricketMarket.match_mean_brier)} / ${fmt(cricketMarket.match_mean_log_loss)}` : '—'} />
          <Row label="cricket+market+text" value={full ? `${fmt(full.match_mean_brier)} / ${fmt(full.match_mean_log_loss)}` : '—'} />
          <Row label="incremental text ΔBrier (+ worse)" value={`${signed(incremental.mean_difference)} [${signed(incremental.ci_lower)}, ${signed(incremental.ci_upper)}]`} />
          <Row label="cricket+market vs market (+ worse)" value={`${signed(cricketVsMarket.mean_difference)} [${signed(cricketVsMarket.ci_lower)}, ${signed(cricketVsMarket.ci_upper)}]`} />
          <Row label="team-strength increment (+ worse)" value={`${signed(teamStrength.mean_difference)} [${signed(teamStrength.ci_lower)}, ${signed(teamStrength.ci_upper)}]`} />
          <Row label="lagged-player increment (+ worse)" value={`${signed(playerLagged.mean_difference)}, Holm p ${fmt(playerLagged.p_value_holm, 2)}`} />
          <Row label="first-ball roster scenario" value={`${signed(playerFirstball.mean_difference)}, Holm p ${fmt(playerFirstball.p_value_holm, 2)}`} />
          <Row label="phase text effect" value={`second innings ${signed(phaseText.mean_difference)}, Holm p ${fmt(phaseText.p_value_holm, 2)}`} />
          <Row label="phase market effect" value={`second innings ${signed(phaseMarket.mean_difference)}, Holm p ${fmt(phaseMarket.p_value_holm, 2)}`} />
          <Row label="team-attributed construct" value={`validation ${teamConstruct.gate_passed ? 'passed' : 'failed'}; ${teamConstructVerdict}, ${teamConstructPredictive}`} />
          <Row label="sentiment construct attribution" value={`${pct(constructValidity.team_attributed_share)} team-attributed; ${aggregateVerdict}`} />
          <Row label="cross-era comment retrieval lag" value={`median ${retrievalMedianDays}; causal evidence ${causalAdequate ? 'yes' : 'no'}`} />
          <Row label="pregame structural vs intercept" value={`${signed(pregameFull.mean_difference)}, Holm p ${fmt(pregameFull.p_value_holm, 2)}`} />
          <Row label="pregame lagged-player vs intercept" value={`${signed(pregamePlayer.mean_difference)}, Holm p ${fmt(pregamePlayer.p_value_holm, 2)}`} />
          <Row label="pregame scored matches" value={String(pregame.evaluation_scope?.evaluated_decisive_matches ?? '—')} />
        </div>
        <div>
          <div {...stylex.props(st.section)}>Timing and contamination</div>
          <Row label="sentiment leads?" value="not demonstrated" />
          <Row label="strongest reaction r" value={`${signed(reaction.mean_effect)}; placebo-adj ${signed(reaction.placebo_adjusted_mean)}`} />
          <Row label="ordering" value="boundary-contiguous; unknowable" />
          <Row label="contamination control" value={summary.contamination?.status ?? '—'} />
        </div>
        <div>
          <div {...stylex.props(st.section)}>Multi-season data coverage</div>
          <Row label="Reddit benchmark threads" value={`${benchmarks.rediscovered ?? '—'}/${benchmarks.rows ?? 6} benchmark-conditioned rediscoveries`} />
          <Row label="de novo benchmark threads" value={`${denovoBenchmarks.benchmark_validated ?? '—'}/${denovoBenchmarks.rows ?? '—'} independently validated`} />
          <Row label="de novo validated containers" value={`${redditDenovo.coverage_state_counts?.['validated-thread-observed'] ?? '—'}/${redditDenovo.denominator_match_count ?? '—'} structural rows`} />
          <Row label="author-era validated containers" value={`${redditAuthorEra.coverage_state_counts?.['validated-thread-observed'] ?? '—'}/${redditAuthorEra.denominator_match_count ?? '—'} structural rows`} />
          <Row label="comment-provenance overlap" value={`${summary.reddit_comment_provenance_pilot?.comparison?.overlap_rows_clean_top_level_archive ?? '—'}/${summary.reddit_comment_provenance_pilot?.comparison?.frozen_rows_in_successful_sample_windows ?? '—'} sampled frozen rows`} />
          <Row label="all-season structural denominator" value={`${redditAll.denominator_match_count ?? reddit.denominator_match_count ?? '—'} matches`} />
          <Row label="not scanned" value={String(redditAll.coverage_state_counts?.['not-scanned'] ?? summary.reddit_census?.coverage_state_counts?.['not-scanned'] ?? 'not scanned')} />
          <Row label="odds" value="no verified pregame or in-play source" />
          <Row label="ball clocks" value="Cricsheet quarantined" />
          <Row label="denominator evidence" value={`${summary.denominator_evidence?.captured_sources ?? '—'} captured / ${summary.denominator_evidence?.failed_sources ?? '—'} failed`} />
          <Row label="player-list joins" value={`${predictive.player_validated_joins ?? '—'}/${predictive.player_join_frozen_matches ?? '—'} validated`} />
          <Row label="instant baseline PnL/match" value={fmt(summary.execution?.instant_mean_pnl_per_match, 2)} />
          <Row label="fill participation" value={`${summary.execution?.instant_order_level_rates?.fill_participation?.numerator_count ?? '—'}/${summary.execution?.instant_order_level_rates?.denominator_count ?? '—'} instant; ${summary.execution?.conservative_order_level_rates?.fill_participation?.numerator_count ?? '—'}/${summary.execution?.conservative_order_level_rates?.denominator_count ?? '—'} conservative`} />
          <Row label="conservative fills" value={String(summary.execution?.conservative_fills ?? '—')} />
        </div>
      </div>
      <div {...stylex.props(st.limitations)}>
        {(summary.limitations ?? []).map(item => <span key={item} {...stylex.props(st.limitation)}>{item}</span>)}
      </div>
      <div {...stylex.props(st.artifacts)}>
        Evidence artifacts: {[summary.predictive?.artifact, summary.predictive?.team_strength_artifact, summary.predictive?.player_strength_artifact, summary.phase_heterogeneity?.artifact, summary.timing?.artifact, summary.execution?.artifact, summary.reddit_all_season_census?.artifact, summary.reddit_denovo_census?.artifact, summary.reddit_comment_provenance_pilot?.artifact, summary.pregame_strength?.artifact, summary.reddit_author_era_census?.artifact, summary.sentiment_construct_validity?.artifact, summary.reddit_comment_era_pilot?.artifact, summary.team_attributed_construct?.artifact].filter(Boolean).map(path => <code key={path} {...stylex.props(st.artifact)}>{path}</code>)}
      </div>
      <div {...stylex.props(st.note)}>
        Positive score differences mean the candidate is worse. Scores are out-of-sample match-level walk-forward summaries from the compromised frozen corpus. Missing inputs are abstentions; trading economics remain simulated paper accounting and are separate from forecast quality.
      </div>
    </div>
  )
}

const st = stylex.create({
  headline: { fontSize: '13.5px', lineHeight: 1.5, color: tokens.text, marginBottom: '12px' },
  grid: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '16px' },
  section: { fontSize: '11px', fontWeight: 700, color: tokens.textDim, textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: '4px' },
  row: { display: 'flex', justifyContent: 'space-between', gap: '12px', padding: '4px 0', borderBottom: `1px dashed ${tokens.border}` },
  rowLabel: { color: tokens.textDim, fontSize: '12.5px' },
  rowValue: { fontFamily: tokens.mono, fontSize: '12px', fontVariantNumeric: 'tabular-nums', textAlign: 'right' },
  limitations: { display: 'flex', gap: '5px', flexWrap: 'wrap', marginTop: '10px' },
  artifacts: { display: 'flex', gap: '5px', flexWrap: 'wrap', marginTop: '10px', fontSize: '10.5px', color: tokens.textFaint },
  artifact: { fontFamily: tokens.mono, backgroundColor: tokens.bg, border: `1px solid ${tokens.border}`, borderRadius: '4px', padding: '2px 5px' },
  limitation: { fontSize: '11px', color: tokens.textDim, backgroundColor: tokens.bg, border: `1px solid ${tokens.border}`, borderRadius: '999px', padding: '2px 8px' },
  note: { marginTop: '10px', fontSize: '12px', color: tokens.textFaint },
})
