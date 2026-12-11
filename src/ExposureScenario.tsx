import { useEffect, useRef, useState, type FormEvent } from 'react'
import { createReviewWorker } from './reviewFetch'
import { gauge, pct, type WatchedAudit } from './controlRoomModel'

type Candidate = {
  fund: string; as_of: string; source: string; coverage: string
  positions: Record<string, number>; baseline_positions: Record<string, number>
  affected_audits: Pick<WatchedAudit, 'id' | 'origin' | 'target'>[]
}
type Scenario = { candidate: Candidate; audit: WatchedAudit; audits: WatchedAudit[]; run: string }
const pair = (audit: Pick<WatchedAudit, 'origin' | 'target'>) => `${audit.origin.toUpperCase()} → ${audit.target.toUpperCase()}`
const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' })

export function ExposureScenario() {
  const client = useRef<ReturnType<typeof createReviewWorker> | null>(null)
  const [limit, setLimit] = useState('32')
  const [amount, setAmount] = useState('10000')
  const [scenario, setScenario] = useState<Scenario>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const limitBps = /^(?:\d+(?:\.\d{1,2})?|\.\d{1,2})$/.test(limit) && Number(limit) <= 100 ? Math.round(Number(limit) * 100) : null
  useEffect(() => () => client.current?.close(), [])

  async function analyze(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (limitBps == null || scenario) return
    setBusy(true)
    setError('')
    try {
      const run = crypto.randomUUID()
      client.current?.close()
      const worker = createReviewWorker({ example: 'issuer', demoRun: run })
      client.current = worker
      const { audits } = await worker.request<{ audits: WatchedAudit[] }>('/example/prepare', { method: 'POST' })
      const { candidates } = await worker.request<{ candidates: Candidate[] }>('/api/candidates')
      const candidate = candidates.find(item => item.fund === 'ousg')
      const audit = audits.find(item => item.origin === 'buidl' && item.target === 'ousg')
      if (!candidate || !audit) throw new Error('The historical publication and audit could not be matched.')
      setScenario({ candidate, audit, audits, run })
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Could not run the Relate scenario.')
    } finally { setBusy(false) }
  }

  async function openReview() {
    if (!scenario || limitBps == null || !client.current) return
    setBusy(true)
    setError('')
    try {
      await client.current.request('/api/exposure-limit', {
        method: 'POST', body: JSON.stringify({ audit: scenario.audit.id, bps: limitBps }),
      })
      client.current.close()
      location.assign(`/?example=issuer&demoRun=${scenario.run}#/switch`)
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Could not open the example audit.')
      setBusy(false)
    }
  }

  const before = scenario?.candidate.baseline_positions.buidl ?? null
  const after = scenario?.candidate.positions.buidl ?? null
  const result = limitBps == null ? null : gauge(limitBps, after, before)
  const weight = (bps: number | null) => bps == null ? 'Unreported' : pct(bps)
  const principal = Number(amount)
  const canPrice = Number.isFinite(principal) && principal > 0 && before != null && after != null
  return <section className="market-scenario" aria-labelledby="scenario-title">
    <h3 id="scenario-title">Would the new OUSG disclosure break your limit?</h3>
    <p>Set your maximum BUIDL exposure and run the December 9 historical example.</p>
    <form className="market-controls" onSubmit={analyze}>
      <label>Maximum BUIDL exposure (%)<input value={limit} onChange={event => setLimit(event.target.value)} type="number" min="0" max="100" step="0.01" required /></label>
      <label>Example OUSG position (USD)<input value={amount} onChange={event => setAmount(event.target.value)} type="number" min="0" step="0.01" /></label>
      {!scenario && <button disabled={busy || limitBps == null}>{busy ? 'Analyzing with Relate…' : 'Analyze with Relate'}</button>}
    </form>
    {scenario && <div className="market-scenario-result">
      <p className="market-brand">Historical disclosure · Pending review</p>
      <p><strong>{weight(before)} → {weight(after)}</strong> BUIDL exposure in OUSG</p>
      {canPrice && <p>At a constant {usd.format(principal)} OUSG position, that represents <b>{usd.format(principal * before / 10000)} → {usd.format(principal * after / 10000)}</b> of BUIDL exposure.</p>}
      <p role="status">{result ? result.state === 'crossed' ? `Would cross your limit if approved. ${result.deltaText}.` : result.deltaText ?? result.headline : 'Enter a limit from 0% to 100% with up to two decimal places.'}</p>
      {before != null && after != null && after > before && <details>
        <summary>Which limits would this change cross?</summary>
        <ul>
          <li>Below {pct(before)}: both observations exceed the limit.</li>
          <li>From {pct(before)} up to, but below, {pct(after)}: approval would trigger a new crossing.</li>
          <li>At {pct(after)} or higher: the new observation stays at or below the limit.</li>
        </ul>
      </details>}
      <p>Relate would recheck {scenario.candidate.affected_audits.map(pair).join(', ') || 'no saved audits'}.</p>
      <ul>{scenario.audits.filter(audit => !scenario.candidate.affected_audits.some(affected => affected.id === audit.id)).map(audit =>
        <li key={audit.id}>{pair(audit)} would keep its current revision.</li>)}</ul>
      <p><a href={scenario.candidate.source}>Issuer source</a> · Portfolio dated {scenario.candidate.as_of} · {scenario.candidate.coverage} disclosure</p>
      <button type="button" onClick={() => void openReview()} disabled={busy || limitBps == null}>Open review with this limit</button>
    </div>}
    {error && <p role="alert">{error}</p>}
  </section>
}
