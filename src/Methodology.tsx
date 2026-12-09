import { useEffect, useState } from 'react'
import { PERSONAS, hashFor, viewHash, type Extras, type Persona } from './api'
import { FLAG_LABEL, RULE_INFO, ruleNo } from './xray'
import { StatusLegend } from './Status'
import { RuleLine } from './motion'

const RULE_ORDER = ['R1_ELIGIBILITY', 'R2_MINIMUM', 'R3_COST_NO_BENEFIT', 'R4_YES_INSTITUTION', 'R5_YES_RETAIL', 'R6_DEFAULT']
const FLAGS: [string, string][] = [
  ['LOW_HOLDERS', 'Fewer than 100 holders are on record, so the product is thinly held.'],
  ['BUSINESS_DAYS_ONLY', 'Redemption runs on business days only.'],
  ['STALE_DATA', 'A figure the verdict leans on is older than 72 hours.'],
  ['SOURCES_DISAGREE', 'Two sources conflict on eligibility, fee, a minimum, or the redemption route.'],
  ['YIELD_NOT_COMPARABLE', 'The product and SGOV report yield on different measures, so no gap is computed.'],
]
const SOURCES: [string, string, string][] = [
  ['Size and APY', 'DefiLlama', 'Daily, 06:00 ET'],
  ['Ethereum holder counts', 'Blockscout', 'Daily, 06:00 ET'],
  ['Treasury bill reference rates', 'U.S. Treasury daily par yield curve', 'Daily, 06:00 ET (business days only)'],
  ['Fees, minimums, eligibility, structure, service providers', 'Issuer pages, prospectuses and press releases', 'Checked by hand; reviewed monthly'],
  ['SGOV twin', 'iShares fund page', 'Checked by hand; reviewed monthly'],
]
const GAPS = [
  'USTB auditor: two Superstate pages disagree (Ernst & Young and PricewaterhouseCoopers).',
  'OUSG fee waiver: Ondo pages show older end dates; only secondary sources say 2027-01-01. Re-check after that date.',
  'BUIDL minimum redemption ($250k) and standard redemption cutoff: aggregator source only.',
  'BENJI yield: a dated manual figure, because Franklin Templeton loads its yields by script.',
  'Holders: Ethereum only. Other chains are not counted.',
]

export function Methodology({ persona, extras }: { persona: Persona; extras: Extras }) {
  const [counts, setCounts] = useState<Record<string, number> | null>(null)
  useEffect(() => {
    fetch('/api/facts').then(r => (r.ok ? r.json() : [])).then((rows: { status: string }[]) => {
      const c: Record<string, number> = {}
      for (const r of rows) c[r.status] = (c[r.status] ?? 0) + 1
      setCounts(c)
    }).catch(() => setCounts(null))
  }, [])
  const total = counts ? Object.values(counts).reduce((a, b) => a + b, 0) : 0
  return (
    <div className="prose">
      <p><a href={hashFor(null, persona, null, extras)}>← All products</a></p>
      <h1>How Token Station works</h1>
      <p className="sub">Three promises: no number without a source and a date, no verdict without a rule, and nothing to sign up for. This page lists the rules, the sources, and what we do not yet know.</p>

      <figure className="explainer">
        <video controls preload="none" poster="/media/explainer-poster.jpg" width="1280" height="720" aria-describedby="explainer-desc">
          <source src="/media/token-station-explainer.mp4" type="video/mp4" />
        </video>
        <figcaption id="explainer-desc">A 39-second ride through the station: your investor type is the ticket, six rules are the stops, and every fact carries a tagged source. With sound.</figcaption>
      </figure>

      <h2>The rules</h2>
      <p>Rules run in order and the first match decides. The same inputs always give the same verdict. Below, a product that reaches the end of the line with nothing decided gets No clear edge.</p>
      <RuleLine rule="R6_DEFAULT" outcome="NO_CLEAR_EDGE" />
      <ul className="rules-list">
        {RULE_ORDER.map(id => <li key={id}><strong>{ruleNo(id)}.</strong> {RULE_INFO[id]?.checks}</li>)}
      </ul>
      <p className="muted">A benefit counts only when it is verified: 24/7 redemption, collateral use, or a registered fund held on-chain. A missing fact is never guessed; the verdict says what it could not use.</p>

      <h2>Flags</h2>
      <p>Flags sit beside a verdict without changing it.</p>
      <ul>{FLAGS.map(([c, t]) => <li key={c}><strong>{FLAG_LABEL[c] ?? c}.</strong> {t}</li>)}</ul>

      <h2>Who you are</h2>
      <p>Verdicts depend on investor type: {PERSONAS.map(p => p.label).join(', ')}. <a href={viewHash('matrix', persona, extras)}>See every product for every type</a></p>

      <h2>Where the numbers come from</h2>
      <table className="prov"><thead><tr><th>Data</th><th>Source</th><th>Updated</th></tr></thead>
        <tbody>{SOURCES.map(([d, s, u]) => <tr key={d}><td>{d}</td><td>{s}</td><td>{u}</td></tr>)}</tbody></table>
      <p className="muted">Aggregators such as RWA.xyz are used only to cross-check, never as the only source for a verified fact.</p>

      <h2>How sure we are</h2>
      <StatusLegend />
      {counts && total > 0 && <p>Right now: {counts.confirmed ?? 0} of {total} recorded facts are confirmed, {counts.unconfirmed ?? 0} unconfirmed, {counts.conflicting ?? 0} conflicting.</p>}

      <h2>What we do not know yet</h2>
      <ul>{GAPS.map(g => <li key={g}>{g}</li>)}</ul>

      <footer>Educational tool. Not investment advice. Yields move with rates; nothing here is guaranteed.</footer>
    </div>
  )
}
