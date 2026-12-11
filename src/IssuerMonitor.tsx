import { useEffect, useState } from 'react'

type Portfolio = { as_of: string; source: string; positions: Record<string, number> }
type Candidate = { id: string; publication: Portfolio; prior: Portfolio; status: string }
type Feed = { observed: { publication: Portfolio; checked_at: string }; candidates: Candidate[]; attempts?: {at: string; status: string; cutoff: string | null}[] }

export function IssuerMonitor() {
  const [feed, setFeed] = useState<Feed>()
  const [error, setError] = useState('')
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
  const age = feed ? Date.now() - Date.parse(feed.observed.checked_at) : null
  return <section><h2>OUSG issuer monitor</h2>
    {error && <p role="alert">{error}</p>}
    <p>Scheduled every 6 hours. This status tracks the Ondo portfolio separately from market data.</p>
    {feed && <><p>{age != null && age > 8 * 3_600_000 ? 'Check overdue. ' : ''}Latest successful Ondo check: {feed.observed.checked_at.slice(0,16).replace('T',' ')} UTC.
      {' '}<a href={feed.observed.publication.source}>Issuer portfolio dated {feed.observed.publication.as_of}</a>.</p>
      {feed.attempts?.length ? <details><summary>Recent Ondo checks</summary>
        <ul>{feed.attempts.slice(-8).reverse().map(attempt => <li key={attempt.at}>
          {attempt.at.slice(0, 16).replace('T', ' ')} UTC · {({
            source_failed: 'Source check failed', new_pending: 'New publication pending', pending_review: 'Awaiting review',
            no_change: 'No new publication', approve: 'Publication approved', reject: 'Publication rejected',
          } as Record<string, string>)[attempt.status] ?? attempt.status}
          {attempt.cutoff && ' · Portfolio ' + attempt.cutoff}
        </li>)}</ul>
      </details> : null}
      <p>{pending.length} pending issuer {pending.length === 1 ? 'publication' : 'publications'}</p>
      {pending.map(candidate => <article key={candidate.id}><h3>Portfolio dated {candidate.publication.as_of}</h3>
        <ul>{Object.entries(candidate.publication.positions).map(([fund,bps]) =>
          <li key={fund}>{fund.toUpperCase()}: {candidate.prior.positions[fund] === undefined ? 'Unknown' : (candidate.prior.positions[fund]/100).toFixed(2)+'%'} → {(bps/100).toFixed(2)}%</li>)}</ul>
        <p>Candidate fingerprint: <code>{candidate.id}</code></p>
        <a href="https://github.com/aleksarriola-max/token-station/actions/workflows/ousg-monitor.yml">Owner review: run workflow on main with the fingerprint and rationale</a>
      </article>)}</>}
    <a href="?example=issuer#/switch">Try issuer detection and approval in a private example</a>
  </section>
}
