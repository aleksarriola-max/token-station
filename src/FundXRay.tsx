import { useJson } from './useJson'
import { useState, type ReactNode } from 'react'
import { OUTCOME_LABEL, PERSONAS, apiQuery, hashFor, usd, type Extras, type Persona, type ProductDetail } from './api'
import { INSTITUTION, MIN_HISTORY_POINTS, factsFor, fieldLabel, sparkPoints, feeDrag, feeMultiple, gapOverYears, RULE_INFO, plainInputs, ruleNo, host, oldestInput, parseVal, provenance, show, yieldMath, type Fact } from './xray'
import { Controls, CopyLink, PersonaNav, PrintButton } from './Shell'
import { plainLine } from './plain'
import { StatusMark } from './Status'
import { RuleLine, SplitFlap } from './motion'
import { browserReviews, replay, reviewRequest } from './reviewFetch'

const Src = ({ url, date }: { url: string; date: string }) => (
  <span className="src"><a href={url} target="_blank" rel="noreferrer">{host(url)}</a> · {date.slice(0, 10)}</span>
)
const Badge = ({ s }: { s: Fact['status'] }) => <StatusMark s={s} />
const Row = ({ label, children }: { label: string; children: ReactNode }) => (
  <div className="row"><dt>{label}</dt><dd>{children}</dd></div>
)
const Unknown = ({ label }: { label: string }) => <Row label={label}><span className="na">Not established yet</span></Row>
type MetricComparison = { delta: number | null; unknown: string | null; observations: { asOf: string; value: number; source: string }[] }

function MarketChange({ fund }: { fund: string }) {
  const [result, setResult] = useState<Record<'aum_usd' | 'apy_defillama', MetricComparison>>()
  const [status, setStatus] = useState('')
  async function compare() {
    setStatus('Comparing observations…')
    try {
      setResult(await reviewRequest<Record<'aum_usd' | 'apy_defillama', MetricComparison>>('/api/market-change', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ fund }),
      }))
      setStatus('')
    } catch (error) { setStatus(String(error)) }
  }
  const dollars = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 })
  return <section className="lens" aria-label="Dated market observations">
    <button type="button" onClick={() => void compare()}>Compare dated AUM and APY</button>
    {status && <p role="status">{status}</p>}
    {result && <dl>{(['aum_usd', 'apy_defillama'] as const).map(key => {
      const row = result[key], isAum = key === 'aum_usd'
      const plus = row.delta != null && row.delta > 0 ? '+' : ''
      return <Row key={key} label={isAum ? 'AUM change' : 'Reported APY change'}>
        <strong>{row.delta == null ? row.unknown : plus + (isAum ? dollars.format(row.delta) : `${row.delta} percentage points`)}</strong>
        <ul>{row.observations.map(observation => <li key={`${observation.asOf}:${observation.source}:${observation.value}`}>
          {isAum ? dollars.format(observation.value) : `${observation.value}%`} <Src url={observation.source} date={observation.asOf} />
        </li>)}</ul>
      </Row>
    })}</dl>}
  </section>
}
const FactRows = ({ facts, field, label }: { facts: Fact[]; field: string; label: string }) => {
  const fs = factsFor(facts, field)
  if (!fs.length) return <Unknown label={label} />
  return <>{fs.map((f, i) => (
    <Row key={i} label={label + (f.scope ? ` (${f.scope})` : '')}>{show(f)} <Badge s={f.status} /> <Src url={f.source_url} date={f.retrieved_at} /></Row>
  ))}</>
}

function History({ id, metric, label, fmt }: { id: string; metric: string; label: string; fmt: (n: number) => string }) {
  const history = useJson<{ value: number; t: string }[]>(`/api/history?product=${id}&metric=${metric}`)
  const pts = history?.data
  if (history?.error) return <Row label={label}>Could not load history ({history.error}).</Row>
  if (!pts) return <Row label={label}><span className="na">Loading…</span></Row>
  if (pts.length < MIN_HISTORY_POINTS) return <Row label={label}><span className="na">Appears once {MIN_HISTORY_POINTS} daily snapshots are stored ({pts.length} so far).</span></Row>
  const vals = pts.map(p => p.value)
  return (
    <Row label={label}>
      <svg viewBox="0 0 240 48" width="240" height="48" role="img" aria-label={`${label}: from ${fmt(vals[0])} on ${pts[0].t.slice(0, 10)} to ${fmt(vals[vals.length - 1])} on ${pts[pts.length - 1].t.slice(0, 10)}`}>
        <polyline className="spark" pathLength={1} points={sparkPoints(vals, 240, 48)} fill="none" stroke="var(--accent)" strokeWidth="2" strokeLinejoin="round" />
      </svg>
      <div className="na">{fmt(vals[0])} on {pts[0].t.slice(0, 10)} → {fmt(vals[vals.length - 1])} on {pts[pts.length - 1].t.slice(0, 10)} · {pts.length} daily snapshots</div>
    </Row>
  )
}

function FeeDrag({ fee, twinFee, gap }: { fee: number; twinFee: number; gap: number | null }) {
  const [amt, setAmt] = useState('50000')
  const n = Number(amt.replace(/[$,\s]/g, ''))
  const d = n > 0 ? feeDrag(n, fee, twinFee) : null
  return (
    <Row label="Fee on your amount">
      <label className="inline">Amount <input inputMode="numeric" value={amt} onChange={e => setAmt(e.target.value)} aria-label="Amount to invest" /></label>
      {d ? <div>{usd(d.product)} per year at {fee}% versus {usd(d.twin)} at {twinFee}% for SGOV: {d.extra >= 0 ? usd(d.extra) + ' more' : usd(-d.extra) + ' less'} per year.
        <span className="na"> Fees only, as sourced above. Ignores yield, taxes and trading costs.</span></div> : <span className="na">Enter an amount.</span>}
      {n > 0 && gap !== null && (
        <div>Net yield gap versus SGOV ({gap > 0 ? '+' : ''}{gap} points), if it stayed the same: {gapOverYears(n, gap, [1, 3, 5]).map(g => `${g.dollars >= 0 ? '+' : '−'}${usd(Math.abs(g.dollars))} over ${g.years} yr`).join(' · ')}.
          <span className="na"> Illustration only: rates move, so the gap will too. No compounding.</span></div>
      )}
    </Row>
  )
}

export default function XRay({ id, persona, lens, extras }: { id: string; persona: Persona; lens: number | null; extras: Extras }) {

  const { data: d, error: err } = useJson<ProductDetail>(`/api/product?id=${id}&${apiQuery(persona, extras)}`) ?? {}


  if (err) return <p className="err">Could not load this product ({err}). <a href={hashFor(null, persona, null, extras)}>Back to all products</a></p>
  if (!d) return <p className="muted">Loading…</p>

  const { product, verdict, facts, metrics, twin } = d
  const metric = (m: string) => metrics.find(x => x.metric === m)
  const twinExp = twin.find(t => t.metric === 'expense_ratio_pct')
  const mult = feeMultiple(facts, twinExp?.value)
  const fees = factsFor(facts, 'fee_pct').map(f => parseVal(f.value)).filter((x): x is number => typeof x === 'number')
  const topFee = fees.length ? Math.max(...fees) : null
  const minIn = factsFor(facts, 'min_in_usd')[0]
  const ym = yieldMath(facts, twin)
  const oldest = oldestInput(provenance(facts, metrics))
  const apyDl = metric('apy_defillama')
  const tbill1 = twin.find(t => t.metric === 'tbill_1m_cmt_pct')
  const tbill3 = twin.find(t => t.metric === 'tbill_3m_cmt_pct')
  const holders = metric('holders')
  const holdersEth = metric('holders_ethereum')
  const aum = metric('aum_usd')
  const bizOnly = factsFor(facts, 'redemption_business_days_only').some(f => parseVal(f.value) === true)
  const routeDisputed = factsFor(facts, 'redemption_route').some(f => f.status === 'conflicting')
  const eligible = (parseVal(factsFor(facts, 'eligibility')[0]?.value ?? '[]') as string[]).includes(persona)
  const personaLabel = PERSONAS.find(p => p.id === persona)?.label ?? persona
  const saturday = bizOnly ? 'No' : routeDisputed ? 'Disputed' : 'Not verified'

  const lenses: { n: number; title: string; answer: string; body: ReactNode }[] = [
    { n: 1, title: 'What is actually inside', answer: factsFor(facts, 'underlying')[0] ? show(factsFor(facts, 'underlying')[0]) : factsFor(facts, 'legal_structure')[0] ? show(factsFor(facts, 'legal_structure')[0]) : 'Underlying assets not established yet',
      body: <dl>
        <FactRows facts={facts} field="underlying" label="Underlying assets" />
        <FactRows facts={facts} field="regulator" label="Regulator" />
        <FactRows facts={facts} field="chains" label="Chains" />
        <FactRows facts={facts} field="legal_structure" label="Legal structure" />
        <FactRows facts={facts} field="custodian" label="Custodian" />
        <FactRows facts={facts} field="administrator" label="Administrator" />
        <FactRows facts={facts} field="transfer_agent" label="Transfer agent" />
        <FactRows facts={facts} field="auditor" label="Auditor" />
      </dl> },
    { n: 2, title: 'Fees (the real cost)', answer: topFee !== null ? `${topFee}% per year${mult ? ` (${mult}× SGOV)` : ''}` : 'Fee not established',
      body: <dl>
        <FactRows facts={facts} field="fee_pct" label="Management fee" />
        <FactRows facts={facts} field="performance_fee_pct_of_yield" label="Performance fee" />
        <FactRows facts={facts} field="subscription_fee_pct" label="Mint fee" />
        <FactRows facts={facts} field="redemption_fee_pct" label="Redeem fee" />
        <FactRows facts={facts} field="fee_cap_note" label="Fee cap note" />
        <Row label="Gas and transaction costs"><span className="na">Varies by chain and day; no estimate shown.</span></Row>
        {topFee !== null && twinExp && <FeeDrag fee={topFee} twinFee={twinExp.value} gap={ym?.comparable ? ym.gap : null} />}
        {twinExp && <Row label="Traditional twin (SGOV)">{twinExp.value}% per year <Src url={twinExp.source_url} date={twinExp.as_of} />{mult && topFee !== null ? <> · this product costs {mult}× as much at {topFee}%</> : null}</Row>}
      </dl> },
    { n: 3, title: 'Real net yield', answer: ym ? (ym.gap !== null ? `${ym.net}% net vs SGOV ${ym.twin}% (${ym.gap > 0 ? '+' : ''}${ym.gap} pts)` : `${ym.net}% net; not comparable to SGOV ${ym.twin}% (different measure)`) : apyDl ? `Not comparable yet (${apyDl.value}% reported, convention unstated)` : 'Net yield not established',
      body: <dl>
        {ym ? <Row label={ym.comparable ? 'The math' : 'Comparison'}>{ym.line}</Row> : <Row label="The math"><span className="na">Not shown: a yield is ranked only when it is net of fees and uses the same convention as the twin.</span></Row>}
        {factsFor(facts, 'yield_7d').map((f, i) => <Row key={i} label="Reported yield">{show(f)} <Badge s={f.status} /> <Src url={f.source_url} date={f.retrieved_at} /></Row>)}
        {apyDl && <Row label="DefiLlama APY (TVL-weighted)">{apyDl.value}% <span className="na">convention not stated, not ranked</span> <Src url={apyDl.source_url} date={apyDl.fetched_at} /></Row>}
        {twin.filter(t => t.metric === 'sec_yield_30d_pct').map(t => <Row key={t.metric} label="SGOV 30-day SEC yield (net)">{t.value}% <Src url={t.source_url} date={t.as_of} /></Row>)}
        {tbill1 && <Row label="Treasury bill reference">{tbill1.value}% (1-month){tbill3 ? `, ${tbill3.value}% (3-month)` : ''} <span className="na">constant-maturity yields; a different measure, shown for context and not ranked</span> <Src url={tbill1.source_url} date={tbill1.as_of} /></Row>}
        <History id={id} metric="apy_defillama" label="DefiLlama APY history" fmt={n => n.toFixed(2) + '%'} />
      </dl> },
    { n: 4, title: 'Liquidity', answer: holders ? `${Math.round(holders.value).toLocaleString('en-US')} holders` : holdersEth ? `${Math.round(holdersEth.value).toLocaleString('en-US')} holders on Ethereum (other chains not counted)` : 'Holder count not fetched yet',
      body: <dl>
        {holdersEth && <Row label="Holders on Ethereum">{Math.round(holdersEth.value).toLocaleString('en-US')} <span className="na">lower bound for this chain only; {holdersEth.source.replace('blockscout-ethereum', 'Blockscout')}</span> <Src url={holdersEth.source_url} date={holdersEth.fetched_at} /></Row>}
        {holders ? <Row label="Holders">{Math.round(holders.value).toLocaleString('en-US')} <Src url={holders.source_url} date={holders.fetched_at} /></Row> : <Row label="Holders (all chains)"><span className="na">Not established yet</span></Row>}
        {aum ? <Row label="Size">{usd(aum.value)} <Src url={aum.source_url} date={aum.fetched_at} /></Row> : <Unknown label="Size" />}
        <History id={id} metric="aum_usd" label="Size history" fmt={usd} />
        {aum && holders && holders.value > 0 && <Row label="Average holding">{usd(aum.value / holders.value)}</Row>}
        <Unknown label="Daily transfer volume" /><Unknown label="Secondary market" /><Unknown label="Collateral use" />
        {verdict.flags.some(f => f.code === 'LOW_HOLDERS') && <Row label="Flag"><span className="warn">Liquidity is theoretical: very few holders.</span></Row>}
      </dl> },
    { n: 5, title: 'Redemption', answer: `Saturday night: ${saturday}`,
      body: <dl>
        <FactRows facts={facts} field="min_in_usd" label="Minimum to enter" />
        <FactRows facts={facts} field="min_out_usd" label="Minimum to redeem" />
        <Row label="Does it work on a Saturday night?"><strong>{saturday}</strong></Row>
        <FactRows facts={facts} field="redemption_route" label="Redemption route" />
        <FactRows facts={facts} field="redemption_business_days_only" label="Business days only" />
        <FactRows facts={facts} field="settlement_speed" label="Cash back in" />
        <FactRows facts={facts} field="redemption_cutoff" label="Order cutoff" />
        <FactRows facts={facts} field="redemption_limit" label="Limits and lockups" />
      </dl> },
    { n: 6, title: 'Who can even buy it', answer: factsFor(facts, 'eligibility')[0] ? show(factsFor(facts, 'eligibility')[0]).replace(/_/g, ' ') : 'Eligibility not established',
      body: <dl>
        <FactRows facts={facts} field="eligibility" label="Eligible buyers" />
        <Unknown label="KYC requirements" />
      </dl> },
  ]

  return (
    <div className="xray">
      <nav className="nav-links"><a href={hashFor(null, persona, null, extras)}>← All products</a><CopyLink /><PrintButton /></nav>
      <header>
        <h1 style={{ viewTransitionName: `sym-${product.id}` }}>{product.symbols.join(' / ')}</h1>
        <p className="sub">{product.name} · {product.issuer}</p>
        <div className="scan">
          <div><span className="k">Reported yield</span>{ym ? `${ym.net}% (net)` : apyDl ? `${apyDl.value}% (DefiLlama)` : 'not established'}</div>
          <div><span className="k">Fee</span>{topFee !== null ? `${topFee}% per year` : 'not established'}</div>
          <div><span className="k">Minimum to enter</span>{minIn ? show(minIn) : 'not established'}</div>
        </div>
      </header>

      <PersonaNav persona={persona} make={p => hashFor(id, p, lens, extras)} />
      <Controls persona={persona} id={id} extras={extras} institution={INSTITUTION.includes(persona)} />
      <div className={`banner ${eligible ? 'ok' : 'no'}`}>
        {eligible ? `You can buy this as a ${personaLabel}.` : `You cannot buy this as a ${personaLabel}.`}
      </div>

      <section className={`hero ${verdict.outcome}`}>
        <h2 className="verdict-line"><span className={`stamp xl ${verdict.outcome}`}><SplitFlap text={OUTCOME_LABEL[verdict.outcome]} /></span> <span className="for">for a {personaLabel}</span></h2>
        <RuleLine rule={verdict.reasons[0]?.rule} outcome={verdict.outcome} />
        <ul className="reasons">{verdict.reasons.map((r, i) => <li key={i}><span className="ruleno">{ruleNo(r.rule)}</span> {r.text}</li>)}</ul>
        <p className="plain">{plainLine(verdict, d.input.eligibility, { personaLabel, institution: INSTITUTION.includes(persona), needsCollateral: extras.collateral })}</p>
        {verdict.flags.length > 0 && <ul className="flags">{verdict.flags.map(f => <li key={f.code}>{f.text}</li>)}</ul>}
        <details className="how rules">
          <summary>Which rules decided this</summary>
          <ul>{verdict.reasons.map((r, i) => { const info = RULE_INFO[r.rule]; return info ? <li key={i}><strong>{ruleNo(r.rule)}</strong> checks: {info.checks} <span className="na">What would change it: {info.changes}</span> <span className="inputs">Inputs: {plainInputs(r.inputs)}</span></li> : null })}</ul>
          <p className="na">Rule set version {verdict.ruleVersion}. The same inputs always give the same verdict.</p>
        </details>
        <details className="how">
          <summary>How we know</summary>
          <table className="prov"><thead><tr><th>Input</th><th>Value</th><th>Source</th></tr></thead><tbody>
            {provenance(facts, metrics).map((r, i) => (
              <tr key={i}><td>{r.input}</td><td>{r.value} {r.status !== 'metric' && r.status !== 'missing' ? <StatusMark s={r.status} /> : null}</td>
                <td>{r.source_url && r.date ? <Src url={r.source_url} date={r.date} /> : <span className="na">no source yet</span>}</td></tr>))}
          </tbody></table>
          <p className="meta">Your inputs: amount {extras.budget ? usd(extras.budget) : 'not given'}; collateral need {extras.collateral ? 'yes' : 'not stated'}.</p>
        </details>
        <p className="meta">Rules v{verdict.ruleVersion}. Same inputs always give the same verdict.{oldest ? <> Oldest input checked {oldest}.</> : null} <a href="#/methodology">How this works</a></p>
      </section>

      {lenses.map(l => (
        <details key={l.n} className="lens" open={lens === l.n}
          onToggle={e => { if ((e.currentTarget as HTMLDetailsElement).open) history.replaceState(null, '', hashFor(id, persona, l.n)) }}>
          <summary><span className="n">Lens {l.n}</span> <strong>{l.title}</strong> <span className="ans">{l.answer}</span></summary>
          {l.body}
        </details>
      ))}
      {browserReviews && !replay && <MarketChange key={id} fund={id} />}

      <footer>
        {d.unconfirmed.length > 0 && <p>Unconfirmed or disputed inputs for this product: {d.unconfirmed.map(fieldLabel).join(', ')}.</p>}
        Educational tool. Not investment advice. Yields move with rates; nothing here is guaranteed.
      </footer>
    </div>
  )
}
