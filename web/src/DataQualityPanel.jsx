import React from 'react'
import * as stylex from '@stylexjs/stylex'
import { tokens, global as g } from './theme.stylex'

function Chip({ label, value, tone }) {
  const toneStyle = tone === 'good' ? st.good : tone === 'bad' ? st.bad : tone === 'warn' ? st.warn : null
  return <span {...stylex.props(g.chip, toneStyle)}>{label} <b {...stylex.props(st.chipVal)}>{value}</b></span>
}

function Stat({ label, value }) {
  return (
    <div {...stylex.props(st.stat)}>
      <span {...stylex.props(st.statLabel)}>{label}</span>
      <span {...stylex.props(st.mono)}>{value}</span>
    </div>
  )
}

const fmt = (v, digits = 1) => v == null ? '—' : Number(v).toFixed(digits)
const pct = (v, digits = 1) => v == null ? '—' : `${(v * 100).toFixed(digits)}%`

export default function DataQualityPanel({ result, row }) {
  const quality = result?._data_quality ?? {}
  const provenance = quality.odds_provenance ?? {}
  const issues = quality.issues ?? []
  const limitations = quality.limitations ?? []
  const quarantinedTotal = (result?.intervals ?? [])
    .reduce((sum, iv) => sum + (iv.sentiment?.excluded_comments ?? 0), 0)
  const currentQuarantined = row?.sentiment?.excluded_comments ?? 0
  const verdict = row?.sentiment?.interval_verdict
  const proposalExecution = row?.live_features?.execution ?? {}
  const executionEvents = row?.live_features?.execution_events ?? []
  const activationExecution = row?.fill
    ? executionEvents.find(event => event.order_id && event.order_id === row.fill.order_id)
    : null
  const execution = activationExecution ?? proposalExecution
  const boundaryUnverified = provenance.boundary_quotes_unverified
  const boundaryTotal = provenance.boundary_quotes

  return (
    <div {...stylex.props(g.card)}>
      <div {...stylex.props(g.cardTitle)}>Data quality, quarantine & uncertainty</div>
      <div {...stylex.props(st.chipRow)}>
        <Chip label="corpus issues" value={issues.length ? String(issues.length) : 'none flagged'} tone={issues.length ? 'warn' : 'good'} />
        <Chip label="quarantined comments" value={quarantinedTotal.toLocaleString()} tone={quarantinedTotal ? 'bad' : 'good'} />
        <Chip label="this interval" value={currentQuarantined.toLocaleString()} tone={currentQuarantined ? 'warn' : undefined} />
        <Chip label="boundary quotes unverified" value={`${boundaryUnverified ?? '—'}/${boundaryTotal ?? '—'}`} tone={boundaryUnverified ? 'bad' : 'good'} />
        {result?.missing_xi && <Chip label="playing XI" value="missing" tone="warn" />}
        <Chip label="upvotes" value="retrospective" tone="warn" />
      </div>

      <div {...stylex.props(st.columns)}>
        <div>
          <div {...stylex.props(st.sectionTitle)}>Coverage</div>
          <Stat label="comments" value={(quality.comments ?? 0).toLocaleString()} />
          <Stat label="zero-comment intervals" value={String(quality.zero_comment_intervals ?? 0)} />
          <Stat label="odds snapshots" value={String(quality.odds_snapshots ?? 0)} />
          <Stat label="ball rows" value={String(quality.ball_feed_rows ?? 0)} />
          <Stat label="max odds gap" value={quality.max_odds_gap_minutes == null ? '—' : `${fmt(quality.max_odds_gap_minutes)} min`} />
        </div>

        <div>
          <div {...stylex.props(st.sectionTitle)}>Point-in-time integrity</div>
          <Stat label="comments outside windows" value={(quality.comments_outside_interval_window ?? 0).toLocaleString()} />
          <Stat label="ball timestamp inversions" value={String(quality.ball_timestamp_inversions ?? 0)} />
          <Stat label="duplicate ball timestamps" value={String(quality.duplicate_ball_timestamps ?? 0)} />
          <Stat label="quote age + latency" value={execution.effective_quote_age_seconds == null ? '—' : `${fmt(execution.effective_quote_age_seconds, 0)}s`} />
          <Stat label="overround" value={pct(row?.market?.overround, 2)} />
        </div>

        <div>
          <div {...stylex.props(st.sectionTitle)}>Model uncertainty</div>
          <Stat label="regime" value={verdict?.regime ?? '—'} />
          <Stat label="signal quality" value={verdict?.signal_quality == null ? '—' : fmt(verdict.signal_quality, 2)} />
          <Stat label="odds-stale judgment" value={verdict?.odds_stale == null ? '—' : fmt(verdict.odds_stale, 2)} />
          <Stat label="shrinkage α" value={row?.signal?.alpha == null ? '—' : fmt(row.signal.alpha, 2)} />
          <Stat label="execution status" value={execution.status ? `${execution.status} · ${execution.reason}` : '—'} />
        </div>
      </div>

      {issues.length > 0 && (
        <div {...stylex.props(st.issueLine)}><b>Issues:</b> {issues.join(', ')}</div>
      )}
      <div {...stylex.props(st.limitations)}>
        {limitations.map(item => <span key={item} {...stylex.props(st.limitation)}>{item}</span>)}
      </div>
      <div {...stylex.props(st.note)}>
        Execution liquidity and costs are explicit assumptions, not observed market depth. Pending simulated orders do not affect the ledger before their execution timestamp; missing or stale quotes are not replaced with fabricated prices.
      </div>
    </div>
  )
}

const st = stylex.create({
  chipRow: { display: 'flex', gap: '6px', flexWrap: 'wrap', marginBottom: '12px' },
  chipVal: { color: tokens.text, fontWeight: 600, marginLeft: '2px' },
  good: { color: tokens.green, backgroundColor: tokens.greenSoft, borderColor: `${tokens.green}30` },
  bad: { color: tokens.red, backgroundColor: tokens.redSoft, borderColor: `${tokens.red}30` },
  warn: { color: tokens.amber, backgroundColor: tokens.amberSoft, borderColor: `${tokens.amber}30` },
  columns: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))', gap: '16px' },
  sectionTitle: { fontSize: '11px', fontWeight: 700, color: tokens.textDim, textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: '4px' },
  stat: { display: 'flex', justifyContent: 'space-between', gap: '12px', padding: '4px 0', borderBottom: `1px dashed ${tokens.border}` },
  statLabel: { color: tokens.textDim, fontSize: '12.5px' },
  mono: { fontFamily: tokens.mono, fontSize: '12px', fontVariantNumeric: 'tabular-nums', textAlign: 'right' },
  issueLine: { marginTop: '10px', fontSize: '12.5px', color: tokens.amber },
  limitations: { display: 'flex', gap: '5px', flexWrap: 'wrap', marginTop: '8px' },
  limitation: { fontSize: '11px', color: tokens.textDim, backgroundColor: tokens.bg, border: `1px solid ${tokens.border}`, borderRadius: '999px', padding: '2px 8px' },
  note: { marginTop: '10px', fontSize: '12px', color: tokens.textFaint },
})
