import { reviewFetch } from './reviewFetch'
import { usePlayOnChange } from './winter'
import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { PERSONAS, type Persona } from './api'

interface Publication {
  id: string
  fund: string
  as_of: string
  source: string
  positions: Record<string, number>
}
interface Candidate extends Publication {
  coverage: string
  needs_source_check?: boolean
  locator?: string
  excerpt?: string
  document: string
  prior: Publication | null
  baseline_positions?: Record<string, number>
  affected_audits?: { id: string; origin: string; target: string; persona: Persona }[]
}

export type Approved = { fund: string; date: string; source: string; revision: number; origin?: string; weight?: number | null }
export type Needed = { title: string; text: string }

/** The evidence desk: pending issuer publications (with the existing decision flow), the approved one, and gaps. */
/** Same fund and origin, new value: a committed update to the row on screen, not a different audit being opened. */
const prefix = (v: unknown) => String(v).split(':').slice(0, 2).join(':')
const sameRow = (prev: unknown, next: unknown) => prev != null && next != null && prefix(prev) === prefix(next)
const sameRowAdvanced = (prev: unknown, next: unknown) => sameRow(prev, next) && Number(String(next).split(':')[2]) > Number(String(prev).split(':')[2])

export function CandidateReview({ onDecision, expanded, approved, needed = [], version = 0 }: {
  onDecision: () => void; expanded?: boolean; approved?: Approved | null; needed?: Needed[]; version?: number }) {
  const [items, setItems] = useState<Candidate[]>([])
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const refresh = useCallback(async () => {
    try {
      const response = await reviewFetch('/api/candidates')
      if (!response.ok) throw new Error('Could not load pending publications.')
      const body = await response.json()
      setItems(body.candidates)
    } catch { setMessage('Could not load pending publications.') }
  }, [])
  // Refresh updates state after the network request settles.
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { void refresh() }, [refresh, version])
  async function submit(event: FormEvent<HTMLFormElement>, item: Candidate) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    setBusy(true)
    try {
      const response = await reviewFetch('/api/candidates/decision', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: item.id, decision: fields.get('decision'), reviewer: fields.get('reviewer'),
          reason: fields.get('reason'), source_checked: fields.get('sourceChecked') === 'on', supersedes: item.prior?.id ?? '' }),
      })
      const body = await response.json()
      if (!response.ok) throw new Error(body.error)
      setMessage('Decision recorded: ' + body.status + (body.result ? ' · Audits revised: ' + body.result.revised.length : ''))
      await refresh()
      onDecision()
    } catch (error) { setMessage(error instanceof Error ? error.message : 'Decision failed.') }
    finally { setBusy(false) }
  }
  // Stamp after an approval commits (approved revision changes); plow the board row once its confirmed value changes.
  const stamps = usePlayOnChange(approved ? `${approved.fund}:${approved.origin ?? ''}:${approved.revision}` : null, sameRowAdvanced)
  const plows = usePlayOnChange(approved?.weight != null ? `${approved.fund}:${approved.origin ?? ''}:${approved.weight}` : null, sameRow)
  const pct = (bps: number | undefined) => bps === undefined ? 'Unreported' : (bps / 100).toFixed(2) + '%'
  return <section className="desk" aria-labelledby="desk-title">
    <small className="cr-eyebrow">PUBLICATION REVIEW</small>
    <h2 id="desk-title" className="cr-title">The evidence desk</h2>
    <p className="cr-muted">{items.length} pending · <button type="button" className="linkbtn" onClick={() => void refresh()}>Refresh publications</button></p>
    <p role="status">{message}</p>
    {approved?.weight != null && approved.origin && <div key={plows} className={'board-row' + (plows ? ' play' : '')}>
      <span className="m">{approved.fund.toUpperCase()} portfolio · {(approved.weight / 100).toFixed(2)}% {approved.origin.toUpperCase()}</span>
      <span className="cr-muted">confirmed {approved.date}</span>
      <span className="plow" aria-hidden="true">◀ Plow</span>
    </div>}
    <div className="desk-grid">
      {items.map(item => {
        const baseline = item.baseline_positions ?? item.prior?.positions ?? {}
        const keys = Array.from(new Set([...Object.keys(baseline), ...Object.keys(item.positions)]))
        return <article key={item.id} className="paper">
          <small>PENDING</small>
          <h3>{item.fund.toUpperCase()} issuer observation</h3>
          <p>Portfolio dated {item.as_of} · {item.coverage}. Waiting for reviewer approval.</p>
          <details open={expanded}><summary>Inspect proposed change</summary>
            <ul>{keys.map(key => <li key={key}>{key.toUpperCase()} weight in {item.fund.toUpperCase()} · {pct(baseline[key])} → {item.positions[key] === undefined ? 'Omitted' : pct(item.positions[key])}</li>)}</ul>
            <p><a href={item.source}>Candidate source</a>{item.prior && ' · replaces an accepted publication for this cutoff'}</p>
            {item.affected_audits && <>
              <p>{item.affected_audits.length ? 'Audits Relate would recheck on approval' : 'No saved audits would be rechecked.'}</p>
              {item.affected_audits.length > 0 && <ul>{item.affected_audits.map(audit => <li key={audit.id}>
                {audit.origin.toUpperCase()} → {audit.target.toUpperCase()} · {PERSONAS.find(persona => persona.id === audit.persona)?.label ?? audit.persona}
              </li>)}</ul>}
            </>}
            <details><summary>Submitted source rows</summary><pre>{item.document}</pre></details>
          </details>
          <details><summary>Record a decision</summary>
            <form onSubmit={event => void submit(event, item)}>
              <label>Reviewer<input name="reviewer" required /></label>
              <label>Decision rationale<input name="reason" required /></label>
              <label>Decision<select name="decision" defaultValue="" required><option value="">Choose a decision</option>
                <option value="accept">{item.prior ? 'Accept as correction' : 'Accept publication'}</option>
                <option value="reject">Reject candidate</option></select></label>
              {item.locator && <p>Document location · {item.locator}</p>}
              {item.excerpt && <blockquote>{item.excerpt}</blockquote>}
              {item.needs_source_check && <label>
                <input type="checkbox" name="sourceChecked" /> I checked the issuer disclosure and verified the fund, cutoff and reported weight.
              </label>}
              <button disabled={busy}>Record decision</button>
            </form>
          </details>
        </article>
      })}
      {approved && <article className="paper">
        <span key={stamps} className={'desk-stamp' + (stamps ? ' play' : '')}>APPROVED</span>
        <h3>{approved.fund.toUpperCase()} portfolio</h3>
        <p>{approved.date} · Behind audit revision {approved.revision}.</p>
        <a href={approved.source}>Open the issuer source</a>
      </article>}
      {needed.map(n => <article key={n.title} className="paper need">
        <small>EVIDENCE NEEDED</small>
        <h3>{n.title}</h3>
        <p>{n.text}</p>
      </article>)}
      {!items.length && !approved && !needed.length && <p className="cr-muted">Nothing on the desk. Open an audit to see its evidence.</p>}
    </div>
  </section>
}
