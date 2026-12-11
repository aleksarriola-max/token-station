import { recovery, demoRun, issuerExample, replay, browserReviews, reviewRequest } from './reviewFetch'
import { ControlRoom, EvidenceList, type Evidence } from './ControlRoom'
import { WorkspaceBackup } from './WorkspaceBackup'
import { SharedVault } from './SharedVault'
import { pickAudit } from './controlRoomModel'
import { usePlayOnChange, WinterToggle } from './winter'
import type { Needed } from './CandidateReview'
import { IssuerCaptureDetails, IssuerMonitor, type IssuerCapture } from './IssuerMonitor'
import { CandidateReview } from './CandidateReview'
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { PERSONAS, type Persona } from './api'
import { evaluate, type LineSpec } from './switcher'
import { Receipt as FullReceipt } from './switcher/Receipt'
import { Form as SwitcherForm } from './switcher/Form'
import { buildInput, type CuratedRow, type FormState } from './switcher/price'
import { D } from './switcher/money'
import './SwitchAudit.css'

const funds = ['buidl', 'ustb', 'benji', 'ousg', 'usdy', 'usyc']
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
  reviewed_schedules?: {fund: string; evidence: {accession: string; as_of: string; url: string; portfolio_schedule: {rows: number}}}[]
  reviewed_auditors?: {fund: string; name: string; date: string; source: string; finding: string}[]
  portfolio_positions: { fund: string; underlying: string; date: string; source: string; weight_bps: number }[]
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
  const ustbTier = (term: Term | undefined) => term?.fund === 'ustb' && term.value === 0.15 &&
    term.scope === 'first 25M USD; 0.05% above' ? { thresholdUsd: '25000000', rateAbove: '0.0005' } : undefined
  const originTier = ustbTier(a), destinationTier = ustbTier(b)
  if (originTier || destinationTier) built.input.feeTiers = { X: originTier, Y: destinationTier }
  if (built.input.feeMeta?.fX && !a) built.input.feeMeta.fX = { kind: 'user', label: 'Origin annual fee estimate' }
  if (built.input.feeMeta?.fY && !b) built.input.feeMeta.fY = { kind: 'user', label: 'Destination annual fee estimate' }
  const canPrice = !built.errors.length && (!form.tax.enabled || !form.tax.niit || ruleRows.length > 0)
  const verdict = canPrice ? evaluate(built.input) : null
  // Print the receipt when its calculation completes (a full result appears or changes), never on load.
  const prints = usePlayOnChange(verdict && !verdict.missing.length ? `${verdict.class}:${verdict.tStarYears}:${verdict.C ?? ''}:${verdict.N ?? ''}` : null, (prev, next) => prev == null && next != null)
  const selector = (label: string, list: Term[], value: string, change: (v: string) => void,
    estimate: string, changeEstimate: (v: string) => void) =>
    <div><label>{label}<select value={value} onChange={e => change(e.target.value)}>
      <option value="">Select a sourced tier or enter an estimate</option>
      {list.map((term, index) => <option key={index} value={JSON.stringify(term.scope)}>{term.value}% · {term.scope ?? 'General tier'}</option>)}
      <option value="estimate">Enter an annual fee estimate</option>
    </select></label>
    {value === 'estimate' && <label>{label} estimate (%)<input type="number" min="0" step="any" value={estimate}
      onChange={event => changeEstimate(event.target.value)} /></label>}</div>
  const feeText = (term: Term | undefined, tier: string, estimate: string) => term ? `${term.value}% · ${ustbTier(term) ? `${term.scope} · ` : ''}sourced ${term.date}`
    : tier === 'estimate' && nonnegative(estimate) ? `${estimate}% · your estimate` : 'Select sourced tier'
  const usdText = (v: string) => nonnegative(v) ? '$' + Number(v).toLocaleString('en-US', { maximumFractionDigits: 2 }) : 'Unknown'
  const switchCost = Number(verdict?.C), saving = Number(verdict?.S)
  const payback = verdict?.tStarYears ? `${verdict.tStarYears} years`
    : !verdict || verdict.missing.length || verdict.C == null || verdict.S == null ? 'Awaiting inputs'
    : saving <= 0 ? 'Never · no annual saving' : switchCost <= 0 ? 'Immediate · no switching cost' : 'Awaiting inputs'
  const gaps = verdict ? [...verdict.missing, ...verdict.needs] : built.errors
  return <section className="ticket" aria-labelledby="ticket-title"><small className="cr-eyebrow">TRUE-COST SWITCHER</small>
    <h2 id="ticket-title" className="cr-title">The ticket office</h2>
    <div className="receipt-slot"><div key={prints} className={'paper receipt' + (prints ? ' play' : '')}>
      <h3>{audit.origin.toUpperCase()} → {audit.target.toUpperCase()}</h3>
      <p>Proposed switch · USD {nonnegative(form.amount) ? '· ' + usdText(form.amount) : ''}</p>
      <dl>
        <dt>Origin annual fee</dt><dd className={a ? '' : 'unk'}>{feeText(a, fromTier, estimateX)}</dd>
        <dt>Destination annual fee</dt><dd className={b ? '' : 'unk'}>{feeText(b, toTier, estimateY)}</dd>
        <dt>Exit cost</dt><dd className={nonnegative(exit) ? '' : 'unk'}>{usdText(exit)}</dd>
        <dt>Entry cost</dt><dd className={nonnegative(entry) ? '' : 'unk'}>{usdText(entry)}</dd>
        <dt>Payback period</dt><dd className={payback === 'Awaiting inputs' ? 'unk' : ''}>{payback}</dd>
      </dl>
      <details><summary>What completes the estimate?</summary>
        {gaps.length ? <ul>{gaps.map(g => <li key={g}>{g}</li>)}</ul>
          : <p>Select applicable annual fee tiers and enter any available execution costs to calculate the scenario.</p>}
      </details>
    </div></div>
    <p className="cr-muted">Apply a private cost scenario to the evidence in this revision. Inputs stay on your device.</p>
    {(originTier || destinationTier) && <p className="cr-muted">The USTB tier models a constant position. The issuer calculates rebates using average daily holdings.</p>}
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
  issuer_capture?: IssuerCapture | null
}
type SavedReview = { id: string; origin: string; target: string; persona: Persona; revisions: number; limitBps?: number | null; weight?: number | null; alerts?: {publication:string; date:string; source:string; prior:number; weight:number; maximum:number}[] }

function revisionLabel(revision: Revision) {
  const { result } = revision
  const evidenceDate = revision.trigger?.as_of ?? result.portfolio_positions.find(
    position => position.fund === result.target && position.underlying === result.origin)?.date
  const date = evidenceDate ? `Evidence ${evidenceDate}` : revision.recorded_at ? `Saved ${revision.recorded_at.slice(0, 10)}` : 'Date unavailable'
  return `Revision ${revision.sequence} · ${date}`
}

function PortfolioChanges({ before, after }: { before: Audit; after: Audit }) {
  const key = (p: Audit['portfolio_positions'][number]) => p.fund + '/' + p.underlying
  const old = new Map(before.portfolio_positions.map(p => [key(p), p]))
  const next = new Map(after.portfolio_positions.map(p => [key(p), p]))
  const changed = [...new Set([...old.keys(), ...next.keys()])].filter(id =>
    JSON.stringify(old.get(id)) !== JSON.stringify(next.get(id)))
  const describe = (p: Audit['portfolio_positions'][number] | undefined) =>
    p ? <a href={p.source}>{(p.weight_bps / 100).toFixed(2)}% on {p.date}</a> : 'No active observation'
  return changed.length > 0 && <section><h3>Portfolio evidence changes</h3><ul>{changed.map(id => <li key={id}>
    {id.replace('/', ' → ').toUpperCase()} · {describe(old.get(id))} → {describe(next.get(id))}
  </li>)}</ul></section>
}

function AuditorChanges({ before, after }: { before: Audit; after: Audit }) {
  const old = new Map((before.reviewed_auditors ?? []).map(row => [row.finding, row]))
  const current = new Map((after.reviewed_auditors ?? []).map(row => [row.finding, row]))
  const added = [...current.values()].filter(row => !old.has(row.finding))
  const removed = [...old.values()].filter(row => !current.has(row.finding))
  if (!added.length && !removed.length) return null
  return <section>
    <h3>Auditor evidence changes</h3>
    <ul>{[...added, ...removed].map(row => <li key={row.finding}>
      {row.fund.toUpperCase()} · {row.name} · {current.has(row.finding) ? 'Added' : 'Withdrawn'}
      {' '}· <a href={row.source}>{row.date}</a>
    </li>)}</ul>
  </section>
}

const seenKey = issuerExample ? 'token-station.issuer-reviewed' : replay ? 'token-station.ousg-example.reviewed' : 'token-station.reviewed-revisions'

function loadReviewed(): Record<string, number> {
  try {
    const value = JSON.parse(localStorage.getItem(seenKey + (replay ? demoRun : recovery)) ?? '{}')
    return value && typeof value === 'object' && !Array.isArray(value) ? value : {}
  } catch {
    return {}
  }
}

export default function SwitchAudit({ persona }: { persona: Persona }) {
  const [revisions, setRevisions] = useState<Revision[]>([])
  const [selectedRevision, setSelectedRevision] = useState(0)
  const [comparisonRevision, setComparisonRevision] = useState<number | null>(null)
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
      const result = await reviewRequest<{ changes: Change[]; audits: SavedReview[]; coverage: typeof coverage; issuerFeedUnavailable?: boolean }>(
        '/api/publications/check', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })
      setSaved(result.audits)
      setCoverage(result.coverage)
      setListError('')
      const affected = new Set(result.changes.flatMap(change => change.revised))
      const names = result.audits.filter(item => affected.has(item.id)).map(item =>
        `${item.origin.toUpperCase()} → ${item.target.toUpperCase()} (${PERSONAS.find(p => p.id === item.persona)?.label})`)
      setNotice(result.issuerFeedUnavailable
        ? 'Reviewed local evidence is available. The live Ondo feed could not be checked. Try again later.'
        : result.changes.length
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
  async function historical(apply: boolean, prepare = false) {
    setBusy(true)
    try {
      const result = await reviewRequest<{ revisions: Revision[]; audits: SavedReview[]; change: {replayed: boolean; revised: string[]} | null }>(
        prepare ? '/example/prepare' : apply ? '/example/apply' : '/example/open', { method: 'POST' })
      if (prepare) setCandidateVersion(v => v + 1)
      setSaved(result.audits)
      setRevisions(result.revisions)
      setSelectedRevision(0)
      setState(result.change ? (result.change.replayed ? 'Publication already applied. No new revisions.' :
        `${result.change.revised.length} audit reopened by the OUSG publication.`) : '')
    } catch (error) { setState(String(error)) }
    finally { setBusy(false) }
  }

  const reviewRequestVersion = useRef(0)
  const openReview = useCallback(async (id: string) => {
    const requestVersion = ++reviewRequestVersion.current
    setCostContext(null)
    setState('Loading revisions…')
    try {
      const response = await reviewRequest<{ revisions: Revision[] }>('/api/reviews/' + id)
      if (requestVersion !== reviewRequestVersion.current) return
      if (!response.revisions.length) throw new Error('This saved audit is unavailable in this workspace. Select an audit from the review queue.')
      setSelectedRevision(0)
      setComparisonRevision(null)
      setRevisions(response.revisions)
      setState('')
    } catch (error) {
      if (requestVersion !== reviewRequestVersion.current) return
      setRevisions([])
      setSelectedRevision(0)
      setComparisonRevision(null)
      setState(error instanceof Error ? error.message : 'Could not load revisions.')
    }
  }, [])

  useEffect(() => {
    const openLinkedAudit = () => {
      const id = new URLSearchParams(location.hash.split('?')[1]).get('audit')
      if (id && /^[a-f0-9]{64}$/.test(id)) void openReview(id)
    }
    openLinkedAudit()
    addEventListener('hashchange', openLinkedAudit)
    return () => removeEventListener('hashchange', openLinkedAudit)
  }, [openReview])

  async function run(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const get = (key: string) => String(form.get(key) ?? '')
    setCostContext(null)
    await runAudit(get('origin'), get('target'), get('persona'))
  }

  async function runAudit(origin: string, target: string, profile: string) {
    const requestVersion = ++reviewRequestVersion.current
    setState('Checking the Relate graph…')
    try {
      const response = await reviewRequest<{ revisions: Revision[] }>('/api/reviews', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ origin, target, persona: profile }),
      })
      void refresh()
      if (requestVersion !== reviewRequestVersion.current) return
      setSelectedRevision(0)
      setComparisonRevision(null)
      setRevisions(response.revisions)
      setState('')
      return response.revisions[0]
    } catch (error) {
      if (requestVersion === reviewRequestVersion.current) setState(error instanceof Error ? error.message : 'The audit failed.')
    }
  }
  const [costContext, setCostContext] = useState<{id: string; maximum: number; weight: number | null} | null>(null)
  const revision = revisions[selectedRevision]
  const activeId = revision?.id.split(':')[0]
  const active = saved.find(item => item.id === activeId)
  const newest = saved.find(item => item.id === activeId)?.revisions ?? revisions[0]?.sequence
  const previous = revisions[comparisonRevision ?? selectedRevision + 1]
  const audit = revision?.result
  const pending = (item: SavedReview) => item.revisions > Math.max(1, reviewed[item.id] ?? 1)
  const visibleQueue = [...saved].sort((a, b) => Number(pending(b)) - Number(pending(a)))

  function markReviewed() {
    const latest = revisions[0]
    if (!latest) return
    const id = latest.id.split(':')[0]
    const next = { ...reviewed, [id]: latest.sequence }
    setReviewed(next)
    try { localStorage.setItem(seenKey + (replay ? demoRun : recovery), JSON.stringify(next)) } catch { /* session state still works */ }
  }
  const selected = pickAudit(saved, activeId)
  const T = audit?.target.toUpperCase() ?? '', O = audit?.origin.toUpperCase() ?? ''
  const pos = audit?.portfolio_positions.find(p => p.fund === audit.target && p.underlying === audit.origin)
  const approved = revision?.trigger ? { fund: revision.trigger.fund, date: revision.trigger.as_of, source: revision.trigger.source, revision: revision.sequence, origin: audit?.origin, weight: pos?.weight_bps ?? null }
    : pos && revision ? { fund: pos.fund, date: pos.date, source: pos.source, revision: revision.sequence, origin: audit?.origin, weight: pos.weight_bps } : null
  const needed: Needed[] = !audit ? [] : [
    ...(!pos && active?.limitBps != null ? [{ title: `${T} portfolio weight`, text: `Find a dated disclosure that establishes the weight of ${O} in ${T}.` }] : []),
    ...[audit.origin, audit.target].filter(f => !audit.custody.evidence.some(e => e.fund === f && e.value != null && e.value !== ''))
      .map(f => ({ title: `${f.toUpperCase()} direct custodian`, text: `Find a dated issuer disclosure that names the custodian of ${f.toUpperCase()}.` })),
    ...(audit.access.status !== 'matched' ? [{ title: `${T} eligibility terms`, text: `Find issuer terms that confirm whether this investor profile may enter ${T}.` }] : []),
  ]
  const example = issuerExample ? 'ISSUER APPROVAL EXAMPLE' : replay ? 'HISTORICAL EXAMPLE' : null
  const [deskVersion, setDeskVersion] = useState(0)
  const desk = <CandidateReview expanded={issuerExample} version={candidateVersion + deskVersion} onDecision={() => { setCandidateVersion(value => value + 1); void refresh() }} approved={approved} needed={needed} />
  return <div className="audit">
    <header className="audit-head">
      <small className="cr-eyebrow">TOKEN STATION · AUDIT A SWITCH</small>
      <div className="fd-top"><h1>The control room</h1><WinterToggle /></div>
      <p className="cr-muted">Check whether a proposed switch changes your custody exposure, watch it against each approved publication, then price the move.
        {browserReviews && ' Audits are saved in this browser on this device.'}</p>
    </header>
    {replay ? <section className="audit-bar"><h2>{issuerExample ? 'Historical issuer approval example' : 'Historical OUSG review'}</h2>
      <p className="cr-muted">This example has its own review history. Only portfolio holdings are replayed; other evidence uses the shipped snapshot.{issuerExample && ' Decisions here affect only this example on your device.'}</p>
      <div className="audit-actions"><button type="button" className="quiet" disabled={busy} onClick={() => {
        const url = new URL(location.href)
        url.searchParams.set('demoRun', crypto.randomUUID())
        location.assign(url.href)
      }}>Restart example</button>
      {issuerExample && <button disabled={busy} onClick={() => void historical(false, true)}>Review the OUSG publication</button>}
      <button disabled={busy} onClick={() => void historical(false)}>Open example audits</button>
      {issuerExample ? <button disabled={busy || !saved.length} onClick={() => void detectExample()}>Detect December 9 issuer publication</button>
        : <button disabled={busy || !saved.length} onClick={() => void historical(true)}>Apply December 9 OUSG publication</button>}
      <a href="/#/switch">Return to personal audits</a></div>
    </section> : <div className="audit-bar"><IssuerMonitor onAuditChange={() => void refresh()} />{browserReviews && <WorkspaceBackup />}<a href="?example=ousg#/switch">Try the historical OUSG change</a></div>}
    <p role="status" className="audit-status">{state}</p>
    <section className="audit-queue"><h2>Review queue</h2>
      <p className="cr-muted">Checks Token Station’s reviewed portfolio publications when you open your personal audits.</p>
      <div className="audit-actions"><button type="button" onClick={() => void checkPublications()} disabled={issuerExample || checking || busy || (replay && !saved.length)}>
        {checking ? 'Checking publications…' : 'Check for new publications'}
      </button>
      <button type="button" className="quiet" onClick={() => void refresh()}>Refresh queue</button></div>
      {coverage.map(item => <p key={item.fund}>{item.fund.toUpperCase()} · Evidence incorporated through {item.date}</p>)}
      <p role="status">{notice}</p>
      {listError && <p role="alert">{listError}</p>}
      {!saved.length && !listError && <p>{replay ? 'Open the example audits to begin.' : 'Run an audit to save its first revision.'}</p>}
      {saved.length > 0 && <p>{saved.filter(pending).length} updated {saved.filter(pending).length === 1 ? 'audit' : 'audits'} awaiting review</p>}
      <ul className="audit-list">{visibleQueue.map(item => <li key={item.id}>
        <button type="button" className={item.id === selected?.id ? 'quiet on' : 'quiet'} aria-pressed={item.id === activeId} onClick={() => void openReview(item.id)}>
          {item.origin.toUpperCase()} → {item.target.toUpperCase()} · {PERSONAS.find(p => p.id === item.persona)?.label} · {item.revisions} {item.revisions === 1 ? 'revision' : 'revisions'}{pending(item) ? ' · Review update' : ''}
        </button>
        {item.alerts?.map(alert => <p key={alert.publication} className="cr-over">Exposure limit crossed · {item.origin.toUpperCase()} in {item.target.toUpperCase()} went from {(alert.prior/100).toFixed(2)}% to {(alert.weight/100).toFixed(2)}%, above your {alert.maximum/100}% limit. <a href={alert.source}>Issuer evidence · {alert.date}</a></p>)}
      </li>)}</ul>
    </section>
    {!replay && <form onSubmit={run} className="audit-run"><h2>Run an audit</h2>
      <div className="audit-grid">
        <label>Origin<select name="origin" defaultValue="buidl">{funds.map(f => <option key={f} value={f}>{f.toUpperCase()}</option>)}</select></label>
        <label>Destination<select name="target" defaultValue="ustb">{funds.map(f => <option key={f} value={f}>{f.toUpperCase()}</option>)}</select></label>
        <label>Investor profile<select name="persona" defaultValue={persona}>{PERSONAS.map(p => <option key={p.id} value={p.id}>{p.label}</option>)}</select></label>
      </div>
      <button type="submit" disabled={state === 'Checking the Relate graph…'}>Run audit</button>
    </form>}
    {selected && <ControlRoom item={selected} revisions={selected.id === activeId ? revisions : []} onOpen={id => void openReview(id)} onEvidenceSubmitted={() => setDeskVersion(value => value + 1)} example={example} version={candidateVersion}
      onPriceDestination={async (target, maximum, weight) => {
        const next = await runAudit(selected.origin, target, selected.persona)
        if (next) {
          setCostContext({id: next.id, maximum, weight})
          requestAnimationFrame(() => document.getElementById('ticket-title')?.scrollIntoView({block: 'start'}))
        }
      }} />}
    {audit && revision && <>
      {active && revision.sequence === newest &&
        <form key={active.id} className="audit-limit" onSubmit={async event => {
          event.preventDefault()
          const bps = Math.round(Number(new FormData(event.currentTarget).get('limit')) * 100)
          try {
            const result = await reviewRequest<{audits: SavedReview[]}>('/api/exposure-limit', {
              method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({audit:active.id,bps})})
            setSaved(result.audits)
            setState('Exposure limit saved.')
          } catch (error) { setState(String(error)) }
        }}>
          <label>Maximum {active.origin.toUpperCase()} exposure in {active.target.toUpperCase()} (%)<input name="limit" type="number" min="0" max="100" step="0.01" required defaultValue={active.limitBps == null ? '' : active.limitBps/100}/></label>
          <button>Save exposure limit</button>
          {active.limitBps != null && <p>Watching {active.limitBps/100}% · {active.weight == null ? 'Insufficient evidence' : 'Latest weight: '+(active.weight/100).toFixed(2)+'%'}</p>}
        </form>}
      <SharedVault audit={audit} />
    </>}
    {desk}
    {audit && revision && <>
      {costContext?.id === revision.id && <p className="cr-muted">Comparison at selection · BUIDL limit {costContext.maximum / 100}% · {costContext.weight == null
        ? 'destination weight unknown' : `${costContext.weight / 100}% reported weight${costContext.weight > costContext.maximum ? ' · above your limit' : ''}`}.</p>}
      <Receipt key={revision.id.split(':')[0]} audit={audit} recordedAt={revision.recorded_at} auditId={revision.id.split(':')[0]} latest={revision.sequence === newest} />
    </>}
    {audit && revision && <details className="audit-more" open={new URLSearchParams(location.hash.split('?')[1]).has('audit') || undefined}><summary>Replay dated decisions, access and redemption evidence</summary>
      <section><h2>Audit history</h2>
        {activeId && newest > revisions[0].sequence && <button onClick={() => void openReview(activeId)}>Open updated audit</button>}
        <label>Decision to replay<select value={selectedRevision} onChange={event => { setSelectedRevision(Number(event.target.value)); setComparisonRevision(null) }}>
          {revisions.map((item, index) => <option key={item.id} value={index}>
            {revisionLabel(item)}{item.sequence === newest ? ' · Latest' : ''}
          </option>)}
        </select></label>
        {revisions.length > 1 && <label>Compare with<select value={comparisonRevision ?? (previous ? selectedRevision + 1 : '')}
          onChange={event => setComparisonRevision(event.target.value === '' ? null : Number(event.target.value))}>
          <option value="">Choose a different revision</option>
          {revisions.map((item, index) => index !== selectedRevision && <option key={item.id} value={index}>
            {revisionLabel(item)}
          </option>)}
        </select></label>}
        {previous && <p>Comparing revision {previous.sequence} → revision {revision.sequence}. Values use the evidence recorded in each revision.</p>}
        <p>{audit.origin.toUpperCase()} → {audit.target.toUpperCase()} · Direct custody {audit.custody.status}</p>
        {revision.trigger && <p>Triggered by {revision.trigger.fund.toUpperCase()} publication · <a href={revision.trigger.source}>{revision.trigger.as_of}</a>
          {revision.trigger.coverage === 'partial' && ' · Partial coverage'}</p>}
        {revision.issuer_capture && <IssuerCaptureDetails capture={revision.issuer_capture}
          title="Issuer capture used for this revision" />}
        {revision.sequence === newest && revision.sequence > 1 && (reviewed[revision.id.split(':')[0]] ?? 1) < revision.sequence &&
          <button type="button" onClick={markReviewed}>Mark update reviewed</button>}
        {audit.reviewed_schedules?.length ? <section><h3>Reviewed regulatory schedules</h3>
          <ul>{audit.reviewed_schedules.map(row => <li key={row.evidence.accession}>
            {row.fund.toUpperCase()} · {row.evidence.portfolio_schedule.rows} reported positions · <a href={row.evidence.url}>{row.evidence.as_of}</a>
          </li>)}</ul>
        </section> : null}
        {audit.reviewed_auditors?.length ? <section>
          <h3>Reviewed auditor disclosures</h3>
          <ul>{audit.reviewed_auditors.map(row => <li key={row.finding}>
            {row.fund.toUpperCase()} · {row.name} · <a href={row.source}>{row.date}</a>
          </li>)}</ul>
        </section> : null}
        {previous && <><AuditorChanges before={previous.result} after={audit} />
          <PortfolioChanges before={previous.result} after={audit} /></>}
      </section>
      <section><h2>Destination access · {audit.access.status}</h2>
        <EvidenceList rows={audit.access.evidence} />
        <h3>Documented entry minimum</h3><EvidenceList rows={audit.minimums} />
        <h3>Origin redemption</h3>
        {audit.redemption.map((r, i) => <div key={i}>
          {r.route && <p>{r.route} · {r.routeStatus} · <a href={r.routeSource}>{r.routeDate}</a></p>}
          {r.businessDays === true && <p>Business days only · {r.daysStatus} · <a href={r.daysSource}>{r.daysDate}</a></p>}
          {!r.route && r.businessDays !== true && <p className="cr-gap">Redemption route unresolved.</p>}
        </div>)}
        {audit.redemption.length === 0 && <p className="cr-gap">Redemption route unresolved.</p>}
      </section>
    </details>}
  </div>
}
