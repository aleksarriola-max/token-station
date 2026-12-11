import { useState, type FormEvent } from 'react'
import { PERSONAS, type Persona } from './api'
import { EvidenceList, type Evidence } from './ControlRoom'
import { pct } from './controlRoomModel'
import { reviewRequest } from './reviewFetch'
import { inputCents } from './researchPortfolio'

const funds = ['buidl', 'benji', 'ousg', 'usdy', 'usyc', 'ustb']
const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 2 })
type Row = { target: string; position: { weight: number | null; source: string; date: string } | null
  access: { status: string; evidence: Evidence[] }; minimums: Evidence[]; custody: { shared: string[]; evidence: Evidence[] } }
type Policy = { origin: string; persona: Persona; maximum: number }
type Comparison = Policy & { rows: Row[] }

export function PolicyResearch({ persona }: { persona: Persona }) {
  const [comparison, setComparison] = useState<Comparison>()
  const [budget, setBudget] = useState('1000000')
  const [allocations, setAllocations] = useState<Record<string, string>>({})
  const [shock, setShock] = useState(1)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [feedUnavailable, setFeedUnavailable] = useState(false)
  const [watched, setWatched] = useState<Record<string, string>>({})

  async function compare(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const policy = new URLSearchParams({ origin: String(data.get('origin')), persona: String(data.get('profile')), maximum: String(Math.round(Number(data.get('limit')) * 100)) })
    setBusy(true)
    setError('')
    setComparison(undefined)
    setWatched({})
    try {
      try {
        const freshness = await reviewRequest<{ issuerFeedUnavailable?: boolean }>('/api/publications/check', {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}',
        })
        setFeedUnavailable(Boolean(freshness.issuerFeedUnavailable))
      } catch {
        setFeedUnavailable(true)
      }
      setComparison(await reviewRequest<Comparison>('/api/research-policy?' + policy))
    } catch (failure) { setError(String(failure)) }
    finally { setBusy(false) }
  }

  async function watch(target: string) {
    if (!comparison) return
    setBusy(true)
    setError('')
    const { origin, persona, maximum } = comparison
    try {
      const { id } = await reviewRequest<{ id: string }>('/api/research-policy', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ origin, target, persona, maximum }),
      })
      setWatched(previous => ({ ...previous, [target]: id }))
    } catch (failure) { setError(String(failure)) }
    finally { setBusy(false) }
  }

  const legs = funds.map(fund => ({
    fund, cents: inputCents(allocations[fund] || '0'),
    row: comparison?.rows.find(row => row.target === fund),
  })).map(leg => ({ ...leg, amount: (leg.cents ?? 0) / 100 }))
  const budgetCents = inputCents(budget)
  const allocated = legs.reduce((total, leg) => total + (leg.cents ?? 0), 0)
  const valid = budgetCents != null && budgetCents > 0 && allocated <= budgetCents && legs.every(leg => leg.cents != null)
  const unknown = legs.filter(leg => leg.fund !== comparison?.origin && leg.row?.position?.weight == null)
    .reduce((total, leg) => total + leg.amount, 0)
  const knownExposure = legs.reduce((total, leg) =>
    total + leg.amount * (leg.fund === comparison?.origin ? 1 : (leg.row?.position?.weight ?? 0) / 10000), 0)
  const upper = knownExposure + unknown
  const portfolioLimit = (budgetCents ?? 0) / 100 * (comparison?.maximum ?? 0) / 10000
  const portfolioStatus = knownExposure > portfolioLimit ? 'Known exposure exceeds the limit'
    : upper <= portfolioLimit ? 'Within the limit across this exposure range'
    : 'Missing holdings could change the result'

  return <section className="market-scenario" id="policy-research" aria-labelledby="policy-title">
    <h3 id="policy-title">Compare destinations and model a portfolio</h3>
    <p>Educational analysis using dated evidence that may be incomplete or out of date. This is not investment advice or a return forecast.</p>
    <form className="market-controls" onSubmit={compare} onChange={() => setComparison(undefined)}>
      <label>Exposure to track<select name="origin" disabled={busy}>{funds.map(fund => <option key={fund} value={fund}>{fund.toUpperCase()}</option>)}</select></label>
      <label>Investor profile<select name="profile" defaultValue={persona} disabled={busy}>{PERSONAS.map(p => <option key={p.id} value={p.id}>{p.label}</option>)}</select></label>
      <label>Maximum exposure (%)<input name="limit" type="number" defaultValue={32} step="0.01" min="0" max="100" required disabled={busy} /></label>
      <button disabled={busy}>{busy ? 'Checking Relate…' : 'Compare with Relate'}</button>
    </form>
    {error && <p role="alert">{error}</p>}
    {comparison && <>
      {feedUnavailable && <p role="status">The issuer feed could not be refreshed. This comparison uses the reviewed evidence already in this workspace.</p>}
      <h4>{comparison.origin.toUpperCase()} exposure by destination · {pct(comparison.maximum)} limit</h4>
      <ul className="cr-rows">{comparison.rows.map(row => {
        const weight = row.position?.weight
        return <li key={row.target}>
          <strong>{row.target.toUpperCase()}</strong>
          <span>{weight == null ? 'Holding weight unknown' : `${pct(weight)} · ${weight > comparison.maximum ? 'Above limit' : 'At or below limit'}`}
            {row.position && <> · <a href={row.position.source}>{row.position.date}</a></>}</span>
          <span>{row.access.status === 'matched' ? 'Documented profile match' : 'Profile access unverified'}</span>
          <span>{row.custody.shared.length ? `Shared custodian: ${row.custody.shared.join(', ')}` : `Custody: ${row.custody.evidence.length ? 'see evidence' : 'unverified'}`}</span>
          <details><summary>Eligibility, minimum and custody evidence</summary>
            <EvidenceList rows={[...row.access.evidence, ...row.minimums, ...row.custody.evidence]} /></details>
          {watched[row.target] ? <a href={`#/switch?audit=${watched[row.target]}`}>Open saved decision and replay</a>
            : <button type="button" disabled={busy} onClick={() => void watch(row.target)}>Save and watch {row.target.toUpperCase()}</button>}
        </li>
      })}</ul>
      <h4>Test your own allocation</h4>
      <p>Enter hypothetical positions. The remaining budget is treated as unallocated cash with zero exposure to the tracked fund.</p>
      <div className="market-controls">
        <label>Portfolio budget (USD)<input type="number" min="0.01" step=".01" value={budget} onChange={e => setBudget(e.target.value)} /></label>
        {legs.map(leg => <label key={leg.fund}>{leg.fund.toUpperCase()} allocation (USD)
          <input type="number" min="0" step=".01" value={allocations[leg.fund] ?? ''} onChange={e => setAllocations({ ...allocations, [leg.fund]: e.target.value })} />
        </label>)}
        <label>Hypothetical decline in {comparison.origin.toUpperCase()} (%)<input type="number" min="0" max="100" step=".01" value={shock} onChange={e => setShock(Number(e.target.value))} /></label>
      </div>
      {valid ? <div aria-live="polite">
        <p>{usd.format(((budgetCents ?? 0) - allocated) / 100)} unallocated · {usd.format(unknown)} allocated to destinations with unknown direct holding weights.</p>
        <p><strong>{portfolioStatus}.</strong> Direct exposure on this budget: {usd.format(knownExposure)} to {usd.format(upper)}.</p>
        {shock >= 0 && shock <= 100 && <p>Isolated loss under your hypothetical shock: {usd.format(knownExposure * shock / 100)} to {usd.format(upper * shock / 100)}. This range excludes indirect holdings and other market moves.</p>}
        <ul>{legs.filter(leg => leg.amount > 0 && leg.row).map(leg => {
          const minimum = leg.row?.minimums.find(item => item.status === 'confirmed' && typeof item.value === 'number')
          return <li key={leg.fund}>{leg.fund.toUpperCase()} · {leg.row?.access.status === 'matched' ? 'profile matched' : 'profile access unverified'}
            {' · '}{minimum && typeof minimum.value === 'number' ? <a href={minimum.source}>{leg.amount < minimum.value ? 'Below documented entry minimum' : 'Meets documented entry minimum'} ({usd.format(minimum.value)} · {minimum.date})</a> : 'Entry minimum unverified'}</li>
        })}
          {legs.some(leg => leg.fund === comparison.origin && leg.amount > 0) && <li>{comparison.origin.toUpperCase()} · Direct holding. Eligibility and minimum are outside this destination comparison.</li>}
        </ul>
      </div> : <p role="alert">Use dollar amounts with at most two decimals, a positive budget, and allocations at or below it.</p>}
      <p>For updates, open a saved decision and check reviewed publications. A revised audit is flagged for review. The simulator does not monitor while the app is closed.</p>
    </>}
  </section>
}
