import { demoRun, issuerExample, replay, browserReviews, reviewFetch } from './reviewFetch'
import { IssuerMonitor } from './IssuerMonitor'
import { CandidateReview } from './CandidateReview'
import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { PERSONAS, type Persona } from './api'
import { evaluate, type LineSpec } from './switcher'
import { Receipt as FullReceipt } from './switcher/Receipt'
import { Form as SwitcherForm } from './switcher/Form'
import { buildInput, type CuratedRow, type FormState } from './switcher/price'
import { D } from './switcher/money'
import './SwitchAudit.css'

const funds = ['buidl', 'ustb', 'benji', 'ousg', 'usdy', 'usyc']
type Evidence = { fund: string; value: string | number | null; status: string; source: string; date: string }
type Term = Evidence & { kind: string; scope: string | null; value: number }
type DependencyEdge = { source: string; asOf: string; status: string; weightBps?: number }
type DependencyPath = { funds: string[]; holdings: DependencyEdge[]; custody: DependencyEdge; confidence: string }
type ProviderScenario = { provider: string; status: string; paths: DependencyPath[] }
type Audit = {
  origin: string
  target: string
  custody: { status: string; shared: string[]; evidence: Evidence[] }
  access: { status: string; evidence: Evidence[] }
  minimums: Evidence[]
  redemption: { route: string | null; routeStatus: string; routeSource: string; routeDate: string
    businessDays: boolean | null; daysStatus: string; daysSource: string; daysDate: string }[]
  terms: Term[]
  lookthrough: ProviderScenario[]
  tax_rules?: CuratedRow[]
  portfolio_positions: { fund: string; underlying: string; date: string; source: string; weight_bps: number }[]
}

function EvidenceList({ rows }: { rows: Evidence[] }) {
  if (!rows.length) return <p>No evidence on record.</p>
  return <ul>{rows.map((row, index) => <li key={index}>
    {row.fund.toUpperCase()} → {row.value ?? 'Amount unresolved'} · {row.status} · <a href={row.source}>{row.date}</a>
  </li>)}</ul>
}

type WatchedFee = { fund: string; scope: string; rate: string; date: string; source: string }

function Receipt({ audit, recordedAt, auditId, latest }: {
  audit: Audit; recordedAt?: string | null; auditId: string; latest: boolean
}) {
  const [exit, setExit] = useState('')
  const [entry, setEntry] = useState('')
  const [fromTier, setFromTier] = useState('')
  const [toTier, setToTier] = useState('')
  const [estimateX, setEstimateX] = useState('')
  const [estimateY, setEstimateY] = useState('')
  const [form, setForm] = useState<FormState>(() => ({
    x: audit.origin.toUpperCase(), y: audit.target.toUpperCase(), amount: '1000000', holdingYears: '1',
    xVenue: 'coinbase', yVenue: 'coinbase', commissionUsd: '0', spreadX: '', spreadY: '',
    useConversion: false,
    tax: { enabled: false, account: 'taxable', basis: '', term: 'long', longTermRate: '15',
      shortTermRate: '', niit: false, stateRate: '', lossUsable: 'yes', deferralGrowth: '' },
  }))
  const [fees, setFees] = useState<WatchedFee[]>([])
  const [feeStatus, setFeeStatus] = useState('')
  const refreshFees = useCallback(async () => {
    try {
      const response = await reviewRequest<{ fees: WatchedFee[] }>('/api/fees?audit=' + encodeURIComponent(auditId))
      setFees(response.fees)
      setFeeStatus('')
    } catch { setFeeStatus('Could not refresh watched fees.') }
  }, [auditId])
  async function watch(term: Term) {
    try {
      const response = await reviewRequest<{ fees: WatchedFee[] }>('/api/fees/watch', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ audit: auditId, fund: term.fund, scope: term.scope }),
      })
      setFees(response.fees)
      setFeeStatus('Fee subscription saved.')
    } catch { setFeeStatus('Could not save this fee subscription.') }
  }
  // Refresh updates state after the network request settles.
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { void refreshFees() }, [refreshFees])
  const tiers = (fund: string) => audit.terms.filter(term =>
    term.fund === fund && term.kind === 'fee_pct' && term.status === 'confirmed' && term.source && term.date).map(term => {
      const current = latest && fees.find(fee => fee.fund === fund && fee.scope === term.scope)
      return current ? { ...term, value: Number(current.rate), source: current.source, date: current.date } : term
    })
  const from = tiers(audit.origin)
  const to = tiers(audit.target)
  const selected = (list: Term[], scope: string) => list.find(term => JSON.stringify(term.scope) === scope)
  const a = selected(from, fromTier)
  const b = selected(to, toTier)
  const nonnegative = (value: string) => /^\d+(\.\d+)?$/.test(value)
  const rate = (term: Term | undefined, estimate: string) =>
    term ? new D(term.value.toString()).div(100).toString()
      : nonnegative(estimate) ? new D(estimate).div(100).toString() : undefined
  const cost = (value: string): LineSpec => nonnegative(value) ? { usd: value, kind: 'user' } : { state: 'unknown' }
  const instrument = (key: string, term: Term | undefined, estimate: string): CuratedRow => ({
    record_type: 'instrument', key,
    data: { instrument_type: 'tokenized_fund', exposure_group: 'US Treasury', ratio_net: rate(term, estimate) },
    source_url: term?.source ?? '', last_reviewed: term?.date ?? '', confidence: term?.status ?? 'user',
  })
  const ruleRows = audit.tax_rules ?? []
  const curated = [instrument(form.x, a, fromTier === 'estimate' ? estimateX : ''),
    instrument(form.y, b, toTier === 'estimate' ? estimateY : ''), ...ruleRows]
  const [openedAt] = useState(() => new Date().toISOString())
  const now = latest ? openedAt : recordedAt ?? openedAt
  const minimum = audit.minimums.length === 1 ? audit.minimums[0] : undefined
  const built = buildInput(form, { curated, quotes: [], now })
  // Fund subscription and redemption amounts are entered explicitly for this audit.
  // Curated annual fees and private execution estimates have separate provenance.
  built.input.sell = { ...built.input.sell, X2: cost(exit) }
  built.input.buy = { ...built.input.buy, Y5: cost(entry) }
  if (built.input.feeMeta?.fX && !a) built.input.feeMeta.fX = { kind: 'user', label: 'Origin annual fee estimate' }
  if (built.input.feeMeta?.fY && !b) built.input.feeMeta.fY = { kind: 'user', label: 'Destination annual fee estimate' }
  const canPrice = !built.errors.length && (!form.tax.enabled || !form.tax.niit || ruleRows.length > 0)
  const verdict = canPrice ? evaluate(built.input) : null
  const selector = (label: string, list: Term[], value: string, change: (v: string) => void,
    estimate: string, changeEstimate: (v: string) => void) =>
    <div><label>{label}<select value={value} onChange={e => change(e.target.value)}>
      <option value="">Select a sourced tier or enter an estimate</option>
      {list.map((term, index) => <option key={index} value={JSON.stringify(term.scope)}>{term.value}% · {term.scope ?? 'General tier'}</option>)}
      <option value="estimate">Enter an annual fee estimate</option>
    </select></label>
    {value === 'estimate' && <label>{label} estimate (%)<input type="number" min="0" step="any" value={estimate}
      onChange={event => changeEstimate(event.target.value)} /></label>}</div>
  return <section><h2>True-Cost Switcher</h2>
    <p>Apply a private cost scenario to the evidence in this revision.</p>
    <SwitcherForm form={form} setForm={setForm} curated={curated} now={now} fixedPair />
    {minimum?.status === 'confirmed' && typeof minimum.value === 'number' && nonnegative(form.amount) &&
      new D(form.amount).lt(minimum.value) && <p>The position is below the documented entry minimum before costs.</p>}
    <div className="audit-grid">
      {selector('Origin annual fee', from, fromTier, setFromTier, estimateX, setEstimateX)}
      {selector('Destination annual fee', to, toTier, setToTier, estimateY, setEstimateY)}
      <label>Estimated exit cost (USD)<input type="number" min="0" step="0.01" placeholder="Unknown" value={exit} onChange={e => setExit(e.target.value)} /></label>
      <label>Estimated entry cost (USD)<input type="number" min="0" step="0.01" placeholder="Unknown" value={entry} onChange={e => setEntry(e.target.value)} /></label>
    </div>
    {latest && <div>{[a,b].map(term => term?.scope && <button key={term.fund} type="button" onClick={() => void watch(term)}>
      Watch {term.fund.toUpperCase()} fee · {term.scope}</button>)}
      <button type="button" onClick={() => void refreshFees()}>Refresh watched fees</button>
      <p role="status">{feeStatus}</p></div>}
    {a && <p>Origin rate · <a href={a.source}>{a.date}</a></p>}
    {b && <p>Destination rate · <a href={b.source}>{b.date}</a></p>}
    {form.tax.enabled && ruleRows.map(rule => <p key={rule.key}>Tax rules · <a href={rule.source_url}>{rule.last_reviewed}</a></p>)}
    {verdict ? <FullReceipt v={verdict} unpriced={built.input.context?.unpriced ?? []} taxRate={built.taxRate} />
      : <p>{built.errors.join(' ') || 'This revision has no rule for the selected tax estimate.'}</p>}
  </section>
}

type Revision = {
  id: string; sequence: number; publication: string | null; recorded_at?: string | null; result: Audit
  trigger?: { fund: string; as_of: string; source: string; coverage: string } | null
}
type SavedReview = { id: string; origin: string; target: string; persona: Persona; revisions: number; limitBps?: number | null; weight?: number | null; alerts?: {publication:string; date:string; source:string; prior:number; weight:number; maximum:number}[] }

async function reviewRequest<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await reviewFetch(path, options)
  if (!response.headers.get('content-type')?.includes('application/json')) {
    throw new Error('The Relate review service is unavailable.')
  }
  const payload = await response.json()
  if (!response.ok) throw new Error(payload.error ?? 'Could not load the review.')
  return payload
}

type Destination = Pick<Audit, 'target' | 'access' | 'minimums' | 'custody'> & {
  position: { weight: number | null; source: string; date: string } | null
}
type Comparison = { persona: Persona; maximum: number; rows: Destination[] }

type Investigation = {
  status: string
  findings: {id: string; fund: string; source: string; date: string | null; summary: string; reason: string}[]
}

function EvidenceInvestigation() {
  const [result, setResult] = useState<Investigation>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function investigate() {
    setBusy(true)
    setError('')
    try {
      setResult(await reviewRequest<Investigation>('/api/investigate'))
    } catch (err) { setError(String(err)) }
    finally { setBusy(false) }
  }
  const reasons: Record<string, string> = {
    different_fund: 'Different fund',
    wrong_document_type: 'Document does not disclose portfolio holdings',
    insufficient_disclosure: 'Missing a dated position weight',
    supports_weight: 'Supports the position weight',
  }
  return <div>
    <button type="button" disabled={busy} onClick={() => void investigate()}>
      {busy ? 'Checking local evidence…' : 'Investigate USTB exposure'}
    </button>
    {error && <p role="alert">{error}</p>}
    {result && <section><h5>USTB / BUIDL evidence investigation</h5>
      <p role="status">{result.status === 'conflict'
        ? 'Sources disagree about the BUIDL weight at the same portfolio cutoff.'
        : result.status === 'supported' ? 'A dated USTB disclosure supports the BUIDL weight.'
        : 'Exposure remains unverified in the checked sources. A dated USTB portfolio disclosure reporting BUIDL weight is needed.'}</p>
      <ul>{result.findings.map(doc => <li key={doc.id}>
        <strong>{doc.fund.toUpperCase()} · {reasons[doc.reason]}</strong>
        <p>{doc.summary} <a href={doc.source}>{doc.date ?? 'View issuer document'}</a></p>
      </li>)}</ul>
    </section>}
  </div>
}

function DestinationComparison({ item }: { item: SavedReview }) {
  const [comparison, setComparison] = useState<Comparison>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function compare() {
    setBusy(true)
    setError('')
    try {
      setComparison(await reviewRequest<Comparison>('/api/destinations?audit=' + item.id))
    } catch (err) { setError(String(err)) }
    finally { setBusy(false) }
  }
  return <div><button type="button" disabled={busy} onClick={() => void compare()}>
    {busy ? 'Comparing destinations…' : 'Compare destinations with my limit'}</button>
    {error && <p role="alert">{error}</p>}
    {comparison && <section><h3>Destination comparison</h3>
      <p>{PERSONAS.find(p => p.id === comparison.persona)?.label} · Maximum direct BUIDL holding: {comparison.maximum/100}% of each destination portfolio.</p>
      {comparison.rows.map(row => <article key={row.target}>
        <h4>{row.target.toUpperCase()}{row.target === item.target ? ' · Current destination' : ''}</h4>
        <p>{row.position?.weight == null ? 'Exposure unverified. A dated portfolio disclosure reporting the BUIDL weight is needed.'
          : (row.position.weight/100).toFixed(2)+'% BUIDL · '+(row.position.weight > comparison.maximum ? 'Above limit' : 'Within limit')}
          {row.position && <> · <a href={row.position.source}>Portfolio evidence · {row.position.date}</a></>}</p>
        <p>{row.access.status === 'matched' ? 'Access: investor profile matches documented criteria.' :
          'Access unverified. Issuer eligibility terms confirming this investor profile are needed.'}</p>
        {row.target === 'ustb' && row.position?.weight == null && <EvidenceInvestigation />}
        <details><summary>Inspect {row.target.toUpperCase()} audit evidence</summary>
          <h5>Investor eligibility</h5><EvidenceList rows={row.access.evidence}/>
          <h5>Entry minimum</h5><EvidenceList rows={row.minimums}/>
          <h5>Custody</h5><EvidenceList rows={row.custody.evidence}/>
        </details>
      </article>)}
    </section>}
  </div>
}

function Exposure({ audit }: { audit: Audit }) {
  const position = audit.portfolio_positions.find(p => p.fund === audit.target && p.underlying === audit.origin)
  const shared = audit.lookthrough.filter(provider => provider.status === 'retained')
  return <section><h2>Exposure you retain</h2>
    {position && <p>Switching to {audit.target.toUpperCase()} keeps indirect exposure to {audit.origin.toUpperCase()}.
      {' '}{audit.target.toUpperCase()} held {(position.weight_bps / 100).toFixed(2)}% of its portfolio in {audit.origin.toUpperCase()} on <a href={position.source}>{position.date}</a>.</p>}
    {shared.map(provider => <p key={provider.provider}>Shared custody dependency: {provider.provider}.{' '}
      {provider.paths.filter(path => path.confidence === 'confirmed').map((path,i) => <span key={i}>
        {path.funds.map(f => f.toUpperCase()).join(' → ')} → <a href={path.custody.source}>{provider.provider}</a>{' '}
      </span>)}</p>)}
    {!position && !shared.length && <p>Retained exposure is unresolved in the documented holdings and custody paths.</p>}
  </section>
}

function PortfolioChanges({ before, after }: { before: Audit; after: Audit }) {
  const key = (p: Audit['portfolio_positions'][number]) => p.fund + '/' + p.underlying
  const old = new Map(before.portfolio_positions.map(p => [key(p), p]))
  const next = new Map(after.portfolio_positions.map(p => [key(p), p]))
  const changed = [...new Set([...old.keys(), ...next.keys()])].filter(id =>
    JSON.stringify(old.get(id)) !== JSON.stringify(next.get(id)))
  const describe = (p: Audit['portfolio_positions'][number] | undefined) =>
    p ? <a href={p.source}>{(p.weight_bps / 100).toFixed(2)}% on {p.date}</a> : 'No active observation'
  return changed.length > 0 && <ul>{changed.map(id => <li key={id}>
    {id.replace('/', ' → ').toUpperCase()} · {describe(old.get(id))} → {describe(next.get(id))}
  </li>)}</ul>
}

const seenKey = issuerExample ? 'token-station.issuer-reviewed' : replay ? 'token-station.ousg-example.reviewed' : 'token-station.reviewed-revisions'

function loadReviewed(): Record<string, number> {
  try {
    const value = JSON.parse(localStorage.getItem(replay && demoRun ? seenKey + demoRun : seenKey) ?? '{}')
    return value && typeof value === 'object' && !Array.isArray(value) ? value : {}
  } catch {
    return {}
  }
}

export default function SwitchAudit({ persona }: { persona: Persona }) {
  const [revisions, setRevisions] = useState<Revision[]>([])
  const [selectedRevision, setSelectedRevision] = useState(0)
  const [reviewed, setReviewed] = useState(loadReviewed)
  const [saved, setSaved] = useState<SavedReview[]>([])
  const [listError, setListError] = useState('')
  const [state, setState] = useState('')

  const [checking, setChecking] = useState(false)
  const [coverage, setCoverage] = useState<{ fund: string; date: string }[]>([])
  const [notice, setNotice] = useState('')
  const checkPublications = useCallback(async () => {
    setChecking(true)
    try {
      type Change = { fund: string; date: string; source: string; revised: string[] }
      const result = await reviewRequest<{ changes: Change[]; audits: SavedReview[]; coverage: typeof coverage }>(
        '/api/publications/check', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })
      setSaved(result.audits)
      setCoverage(result.coverage)
      setListError('')
      const affected = new Set(result.changes.flatMap(change => change.revised))
      const names = result.audits.filter(item => affected.has(item.id)).map(item =>
        `${item.origin.toUpperCase()} → ${item.target.toUpperCase()} (${PERSONAS.find(p => p.id === item.persona)?.label})`)
      setNotice(result.changes.length
        ? `${result.changes.length} new publication(s) incorporated. ${names.length ? 'Review: ' + names.join(', ') : 'No saved audits affected.'}`
        : 'Up to date with the reviewed feed. No new publications.')
    } catch (error) {
      setNotice('')
      setListError('Could not check reviewed publications. Try again. ' + String(error))
    } finally { setChecking(false) }
  }, [])

  const refresh = useCallback(async () => {
    try {
      const response = await reviewRequest<{ audits: SavedReview[] }>('/api/reviews')
      setSaved(response.audits)
      setListError('')
    } catch (error) {
      setListError(error instanceof Error ? error.message : 'Could not load reviews.')
    }
  }, [])

  // Refresh updates state after the network request settles.
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => {
    void refresh()
    if (!replay) void checkPublications()
  }, [refresh, checkPublications])

  const [candidateVersion, setCandidateVersion] = useState(0)
  async function detectExample() {
    setBusy(true)
    try {
      const result = await reviewRequest<{status:string}>('/example/detect', {method:'POST'})
      setState('Issuer observation: ' + result.status)
      setCandidateVersion(v => v + 1)
    } catch (error) { setState(String(error)) }
    finally { setBusy(false) }
  }
  const [busy, setBusy] = useState(false)
  async function historical(apply: boolean) {
    setBusy(true)
    try {
      const result = await reviewRequest<{ revisions: Revision[]; audits: SavedReview[]; change: {replayed: boolean; revised: string[]} | null }>(
        apply ? '/example/apply' : '/example/open', { method: 'POST' })
      setSaved(result.audits)
      setRevisions(result.revisions)
      setSelectedRevision(0)
      setState(result.change ? (result.change.replayed ? 'Publication already applied. No new revisions.' :
        `${result.change.revised.length} audit reopened by the OUSG publication.`) : '')
    } catch (error) { setState(String(error)) }
    finally { setBusy(false) }
  }

  async function openReview(id: string) {
    setState('Loading revisions…')
    try {
      const response = await reviewRequest<{ revisions: Revision[] }>('/api/reviews/' + id)
      setSelectedRevision(0)
      setRevisions(response.revisions)
      setState('')
    } catch (error) {
      setState(error instanceof Error ? error.message : 'Could not load revisions.')
    }
  }

  async function run(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const get = (key: string) => String(form.get(key) ?? '')
    setState('Checking the Relate graph…')
    try {
      const response = await reviewRequest<{ revisions: Revision[] }>('/api/reviews', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ origin: get('origin'), target: get('target'), persona: get('persona') }),
      })
      setSelectedRevision(0)
      setRevisions(response.revisions)
      setState('')
      void refresh()
    } catch (error) {
      setState(error instanceof Error ? error.message : 'The audit failed.')
    }
  }
  const revision = revisions[selectedRevision]
  const activeId = revision?.id.split(':')[0]
  const active = saved.find(item => item.id === activeId)
  const newest = saved.find(item => item.id === activeId)?.revisions ?? revisions[0]?.sequence
  const previous = revisions[selectedRevision + 1]
  const audit = revision?.result
  const pending = (item: SavedReview) => item.revisions > Math.max(1, reviewed[item.id] ?? 1)
  const visibleQueue = [...saved].sort((a, b) => Number(pending(b)) - Number(pending(a)))

  function markReviewed() {
    const latest = revisions[0]
    if (!latest) return
    const id = latest.id.split(':')[0]
    const next = { ...reviewed, [id]: latest.sequence }
    setReviewed(next)
    try { localStorage.setItem(replay && demoRun ? seenKey + demoRun : seenKey, JSON.stringify(next)) } catch { /* session state still works */ }
  }
  return <div className="audit">
    <h1>Audit a fund switch</h1>
    <p>Check whether a proposed switch changes your custody exposure, then price the move.</p>
    {browserReviews && <p>Audits are saved in this browser on this device.</p>}
    {replay ? <section><h2>{issuerExample ? 'Historical issuer approval example' : 'Historical OUSG review'}</h2>
      <p>This example has its own review history. Only portfolio holdings are replayed; other evidence uses the shipped snapshot.</p>
      <button type="button" disabled={busy} onClick={() => {
        const url = new URL(location.href)
        url.searchParams.set('demoRun', crypto.randomUUID())
        location.assign(url.href)
      }}>Restart example</button>{' '}
      <button disabled={busy} onClick={() => void historical(false)}>Open example audits</button>{' '}
      {issuerExample ? <><button disabled={busy || !saved.length} onClick={() => void detectExample()}>Detect December 9 issuer publication</button>
        <p>Decisions here affect only this example on your device.</p>
        <CandidateReview expanded key={candidateVersion} onDecision={() => void refresh()} /></>
        : <button disabled={busy || !saved.length} onClick={() => void historical(true)}>Apply December 9 OUSG publication</button>}{' '}
      <a href="/#/switch">Return to personal audits</a>
    </section> : <><IssuerMonitor /><a href="?example=ousg#/switch">Try the historical OUSG change</a>
      <CandidateReview onDecision={() => void refresh()} /></>}
    <section><h2>Review queue</h2>
      <p>Checks Token Station’s reviewed portfolio publications when you open your personal audits.</p>
      <button type="button" onClick={() => void checkPublications()} disabled={issuerExample || checking || busy || (replay && !saved.length)}>
        {checking ? 'Checking publications…' : 'Check for new publications'}
      </button>
      {coverage.map(item => <p key={item.fund}>{item.fund.toUpperCase()} · Evidence incorporated through {item.date}</p>)}
      <p role="status">{notice}</p>
      <button type="button" onClick={() => void refresh()}>Refresh queue</button>
      {listError && <p role="alert">{listError}</p>}
      {!saved.length && !listError && <p>Run an audit to save its first revision.</p>}
      {saved.length > 0 && <p>{saved.filter(pending).length} updated {saved.filter(pending).length === 1 ? 'audit' : 'audits'} awaiting review</p>}
      <ul>{visibleQueue.map(item => <li key={item.id}>
        <button type="button" onClick={() => void openReview(item.id)}>
          {item.origin.toUpperCase()} → {item.target.toUpperCase()} · {PERSONAS.find(p => p.id === item.persona)?.label} · {item.revisions} {item.revisions === 1 ? 'revision' : 'revisions'}{pending(item) ? ' · Review update' : ''}
        </button>
        {item.alerts?.map(alert => <p key={alert.publication}>Exposure limit crossed · {item.origin.toUpperCase()} in OUSG went from {(alert.prior/100).toFixed(2)}% to {(alert.weight/100).toFixed(2)}%, above your {alert.maximum/100}% limit. <a href={alert.source}>Issuer evidence · {alert.date}</a></p>)}
        {item.origin === 'buidl' && item.limitBps != null && <DestinationComparison key={item.id + ':' + item.limitBps + ':' + item.revisions} item={item}/>}
      </li>)}</ul>
    </section>
    {!replay && <form onSubmit={run}>
      <div className="audit-grid">
        <label>Origin<select name="origin" defaultValue="buidl">{funds.map(f => <option key={f} value={f}>{f.toUpperCase()}</option>)}</select></label>
        <label>Destination<select name="target" defaultValue="ustb">{funds.map(f => <option key={f} value={f}>{f.toUpperCase()}</option>)}</select></label>
        <label>Investor profile<select name="persona" defaultValue={persona}>{PERSONAS.map(p => <option key={p.id} value={p.id}>{p.label}</option>)}</select></label>
      </div>
      <button type="submit" disabled={state === 'Checking the Relate graph…'}>Run audit</button>
    </form>}
    <p role="status">{state}</p>
    {audit && revision && <>
      <Exposure audit={audit} />
      {active && revision.sequence === newest && active.target === 'ousg' && ['buidl','benji'].includes(active.origin) &&
        <form key={active.id} onSubmit={async event => {
          event.preventDefault()
          const bps = Math.round(Number(new FormData(event.currentTarget).get('limit')) * 100)
          try {
            const result = await reviewRequest<{audits: SavedReview[]}>('/api/exposure-limit', {
              method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({audit:active.id,bps})})
            setSaved(result.audits)
            setState('Exposure limit saved.')
          } catch (error) { setState(String(error)) }
        }}>
          <label>Maximum {active.origin.toUpperCase()} exposure in OUSG (%)<input name="limit" type="number" min="0" max="100" step="0.01" required defaultValue={active.limitBps == null ? '' : active.limitBps/100}/></label>
          <button>Save exposure limit</button>
          {active.limitBps != null && <p>Watching {active.limitBps/100}% · {active.weight == null ? 'Insufficient evidence' : 'Latest weight: '+(active.weight/100).toFixed(2)+'%'}</p>}
        </form>}
      <section><h2>Audit history</h2>
        {activeId && newest > revisions[0].sequence && <button onClick={() => void openReview(activeId)}>Open updated audit</button>}
        <label>Revision<select value={selectedRevision} onChange={event => setSelectedRevision(Number(event.target.value))}>
          {revisions.map((item, index) => <option key={item.id} value={index}>
            Revision {item.sequence}{item.sequence === newest ? ' · Latest' : ''}
          </option>)}
        </select></label>
        <p>{audit.origin.toUpperCase()} → {audit.target.toUpperCase()}</p>
        {revision.trigger && <p>Triggered by {revision.trigger.fund.toUpperCase()} publication · <a href={revision.trigger.source}>{revision.trigger.as_of}</a>
          {revision.trigger.coverage === 'partial' && ' · Partial coverage'}</p>}
        {revision.sequence === newest && revision.sequence > 1 && (reviewed[revision.id.split(':')[0]] ?? 1) < revision.sequence &&
          <button type="button" onClick={markReviewed}>Mark update reviewed</button>}
        {previous && <><h3>Portfolio evidence changes</h3><PortfolioChanges before={previous.result} after={audit} /></>}
      </section>
      <section><h2>Direct custody · {audit.custody.status}</h2>
        {audit.custody.shared.length > 0 && <p>Both funds depend on {audit.custody.shared.join(', ')} in the snapshot.</p>}
        <p>Fund → Custodian ← Fund</p><EvidenceList rows={audit.custody.evidence} />
      </section>
      {audit.lookthrough.some(item => item.paths.some(path => path.holdings.length > 0)) &&
        <section><h2>Custody through underlying funds</h2>
          <p>Each path uses dated positions and custody disclosures. Portfolio weights apply to their own snapshots.</p>
          {audit.lookthrough.filter(item => item.paths.some(path => path.holdings.length > 0)).map(item =>
            <div key={item.provider}>
              <h3>{item.provider} · {item.status === 'retained' ? 'Documented dependency on both sides' : 'Effect of the switch unresolved'}</h3>
              <ul>{item.paths.map((path, index) => <li key={index}>
                {path.funds.map(fund => fund.toUpperCase()).join(' → ')} → {item.provider} · {path.confidence}
                <ul>{path.holdings.map((edge, hop) => <li key={hop}>
                  {path.funds[hop]?.toUpperCase()} held {path.funds[hop + 1]?.toUpperCase()}
                  {edge.weightBps !== undefined && ' · ' + (edge.weightBps / 100).toFixed(2) + '% of its portfolio'} · <a href={edge.source}>{edge.asOf}</a>
                </li>)}
                <li>Custody disclosure · <a href={path.custody.source}>{path.custody.asOf}</a></li></ul>
              </li>)}</ul>
            </div>)}
        </section>}
      <section><h2>Destination access · {audit.access.status}</h2>
        <p>Fund → Eligibility</p><EvidenceList rows={audit.access.evidence} />
        <h3>Documented entry minimum</h3><EvidenceList rows={audit.minimums} />
        <h3>Origin redemption</h3>
        {audit.redemption.map((r, i) => <div key={i}>
          {r.route && <p>{r.route} · {r.routeStatus} · <a href={r.routeSource}>{r.routeDate}</a></p>}
          {r.businessDays === true && <p>Business days only · {r.daysStatus} · <a href={r.daysSource}>{r.daysDate}</a></p>}
          {!r.route && r.businessDays !== true && <p>Redemption route unresolved.</p>}
        </div>)}
        {audit.redemption.length === 0 && <p>Redemption route unresolved.</p>}
      </section>
      <Receipt key={revision.id.split(':')[0]} audit={audit} recordedAt={revision.recorded_at} auditId={revision.id.split(':')[0]} latest={revision.sequence === newest} />
    </>}
  </div>
}
