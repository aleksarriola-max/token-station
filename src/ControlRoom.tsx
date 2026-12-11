import { useEffect, useState } from 'react'
import './station.css'
import { IssuerCaptureDetails, type IssuerCapture } from './IssuerMonitor'
import { usePlayOnChange } from './winter'
import { PERSONAS, type Persona } from './api'
import { reviewFetch, reviewRequest } from './reviewFetch'
import { currentAlert, currentWeight, gauge, pct, positionOf, previousWeight, publisher, type Position, type WatchedAudit } from './controlRoomModel'

export type Evidence = { fund: string; value: string | number | null; status: string; source: string; date: string }
export type ControlAudit = WatchedAudit & { persona: Persona }
type RevisionLike = { sequence: number; trigger?: { fund: string; as_of: string; source: string } | null; result: { portfolio_positions: Position[] } }
type Candidate = { id: string; fund: string; as_of: string; source: string; positions: Record<string, number>; baseline_positions?: Record<string, number>; prior: { positions: Record<string, number> } | null }

export function EvidenceList({ rows }: { rows: Evidence[] }) {
  if (!rows.length) return <p className="cr-gap">No evidence on record.</p>
  return <ul>{rows.map((row, index) => <li key={index}>
    {row.fund.toUpperCase()} → {row.value ?? 'Amount unresolved'} · {row.status} · <a href={row.source}>{row.date}</a>
  </li>)}</ul>
}

const label = (p: Persona) => PERSONAS.find(x => x.id === p)?.label ?? p

/**
 * The selected audit in one place: saved limit, previous and current weight, the approved source behind them,
 * any pending issuer publication, and the destination comparison. Values come from the persisted audit only.
 */
export function ControlRoom({ item, revisions, onOpen, onEvidenceSubmitted, onPriceDestination, example, version = 0 }: {
  item: ControlAudit; revisions: RevisionLike[]; onOpen: (id: string) => void; onEvidenceSubmitted: () => void
  onPriceDestination: (target: string, maximum: number, weight: number | null) => Promise<void>; example: string | null; version?: number
}) {
  const [exportError, setExportError] = useState('')
  async function exportAudit() {
    setExportError('')
    try {
      const packet = await reviewRequest<unknown>('/api/audit-packet?audit=' + item.id)
      const url = URL.createObjectURL(new Blob([JSON.stringify(packet, null, 2)], {type: 'application/json'}))
      const link = document.createElement('a')
      link.href = url
      link.download = 'token-station-audit-' + item.id.slice(0, 12) + '.json'
      link.click()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (error) { setExportError(String(error)) }
  }
  const O = item.origin.toUpperCase(), T = item.target.toUpperCase()
  const latest = revisions[0]
  const latestPos = positionOf(latest?.result.portfolio_positions, item.target, item.origin)
  const current = currentWeight(item, latestPos)
  const previous = previousWeight(item, revisions[1]?.result.portfolio_positions)
  const alert = currentAlert(item)
  const g = item.limitBps != null ? gauge(item.limitBps, current, previous) : null
  const approved = alert ? { source: alert.source, date: alert.date }
    : current != null && latestPos ? { source: latestPos.source, date: latestPos.date }
    : latest?.trigger ? { source: latest.trigger.source, date: latest.trigger.as_of } : null
  const revision = latest?.sequence ?? item.revisions

  // Gauge motion is tied to an approval committing: the current weight of this audit changes after mount.
  const reading = `${item.id}:${current ?? ''}:${item.limitBps ?? ''}`
  const crossings = usePlayOnChange(reading, (prev, next) => String(prev).split(':')[0] === String(next).split(':')[0] && g?.state === 'crossed')
  const [pending, setPending] = useState<Candidate[]>([])
  useEffect(() => {
    let live = true
    reviewFetch('/api/candidates').then(r => r.ok ? r.json() : { candidates: [] })
      .then((b: { candidates?: Candidate[] }) => { if (live) setPending((b.candidates ?? []).filter(c => c.fund === item.target)) })
      .catch(() => { if (live) setPending([]) })
    return () => { live = false }
  }, [item.target, item.revisions, item.weight, version])

  return <section className="cr" aria-labelledby="cr-title">
    <small className="cr-eyebrow">CONTROL ROOM{example ? ' · ' + example : ''}</small>
    <h2 id="cr-title" className="cr-title">{O} → {T}</h2>
    <p className="cr-muted">{label(item.persona)} · {item.limitBps != null ? `Saved maximum ${O} weight in ${T} portfolio` : `No exposure limit saved for ${O} in ${T}`}</p>
    <div className="cr-split">
      <div className="cr-card">
        {g ? <>
          <h3>{g.headline}</h3>
          {g.state === 'unknown'
            ? <p>The approved evidence does not report {O}'s weight in {T}. A dated {T} portfolio disclosure is needed before this limit can be checked.</p>
            : <p><strong className="cr-big">{pct(current!)}</strong> {g.deltaText}{previous != null && <span className="cr-muted"> · was {pct(previous)} in the prior approved publication</span>}</p>}
          <div className="cr-meter" role="img" aria-label={
            [previous != null && `Previous weight ${pct(previous)}`, `limit ${g.limitLabel.replace(' limit', '')}`, current != null && `current weight ${pct(current)}`].filter(Boolean).join(', ')}>
            <i key={crossings} className={'cr-limit' + (crossings ? ' cross' : '')}><span>{g.limitLabel}</span></i>
            {g.markers.map(m => <i key={m.kind} className={`cr-marker ${m.kind} ${g.state}`} style={{ left: m.left + '%' }}>
              <span className={m.row ? 'low' : undefined}>{m.kind === 'previous' ? 'was ' : ''}{m.label}</span></i>)}
          </div>
          <p className="cr-live" role="status">{crossings > 0 && previous != null && current != null
            ? `Approved · ${pct(previous)} → ${pct(current)} across the ${g.limitLabel.replace(' limit', '')} limit.` : ''}</p>
        </> : <><h3>Set a limit to watch</h3><p>Open this audit and save a maximum {O} weight to track it against each approved {T} publication.</p></>}
        {alert && <details className="cr-compare">
          <summary>See why this audit changed</summary>
          <ol>
            <li><a href={alert.source}>{publisher(alert.source)} portfolio dated {alert.date}</a> was approved.</li>
            <li>{T}'s documented holding in {O} moved from {pct(alert.prior)} to {pct(alert.weight)}.</li>
            <li>The new weight exceeded this audit's saved {pct(alert.maximum)} limit.</li>
          </ol>
        </details>}
        {item.origin === 'buidl' && item.limitBps != null && <Destinations key={item.id + ':' + item.limitBps + ':' + item.revisions + ':' + version} item={item} onEvidenceSubmitted={onEvidenceSubmitted} onPrice={onPriceDestination} />}
      </div>
      <aside className="cr-card cr-aside">
        <small className="cr-eyebrow">APPROVED PUBLICATION</small>
        {approved ? <>
          <h3>{publisher(approved.source)}</h3>
          <p>Portfolio dated {approved.date}</p>
          <p><a href={approved.source}>View issuer source</a></p>
        </> : <p className="cr-gap">No approved portfolio publication reports this position yet.</p>}
        <p className="cr-muted">Audit revision {revision}</p>
        <button type="button" onClick={() => void exportAudit()}>Download audit evidence</button>
        {exportError && <p role="alert">{exportError}</p>}
        {pending.map(c => {
          const next = c.positions[item.origin]
          const before = (c.baseline_positions ?? c.prior?.positions)?.[item.origin]
          const limit = item.limitBps
          const crossesLimit = before != null && next != null && limit != null && before <= limit && next > limit
          return <div key={c.id} className="cr-pending">
            <small className="cr-eyebrow">PENDING · NOT APPLIED</small>
            <p>{publisher(c.source)} · portfolio dated {c.as_of}</p>
            <p>{next == null ? `${O} weight not reported` : <><strong>{O} weight · {before == null ? 'Unreported' : pct(before)} → {pct(next)}</strong> proposed</>}</p>
            {crossesLimit && <p>Would cross your {pct(limit)} limit if approved.</p>}
            <p><a href={c.source}>Candidate source</a> · <a href="#desk-title" onClick={event => {
              event.preventDefault()
              document.getElementById('desk-title')?.scrollIntoView({block: 'start'})
            }}>Go to publication review</a></p>
          </div>
        })}
        {latest == null && <button type="button" onClick={() => onOpen(item.id)}>Open this audit</button>}
      </aside>
    </div>
  </section>
}

type Destination = { target: string; access: { status: string; evidence: Evidence[] }; minimums: Evidence[]
  custody: { status: string; shared: string[]; evidence: Evidence[] }; position: { weight: number | null; source: string; date: string } | null }
type Comparison = { persona: Persona; maximum: number; rows: Destination[] }

/** Loads the Relate comparison when opened. Each row keeps exposure, access and missing evidence visible. */
function Destinations({ item, onEvidenceSubmitted, onPrice }: {
  item: ControlAudit; onEvidenceSubmitted: () => void; onPrice: (target: string, maximum: number, weight: number | null) => Promise<void>
}) {
  const [data, setData] = useState<Comparison>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [pricing, setPricing] = useState(false)
  async function load() {
    if (data || busy) return
    setBusy(true); setError('')
    try { setData(await reviewRequest<Comparison>('/api/destinations?audit=' + item.id)) }
    catch (err) { setError(String(err)) } finally { setBusy(false) }
  }
  const O = item.origin.toUpperCase()
  return <details className="cr-compare" onToggle={e => { if ((e.currentTarget as HTMLDetailsElement).open) void load() }}>
    <summary>Compare destinations with my limit</summary>
    {busy && <p className="cr-muted">Comparing destinations…</p>}
    {error && <p role="alert">{error}</p>}
    {data && <>
      <p className="cr-muted">{label(data.persona)} · Maximum direct {O} holding: {data.maximum / 100}% of each destination portfolio.</p>
      <ul className="cr-rows">{data.rows.map(row => {
        const w = row.position?.weight
        const over = w != null && w > data.maximum
        return <li key={row.target}>
          <strong>{row.target.toUpperCase()}</strong>{row.target === item.target && ' · current destination'}
          <span className={w == null ? 'cr-gap' : over ? 'cr-over' : 'cr-ok'}>
            {w == null ? `Needs dated portfolio evidence for ${O} weight` : `${pct(w)} ${O} · ${over ? 'above limit' : 'within limit'}`}
            {row.position && <> · <a href={row.position.source}>{row.position.date}</a></>}</span>
          <span className={row.access.status === 'matched' ? 'cr-ok' : 'cr-gap'}>
            {row.access.status === 'matched' ? 'Documented profile match' : 'Needs issuer eligibility terms for this profile'}</span>
          {row.access.status === 'matched' && row.target !== item.target && <button type="button" disabled={pricing}
            onClick={async () => {
              setPricing(true)
              try { await onPrice(row.target, data.maximum, w ?? null) } finally { setPricing(false) }
            }}>Model costs for {row.target.toUpperCase()}</button>}
          {row.target === 'ustb' && <EvidenceInvestigation auditId={item.id} onEvidenceSubmitted={onEvidenceSubmitted} />}
          <details><summary>Evidence</summary>
            <h4>Investor eligibility</h4><EvidenceList rows={row.access.evidence} />
            <h4>Entry minimum</h4><EvidenceList rows={row.minimums} />
            <h4>Custody</h4><EvidenceList rows={row.custody.evidence} />
          </details>
        </li>
      })}</ul>
    </>}
  </details>
}

type Investigation = {
  status: string
  saved: boolean
  needs_save?: boolean
  monitor_status?: string
  revisions?: {sequence: number; saved_at: string | null; result: {status: string; findings: {id: string}[]}}[]
  maximum: number
  submissions: {id: string; status: string; source: string; reason: string | null; locator?: string; excerpt?: string; reviewer?: string; decided_at?: string}[]
  findings: {id: string; fund: string; source: string; date: string | null; summary: string; reason: string; table_sha256?: string; issuer_capture?: IssuerCapture}[]
}

function EvidenceInvestigation({ auditId, onEvidenceSubmitted }: { auditId: string; onEvidenceSubmitted: () => void }) {
  const [result, setResult] = useState<Investigation>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function investigate(save = false) {
    setBusy(true)
    setError('')
    try {
      const request = save ? { method: 'POST', body: JSON.stringify({ audit: auditId }),
        headers: { 'Content-Type': 'application/json' } } : undefined
      setResult(await reviewRequest<Investigation>('/api/investigate?audit=' + auditId, request))
    } catch (err) { setError(String(err)) }
    finally { setBusy(false) }
  }
  async function stageMonitored(fingerprint: string) {
    setBusy(true)
    setError('')
    try {
      await reviewRequest('/api/investigate/monitored', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({audit: auditId, fingerprint})})
      await investigate()
      onEvidenceSubmitted()
    } catch (err) { setError(String(err)) }
    finally { setBusy(false) }
  }
  const reasons: Record<string, string> = {
    different_fund: 'Different fund',
    different_holding: 'Weight refers to a different holding',
    wrong_document_type: 'Document does not disclose portfolio holdings',
    insufficient_disclosure: 'Missing a dated position weight',
    supports_weight: 'Supports the position weight',
  }
  return <div>
    <button type="button" disabled={busy} onClick={() => void investigate()}>
      {busy ? 'Checking evidence…' : 'Investigate USTB exposure'}
    </button>
    {error && <p role="alert">{error}</p>}
    {result && <section><h5>USTB / BUIDL evidence investigation</h5>
      <p role="status">{result.submissions.some(submission => submission.status === "accepted") ? "An approved disclosure is available. Check the comparison for the current weight." : result.status === 'conflict'
        ? 'Sources disagree about the BUIDL weight at the same portfolio cutoff.'
        : result.status === 'supported' ? 'A dated USTB disclosure reports a weight. Review and approve the disclosure before using it in the comparison.'
        : 'Exposure remains unverified in the checked sources. A dated USTB portfolio disclosure reporting BUIDL weight is needed.'}</p>
      {result.monitor_status === 'unavailable' && <p>The latest USTB check is unavailable. Showing the evidence on record.</p>}
      <p>{result.needs_save ? 'Save these findings for follow-up.' : 'Investigation saved to this audit.'} Current audit limit: {result.maximum / 100}%.</p>
      {result.needs_save && <button type="button" disabled={busy} onClick={() => void investigate(true)}>Save investigation</button>}
      {!!result.revisions?.length && <details><summary>Saved investigation history</summary>
        <ol>{result.revisions.map(revision => <li key={revision.sequence}>
          Revision {revision.sequence} · {revision.result.status} · {revision.result.findings.length} sources checked
          {revision.saved_at && <> · <time dateTime={revision.saved_at}>{revision.saved_at.slice(0, 10)}</time></>}
        </li>)}</ol>
      </details>}
      {result.saved && <form onSubmit={async event => {
        event.preventDefault()
        const fields = Object.fromEntries(new FormData(event.currentTarget))
        setBusy(true)
        try {
          await reviewRequest('/api/investigate/evidence', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ audit: auditId, ...fields }),
          })
          await investigate()
          onEvidenceSubmitted()
        } catch (err) { setError(String(err)) }
        finally { setBusy(false) }
      }}>
        <label>Official Superstate disclosure<input name="source" type="url" required /></label>
        <label>Portfolio cutoff<input name="date" type="date" required /></label>
        <label>Reported BUIDL weight (%)<input name="percent" type="number" min="0" max="100" step="0.01" required /></label>
        <label>Page, table or section<input name="locator" maxLength={180} required /></label>
        <label>Exact excerpt with BUIDL and its weight<textarea name="excerpt" maxLength={800} required /></label>
        <button disabled={busy}>Submit for review</button>
      </form>}
      {result.submissions.length > 0 && <ul>{result.submissions.map(submission => <li key={submission.id}>
        <a href={submission.source}>Submitted disclosure</a> · {submission.status}
        {submission.locator && <p>{submission.locator}</p>}
        {submission.excerpt && <blockquote>{submission.excerpt}</blockquote>}
        {submission.reviewer && <p>Reviewed by {submission.reviewer}{submission.decided_at && ' · ' + submission.decided_at.slice(0, 10)}</p>}
        {submission.reason && ' · ' + submission.reason}
        {submission.status === 'pending' && ' · Ready to review in the evidence desk.'}
      </li>)}</ul>}
      <ul>{result.findings.map(doc => <li key={doc.id}>
        <strong>{doc.fund.toUpperCase()} · {reasons[doc.reason]}</strong>
        <p>{doc.summary} <a href={doc.source}>{doc.date ?? 'View issuer document'}</a></p>
        {doc.issuer_capture && <IssuerCaptureDetails capture={doc.issuer_capture}
          title="Source capture for this finding" />}
        {doc.table_sha256 && doc.reason === 'supports_weight' && result.status === 'supported' &&
          result.monitor_status && result.monitor_status !== 'unavailable' && <button type="button" disabled={busy}
            onClick={() => void stageMonitored(doc.table_sha256!)}>Queue monitored disclosure for review</button>}
      </li>)}</ul>
    </section>}
  </div>
}

