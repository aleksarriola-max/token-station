import { useEffect, useState } from 'react'
import { browserReviews, reviewRequest } from './reviewFetch'
import { PERSONAS, type Persona } from './api'

type Finding = {id: string; fund: string; status: string; reason: string | null; reviewed_at: string | null; approved_by?: string; approval_reason?: string; withdrawn_by?: string; withdrawal_reason?: string;
  evidence: {previous: {evidence: {value: string}} | null; current: {evidence: {value: string; url: string; as_of?: string}}}}

export type IssuerCapture = { source: string; body_sha256: string; body_bytes: number; locator: string; captured_at: string }
type Portfolio = { as_of: string; source: string; positions: Record<string, number> }
type Candidate = { id: string; publication: Portfolio; prior: Portfolio; status: string }
type AffectedAudit = { id: string; origin: string; target: string; persona: Persona }
type ProviderCheck = {
  verified?: {evidence: {value: string; url: string; location: string; as_of: string}; checked_at: string; sha256: string}
  attempts: {at: string; status: string}[]
  changes?: {id: string; at: string; changed: string[]; previous: {evidence: {value: string; as_of: string}};
    current: {evidence: {value: string; as_of: string; url: string}}}[]
}
type UstbCheck = { attempt: {at: string; status: string}; verified?: {checked_at: string; evidence: {
  as_of: string; source: string; rows: number; buidl_weight_bps: number | null; capture?: IssuerCapture
}} }
type Feed = { observed: { publication: Portfolio; checked_at: string; capture?: IssuerCapture }; candidates: Candidate[]; provider_documents?: Record<string, ProviderCheck>; ustb_holdings_discovery?: UstbCheck; benji_filing_discovery?: {
  status: string; last_success?: string; window_size?: number; checked_in_window?: number; documents?: Record<string, {as_of: string; accession: string; form?: string; sha256: string; url: string; reported_accountant?: {name: string; locator: string};
    portfolio_schedule?: {rows: number; incomplete_rows: number; categories: {name: string; rows: number; reported_value_usd: string}[]}} >
}; attempts?: {at: string; status: string; cutoff: string | null}[] }

function displayUtc(value: string) {
  const instant = Date.parse(value)
  return Number.isFinite(instant) ? `${new Date(instant).toISOString().slice(0, 16).replace('T', ' ')} UTC` : 'Time unavailable'
}

export function IssuerCaptureDetails({ capture, title }: { capture: IssuerCapture; title: string }) {
  return <details>
    <summary>{title}</summary>
    <dl>
      <dt>Document section</dt><dd>{capture.locator}</dd>
      <dt>Captured</dt><dd>{displayUtc(capture.captured_at)}</dd>
      <dt>Response size</dt><dd>{capture.body_bytes.toLocaleString('en-US')} bytes</dd>
      <dt>Response SHA-256</dt><dd><code style={{overflowWrap: 'anywhere'}}>{capture.body_sha256}</code></dd>
    </dl>
  </details>
}

export function IssuerMonitor({ onAuditChange }: { onAuditChange?: () => void }) {
  const [feed, setFeed] = useState<Feed>()
  const [error, setError] = useState('')
  const [findings, setFindings] = useState<Finding[]>()
  const [scheduleMessages, setScheduleMessages] = useState<Record<string, string>>({})
  const [impacts, setImpacts] = useState<Record<string, {audits: AffectedAudit[]} | {message: string}>>({})
  async function previewImpact(id: string) {
    setImpacts(previous => ({...previous, [id]: {message: 'Checking saved audits…'}}))
    try {
      const impact = await reviewRequest<{audits: AffectedAudit[]}>('/api/issuer-impact?id=' + encodeURIComponent(id))
      setImpacts(previous => ({...previous, [id]: impact}))
    } catch (error) {
      setImpacts(previous => ({...previous, [id]: {message: String(error)}}))
    }
  }
  async function approveSchedule(accession: string, checksum: string, fields: FormData) {
    try {
      const result = await reviewRequest<{revised: string[]; replayed: boolean}>('/api/regulatory-schedule/approve', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({accession, checksum, reviewer: fields.get('reviewer'), reason: fields.get('reason'), checked: fields.get('checked') === 'on', replaces: String(fields.get('replaces') ?? '').trim()}),
      })
      setScheduleMessages(previous => ({...previous, [accession]: result.replayed
        ? 'This filing was already recorded.' : 'Approved in this browser. Audits revised: ' + result.revised.length}))
      onAuditChange?.()
    } catch (error) {
      setScheduleMessages(previous => ({...previous, [accession]: String(error)}))
    }
  }
  const [findingError, setFindingError] = useState('')
  async function runFindingRequest(action: 'sync' | 'review' | 'approve' | 'withdraw', args: Record<string, string> = {}) {
    setFindingError('')
    try {
      const result = await reviewRequest<{findings: Finding[]}>('/api/provider-findings/' + action, {
        method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(args),
      })
      setFindings(result.findings)
      if (action === 'approve' || action === 'withdraw') onAuditChange?.()
    } catch (error) { setFindingError(String(error)) }
  }
  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/issuer/ousg', {signal:controller.signal})
      .then(async response => {
        if (!response.ok) throw new Error()
        const value: Feed = await response.json()
        if (!value.observed?.publication || !Array.isArray(value.candidates)) throw new Error()
        setFeed(value)
      })
      .catch(() => { if (!controller.signal.aborted) setError('Issuer monitor unavailable.') })
    return () => controller.abort()
  }, [])
  const pending = feed?.candidates.filter(c => c.status === 'pending') ?? []
  const lastAttempt = feed?.attempts?.at(-1)?.status
  const ustb = feed?.ustb_holdings_discovery
  const age = feed ? Date.now() - Date.parse(feed.observed.checked_at) : null
  return <section><h2>OUSG issuer monitor</h2>
    {error && <p role="alert">{error}</p>}
    <p>Scheduled every 6 hours. This status tracks the Ondo portfolio separately from market data.</p>
    {feed && <><p>{age != null && age > 8 * 3_600_000 ? 'Check overdue. ' : ''}Latest successful Ondo check: {displayUtc(feed.observed.checked_at)}.
      {' '}<a href={feed.observed.publication.source}>Issuer portfolio dated {feed.observed.publication.as_of}</a>.</p>
      {(lastAttempt === 'source_failed' || lastAttempt === 'observation_rejected') &&
        <p role="status">Latest Ondo check could not verify the portfolio. Showing the last verified observation.</p>}
      {feed.observed.capture && <IssuerCaptureDetails capture={feed.observed.capture} title="Latest Ondo source capture" />}
      {feed.attempts?.length ? <details><summary>Recent Ondo checks</summary>
        <ul>{feed.attempts.slice(-8).reverse().map(attempt => <li key={attempt.at}>
          {displayUtc(attempt.at)} · {({
            source_failed: 'Source check failed', observation_rejected: 'Observation rejected', decision_blocked: 'Decision blocked', new_pending: 'New publication pending', pending_review: 'Awaiting review',
            no_change: 'No new publication', approve: 'Publication approved', reject: 'Publication rejected',
          } as Record<string, string>)[attempt.status] ?? attempt.status}
          {attempt.cutoff && ' · Portfolio ' + attempt.cutoff}
        </li>)}</ul>
      </details> : null}
      <p>{pending.length} pending issuer {pending.length === 1 ? 'publication' : 'publications'}</p>
      {pending.map(candidate => {
        const impact = impacts[candidate.id]
        return <article key={candidate.id}><h3>Portfolio dated {candidate.publication.as_of}</h3>
        <ul>{Object.entries(candidate.publication.positions).map(([fund,bps]) =>
          <li key={fund}>{fund.toUpperCase()}: {candidate.prior.positions[fund] === undefined ? 'Unknown' : (candidate.prior.positions[fund]/100).toFixed(2)+'%'} → {(bps/100).toFixed(2)}%</li>)}</ul>
        <p>Candidate fingerprint: <code>{candidate.id}</code></p>
        {browserReviews && <button type="button" onClick={() => void previewImpact(candidate.id)}>Preview impact on my audits</button>}
        {impact && ('message' in impact ? <p role="status">{impact.message}</p> : <>
          <p role="status">{impact.audits.length ? 'Audits Relate would recheck on approval' : 'No saved audits would be rechecked.'}</p>
          <ul>{impact.audits.map(audit => <li key={audit.id}>{audit.origin.toUpperCase()} → {audit.target.toUpperCase()} · {PERSONAS.find(persona => persona.id === audit.persona)?.label ?? audit.persona}</li>)}</ul>
        </>)}
        <a href="https://github.com/aleksarriola-max/token-station/actions/workflows/ousg-monitor.yml">Owner review: run workflow on main with the fingerprint and rationale</a>
      </article>})}</>}
    {ustb && <details><summary>USTB holdings check</summary>
      <p>{ustb.attempt.status === 'unavailable' ? 'Latest check unavailable' : ustb.attempt.status === 'changed' ? 'Issuer table changed' : 'Issuer table checked'} · {displayUtc(ustb.attempt.at)}</p>
      {ustb.verified && <>
        <p><a href={ustb.verified.evidence.source}>Issuer holdings dated {ustb.verified.evidence.as_of}</a> · {ustb.verified.evidence.rows} reported rows.</p>
        <p>{ustb.verified.evidence.buidl_weight_bps == null ? 'BUIDL weight is unreported in this table.' : `The issuer table reports ${(ustb.verified.evidence.buidl_weight_bps / 100).toFixed(2)}% in BUIDL. Awaiting local evidence review.`}</p>
        <p>Last verified {displayUtc(ustb.verified.checked_at)}.</p>
        {ustb.verified.evidence.capture && <IssuerCaptureDetails capture={ustb.verified.evidence.capture}
          title="Latest Superstate source capture" />}
      </>}
    </details>}
    {feed?.provider_documents && <details><summary>Primary auditor documents</summary>
      <ul>{Object.entries(feed.provider_documents).map(([fund, source]) => <li key={fund}>
        <strong>{fund.toUpperCase()} auditor disclosure</strong>
        {source.attempts.at(-1)?.status === 'verification_failed' && <p>Latest check failed.</p>}
        {source.verified && <p>{source.verified.evidence.value} · {source.verified.evidence.as_of} ·
          {' '}<a href={source.verified.evidence.url}>{source.verified.evidence.location}</a>
          {' '}· Verified {displayUtc(source.verified.checked_at)}
          {source.attempts.at(-1)?.status === 'document_changed' && ' · Document fingerprint changed'}</p>}
        {source.changes?.map(change => <details key={change.id}>
          <summary>Auditor evidence change pending review · {displayUtc(change.at)}</summary>
          <p>{change.previous.evidence.value} ({change.previous.evidence.as_of}) → {change.current.evidence.value} ({change.current.evidence.as_of})</p>
          <p>Fields changed · {change.changed.join(', ')}. <a href={change.current.evidence.url}>Check issuer document</a></p>
        </details>)}
      </li>)}</ul>
    </details>}
    {feed && <details><summary>BENJI regulatory filing discovery</summary>
      <p>{({checked: 'EDGAR index checked', partial: 'EDGAR check incomplete', unavailable: 'EDGAR check unavailable',
        contact_not_configured: 'EDGAR contact configuration pending'} as Record<string, string>)[feed.benji_filing_discovery?.status ?? ''] ?? 'The public feed has not reported an EDGAR discovery status.'}</p>
      {feed.benji_filing_discovery?.last_success && <p>Last successful EDGAR check: {displayUtc(feed.benji_filing_discovery.last_success)}.</p>}
      {feed.benji_filing_discovery?.window_size != null && <p>
        Reviewed {feed.benji_filing_discovery.checked_in_window ?? 0} of {feed.benji_filing_discovery.window_size} recent filings.
      </p>}
      <ul>{Object.values(feed.benji_filing_discovery?.documents ?? {}).sort((a, b) => b.as_of.localeCompare(a.as_of)).slice(0, 8)
        .map(filing => <li key={filing.accession}><a href={filing.url}>Portfolio filing · {filing.as_of}</a> · Exact series verified
          {filing.reported_accountant && <p>Reported public accountant · {filing.reported_accountant.name}
            {' '}· <code>{filing.reported_accountant.locator}</code></p>}
          {filing.portfolio_schedule && <details>
            <summary>Reported portfolio schedule · {filing.portfolio_schedule.rows} rows</summary>
            <p>Reported values in USD, including sponsor support.</p>
            {filing.form === 'N-MFP3/A' && <p>SEC amendment · {filing.accession}</p>}
            {filing.portfolio_schedule.incomplete_rows > 0 && <p>{filing.portfolio_schedule.incomplete_rows} incomplete rows excluded.</p>}
            <ul>{filing.portfolio_schedule.categories.map(category => <li key={category.name}>{category.name} · {category.rows} rows ·
              {' '}{new Intl.NumberFormat('en-US', {style: 'currency', currency: 'USD'}).format(Number(category.reported_value_usd))}</li>)}</ul>
            {browserReviews && filing.portfolio_schedule.incomplete_rows === 0 && <form onSubmit={event => {
              event.preventDefault()
              void approveSchedule(filing.accession, filing.sha256, new FormData(event.currentTarget))
            }}>
              <label>Approver<input name="reviewer" required maxLength={120} /></label>
              <label>Approval rationale<input name="reason" required maxLength={500} /></label>
              {filing.form === 'N-MFP3/A' && <label>
                Previously approved accession for this cutoff, if any<input name="replaces" pattern="[0-9]{10}-[0-9]{2}-[0-9]{6}" />
              </label>}
              <label><input name="checked" type="checkbox" required /> I checked the filed schedule and cutoff.</label>
              <button>Approve reported schedule</button>
              <p role="status">{scheduleMessages[filing.accession]}</p>
            </form>}
          </details>}
        </li>)}</ul>
    </details>}
    {browserReviews && feed?.provider_documents && <section>
      <h3>Local provider evidence reviews</h3>
      <button type="button" onClick={() => void runFindingRequest('sync')}>Load provider findings</button>
      {findingError && <p role="alert">{findingError}</p>}
      {findings?.length === 0 && <p>No provider corrections recorded.</p>}
      {findings?.map(finding => <div key={finding.id}>
        <p>{finding.fund.toUpperCase()} auditor document · {finding.status}{finding.reason && ' · ' + finding.reason}</p>
        <p>{finding.evidence.previous ? finding.evidence.previous.evidence.value + ' → ' : finding.status === 'approved' ? 'Dated auditor evidence approved · ' : 'Auditor evidence missing for this cutoff · '}
          {finding.evidence.current.evidence.value}
          {finding.evidence.current.evidence.as_of && ' · ' + finding.evidence.current.evidence.as_of}
          {' '}· <a href={finding.evidence.current.evidence.url}>Issuer document</a></p>
        {finding.approved_by && <p>Approved by {finding.approved_by} · {finding.approval_reason}</p>}
        {finding.status === 'pending' && <form onSubmit={event => {
          event.preventDefault()
          const reason = String(new FormData(event.currentTarget).get('reason') ?? '')
          void runFindingRequest('review', {id: finding.id, reason})
        }}>
          <label>Review note<input name="reason" required maxLength={500} /></label>
          <button>Mark finding reviewed</button>
        </form>}
        {finding.withdrawn_by && <p>Withdrawn by {finding.withdrawn_by} · {finding.withdrawal_reason}</p>}
        {finding.status === 'approved' && <details>
          <summary>Withdraw approved auditor evidence</summary>
          <form onSubmit={event => {
            event.preventDefault()
            const fields = new FormData(event.currentTarget)
            void runFindingRequest('withdraw', {id: finding.id, reviewer: String(fields.get('reviewer') ?? ''),
              reason: String(fields.get('withdrawalReason') ?? '')})
          }}>
            <label>Reviewer<input name="reviewer" required maxLength={120} /></label>
            <label>Withdrawal rationale<input name="withdrawalReason" required maxLength={500} /></label>
            <button>Record withdrawal</button>
          </form>
        </details>}
        {finding.status === 'reviewed' && <form onSubmit={event => {
          event.preventDefault()
          const fields = new FormData(event.currentTarget)
          void runFindingRequest('approve', {id: finding.id, reviewer: String(fields.get('reviewer') ?? ''),
            reason: String(fields.get('approvalReason') ?? '')})
        }}>
          <label>Approver<input name="reviewer" required maxLength={120} /></label>
          <label>Approval rationale<input name="approvalReason" required maxLength={500} /></label>
          <button>Approve dated auditor evidence</button>
        </form>}
      </div>)}
    </section>}
    <a href="?example=issuer#/switch">Try issuer detection and approval in a private example</a>
  </section>
}
