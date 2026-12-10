import { useRef, useState, type ReactNode } from 'react'
import { useGraph } from './GraphView'
import { easeOut, seg, useProgress, clamp } from './Ride'
import { prefersReducedMotion } from './motionMath'
import { WHO, feeDrag, money, pickFact, type Anatomy as A, type Prov, type Tri } from './network'
import { host } from './xray'

const FUNDS = ['buidl', 'benji', 'ousg', 'usdy', 'usyc', 'ustb']
const STAGES = [
  { id: 'wallet', title: 'Your wallet', sub: 'where the token lives' },
  { id: 'gate', title: 'The gate', sub: 'who may buy' },
  { id: 'fund', title: 'The fund', sub: 'what it is and what it costs' },
  { id: 'vault', title: 'The vault', sub: 'who holds the assets' },
  { id: 'inside', title: 'What is inside', sub: 'where the dollar ends up' },
  { id: 'exit', title: 'The exit', sub: 'getting your money out' },
]
const REDEEM_LABEL: Record<string, string> = {
  redemption_route: 'Route', redemption_route_standard: 'Standard route', redemption_cutoff: 'Cut-off', redemption_limit: 'Limit', settlement_speed: 'Payout', redeem_24x7: 'Open 24/7', redemption_business_days_only: 'Business days only', circle_usdc_offramp: 'USDC off-ramp',
}

const asText = (v: unknown) => (typeof v === 'boolean' ? (v ? 'Yes' : 'No') : typeof v === 'string' ? v : JSON.stringify(v))

function Mark({ status }: { status: string }) { return status === 'confirmed' ? null : <span className={`badge ${status}`}>{status}</span> }
function Src({ url, date }: { url?: string | null; date?: string | null }) { return url ? <span className="src"><a href={url} target="_blank" rel="noreferrer">{host(url)}</a>{date ? `, ${date.slice(0, 10)}` : ''}</span> : null }
function Row({ k, children, status = 'confirmed', url, date }: { k: string; children: ReactNode; status?: string; url?: string | null; date?: string | null }) {
  return <div className="arow"><dt>{k}</dt><dd>{children}<Mark status={status} /><Src url={url} date={date} /></dd></div>
}
/** A gap drawn as fog. The graph does not guess, so the page shows that nothing is on record. */
function Fog({ k, why }: { k: string; why: string }) { return <div className="arow fog"><dt>{k}</dt><dd><span className="fogbar" aria-hidden="true" /> <em>Not on record.</em> {why}</dd></div> }

function Provs({ k, list, none }: { k: string; list: Prov[]; none: string }) {
  if (!list.length) return <Fog k={k} why={none} />
  return <>{list.map((p, i) => <Row key={i} k={i ? '' : k} status={p.status} url={p.source} date={p.asOf}>{p.name}</Row>)}</>
}

function Stage({ i, a, lp }: { i: number; a: A; lp: number }) {
  const [amount, setAmount] = useState(10000)
  const e = easeOut(lp)
  if (i === 0) return (
    <dl>
      {a.chains.length ? <Row k="Chains" status={a.chains.every(c => c.status === 'confirmed') ? 'confirmed' : 'unconfirmed'} url={a.chains[0].source} date={a.chains[0].asOf}>
        <span className="pills">{a.chains.map((c, n) => <span key={c.name} className="pill-s" style={{ opacity: e, transform: `translateY(${(1 - clamp(e * 2 - n * 0.12)) * 12}px)` }}>{c.name}</span>)}</span></Row>
        : <Fog k="Chains" why="No chain list in the sources." />}
      <Row k="Size" url={a.aumSource} date={a.aumAsOf}>{a.aum ? `${money(a.aum)} in tokens` : 'Not in the snapshot'}{a.apy ? `, displayed APY ${a.apy.v}%` : ''}</Row>
    </dl>
  )
  if (i === 1) {
    const minIn = pickFact(a.facts, 'fact_min_in_usd')
    return (
      <dl>
        {a.eligibility.length ? a.eligibility.map((x, n) => <Row key={x.who} k={n ? '' : 'May buy'} status={x.status} url={x.source} date={x.asOf}>{WHO[x.who] ?? x.who}</Row>) : <Fog k="May buy" why="No eligibility rule recorded." />}
        {minIn ? <Row k="Minimum to start" status={minIn.status} url={minIn.source} date={minIn.asOf}>{`$${Number(minIn.value).toLocaleString('en-US')}`}</Row> : <Fog k="Minimum to start" why="Not stated in the sources." />}
        <Provs k="Transfer agent" list={a.agent} none="No transfer agent recorded." />
      </dl>
    )
  }
  if (i === 2) {
    const drag = feeDrag(a.fees, amount)
    return (
      <>
        <dl>
          <Row k="Structure">{a.legal ?? 'Not recorded'}</Row>
          <Row k="Run by">{a.issuer ?? 'Not recorded'}</Row>
          {a.fees.filter(f => f.kind !== 'fee_pct').map((f, n) => <Row key={n} k={n ? '' : 'One-off fees'} status={f.status} url={f.source} date={f.asOf}>{`${f.kind.replaceAll('_', ' ').replace(' pct', '')}: ${f.ratePct}%${f.scope ? ` (${f.scope})` : ''}`}</Row>)}
        </dl>
        <div className="calc">
          <label>If you hold <input inputMode="numeric" value={amount} aria-label="Amount in dollars" onChange={ev => setAmount(Math.max(0, Number(ev.target.value.replace(/[^0-9]/g, '')) || 0))} /> dollars, the yearly fee is:</label>
          {drag.length ? <ul>{drag.map((d, n) => <li key={n}><strong>${d.usdPerYear.toLocaleString('en-US')}</strong> <span className="muted">at {d.ratePct}%{d.scope ? `, ${d.scope.slice(0, 70)}` : ''}</span><Mark status={d.status} /></li>)}</ul> : <p className="muted">No ongoing fee on record for this fund. That is not the same as no cost.</p>}
        </div>
      </>
    )
  }
  if (i === 3) return (
    <dl>
      <Provs k="Custodian" list={a.custodian} none="The sources do not name who holds the assets." />
      <Provs k="Administrator" list={a.administrator} none="No administrator recorded." />
      <Provs k="Auditor" list={a.auditor} none="No auditor recorded." />
    </dl>
  )
  if (i === 4) {
    if (a.holdings.length) return (
      <>
        <ul className="fan">{a.holdings.map((h, n) => (
          <li key={h.obligor}><span className="fan-n">{h.obligor}</span>
            <span className="fan-bar"><i style={{ width: `${h.share_pct * clamp(e * 1.4 - n * 0.06)}%` }} /></span>
            <span className="fan-v">{money(h.usd)} <b>{h.share_pct}%</b></span></li>
        ))}</ul>
        <p className="muted small">Whole fund, {a.holdingsAsOf}, total {money(a.holdingsTotal ?? 0)}; average maturity {a.wam} days. Not only the tokenized share class. Rows were extracted from the issuer's file with an AI-assisted fetch and are unaudited. <Src url={a.holdings[0].source} date={a.holdingsAsOf} /></p>
      </>
    )
    if (a.underlying) return <><dl><Row k="Described as" url={undefined}>{a.underlying}</Row></dl><p className="muted small">The issuer describes it in words. No position-by-position list is on record, so no shares are shown.</p></>
    return (
      <>
        <ul className="fan foggy" aria-hidden="true">{[78, 52, 36, 22].map((w, n) => <li key={n}><span className="fan-n">?</span><span className="fan-bar"><i style={{ width: `${w * e}%` }} /></span><span className="fan-v">?</span></li>)}</ul>
        <p className="strong">Not on record. This fund does not publish positions I could source, so the graph will not guess what is inside.</p>
      </>
    )
  }
  const r = a.redemption
  const keys = Object.keys(REDEEM_LABEL).filter(k => r[k])
  return keys.length ? <dl>{keys.map(k => <Row key={k} k={REDEEM_LABEL[k]} status={r[k].status} url={r[k].source} date={r[k].asOf}>{asText((r[k] as Tri).value)}</Row>)}</dl> : <p className="strong">No redemption terms on record.</p>
}

const ALL_WHO = ['us_retail', 'us_accredited', 'us_qualified_purchaser', 'non_us_individual', 'non_us_institution']
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

/** One picture per stage, drawn only from this fund's recorded data. Gaps render as fog, never as a guess. */
function Figure({ i, a, fund, all, lp, p }: { i: number; a: A; fund: string; all: Record<string, A>; lp: number; p: number }) {
  const e = easeOut(lp)
  if (i === 0) {
    const n = a.chains.length, R = 92
    return (
      <svg viewBox="-130 -130 260 260" role="img" aria-label={`${fund.toUpperCase()} is issued on ${n} chains`}>
        <circle r={R} fill="none" stroke="var(--line)" strokeDasharray="3 6" />
        <g style={{ transform: `rotate(${p * 200}deg)` }}>
          {a.chains.map((c, k) => { const t = (k / Math.max(1, n)) * Math.PI * 2; return <g key={c.name} opacity={e}><circle cx={Math.cos(t) * R} cy={Math.sin(t) * R} r="7" fill={c.status === 'confirmed' ? 'var(--accent)' : 'none'} stroke="var(--accent)" strokeDasharray={c.status === 'confirmed' ? undefined : '3 3'} /></g> })}
        </g>
        <circle r="30" fill="var(--text)" /><text textAnchor="middle" y="6" fontFamily="var(--sign)" fontSize="20" fontWeight="700" fill="var(--ink)">YOU</text>
        {!n && <text textAnchor="middle" y="70" fontSize="12" fill="var(--muted)">no chains on record</text>}
      </svg>
    )
  }
  if (i === 1) return (
    <ul className="gates2" aria-label="Which kinds of investor each gate admits">{ALL_WHO.map((w, k) => { const r = a.eligibility.find(x => x.who === w); return (
      <li key={w} className={r ? 'open' : ''} style={{ transitionDelay: `${k * 70}ms` }}><span className="bar" style={{ transform: r ? `rotate(${-70 * e}deg)` : undefined }} /><small>{WHO[w].replace(' investors', '').replace('US ', 'US ')}</small></li>) })}</ul>
  )
  if (i === 2) {
    const items = Object.entries(all).filter(([, x]) => x.aum).sort((x, y) => (y[1].aum ?? 0) - (x[1].aum ?? 0)); const tot = items.reduce((t, [, x]) => t + (x.aum ?? 0), 0)
    let acc = 0
    return (
      <svg viewBox="-130 -130 260 260" role="img" aria-label="Size of each fund as a share of the five funds with a size on record">
        {items.map(([id, x]) => { const f = (x.aum ?? 0) / tot, a0 = acc * Math.PI * 2 - Math.PI / 2, a1 = (acc + f * e) * Math.PI * 2 - Math.PI / 2; acc += f; const R = 100, big = f * e > 0.5 ? 1 : 0
          return <path key={id} d={`M${Math.cos(a0) * R} ${Math.sin(a0) * R} A${R} ${R} 0 ${big} 1 ${Math.cos(a1) * R} ${Math.sin(a1) * R}`} fill="none" stroke={id === fund ? 'var(--accent)' : 'var(--line)'} strokeWidth={id === fund ? 22 : 14} /> })}
        <text textAnchor="middle" y="-2" fontFamily="var(--sign)" fontSize="34" fontWeight="700" fill="var(--text)">{a.aum ? `${Math.round((100 * a.aum) / tot)}%` : '?'}</text>
        <text textAnchor="middle" y="18" fontSize="11" fill="var(--muted)">{a.aum ? 'of the size on record' : 'no size on record'}</text>
      </svg>
    )
  }
  if (i === 3) {
    const doors: [string, Prov[]][] = [['Custodian', a.custodian], ['Administrator', a.administrator], ['Auditor', a.auditor]]
    return <ul className="doors" aria-label="Vault doors">{doors.map(([k, l]) => { const st = !l.length ? 'none' : l.every(x => x.status === 'confirmed') ? 'ok' : 'maybe'; return <li key={k} className={st} style={{ ['--open' as string]: st === 'ok' ? e : st === 'maybe' ? e * 0.5 : 0 }}><span className="door" /><small>{k}<br />{st === 'ok' ? 'confirmed' : st === 'maybe' ? 'unconfirmed' : 'not on record'}</small></li> })}</ul>
  }
  if (i === 5) {
    const w = a.redemption
    const h24 = w.redeem_24x7?.value === true, biz = w.redemption_business_days_only?.value === true, known = h24 || biz
    return <ol className="week" aria-label="Which days redemptions are open">{DAYS.map((d, k) => { const open = h24 || (biz && k < 5); return <li key={d} className={!known ? 'fogday' : open ? 'open' : 'shut'} style={{ transitionDelay: `${k * 60}ms`, transform: `scaleY(${known ? (open ? 0.35 + e * 0.65 : 0.25) : 0.5})` }}><small>{d}</small></li> })}</ol>
  }
  return null
}

function Anat({ fund, a, all }: { fund: string; a: A; all: Record<string, A> }) {
  const ref = useRef<HTMLElement>(null)
  const p = useProgress(ref)
  const still = prefersReducedMotion()
  const idx = still ? -1 : Math.min(5, Math.floor(p * 6))
  const lp = still ? 1 : seg(p * 6 - idx, 0, 0.7)
  const token = clamp((p * 6 - 0.5) / 5)
  const stages = still ? STAGES.map((_, i) => i) : [idx]
  return (
    <section ref={ref} className={`anat ${still ? 'flat' : ''}`} style={still ? undefined : { height: '640vh' }} aria-label={`Anatomy of ${fund.toUpperCase()}`}>
      <div className="anat-stage">
        {!still && (
          <div className="anat-rail" aria-hidden="true">
            <div className="anat-line"><i style={{ width: `${token * 100}%` }} /></div>
            {STAGES.map((s, i) => <span key={s.id} className={`st ${i < idx ? 'done' : i === idx ? 'now' : ''}`} style={{ left: `${(i / 5) * 100}%` }}><b>{i + 1}</b><small>{s.title}</small></span>)}
            <span className="dollar" style={{ left: `${token * 100}%` }}>$</span>
          </div>
        )}
        {stages.map(i => (
          <article key={STAGES[i].id} className="anat-card" style={still ? undefined : { opacity: 0.2 + 0.8 * easeOut(seg(lp, 0, 0.5)), transform: `translateY(${(1 - easeOut(seg(lp, 0, 0.5))) * 24}px)` }}>
            <p className="anat-k">{String(i + 1).padStart(2, '0')} · {STAGES[i].sub}</p>
            <h2>{STAGES[i].title}</h2>
            <div className="anat-body"><div><Stage i={i} a={a} lp={lp} /></div><div className="anat-fig" aria-hidden={i === 4 ? true : undefined}><Figure i={i} a={a} fund={fund} all={all} lp={lp} p={p} /></div></div>
          </article>
        ))}
      </div>
    </section>
  )
}

export function Anatomy() {
  const g = useGraph()
  const fund = new URLSearchParams(location.hash.split('?')[1] ?? '').get('fund') ?? 'buidl'
  const a = g?.anatomy?.[fund]
  const sources = a ? [...new Map([a.aumSource, ...a.chains.map(x => x.source), ...a.custodian.map(x => x.source), ...a.auditor.map(x => x.source), ...a.eligibility.map(x => x.source), ...a.fees.map(x => x.source), ...Object.values(a.redemption).map(x => x.source), ...a.holdings.map(x => x.source)].filter((u): u is string => !!u).map(u => [u, u])).keys()] : []
  return (
    <div className="anatomy">
      <header>
        <p className="anat-k">Anatomy</p>
        <h1>{fund.toUpperCase()}</h1>
        <p className="sub">{a ? a.name : 'Loading…'}. Follow one dollar from your wallet to what the fund really holds, and back out. Where the sources are silent, the page shows fog, not a guess.</p>
        <nav className="personas" aria-label="Pick a fund">{FUNDS.map(f => <a key={f} href={`#/anatomy?fund=${f}`} aria-current={f === fund ? 'page' : undefined}>{f.toUpperCase()}</a>)}</nav>
      </header>
      {!g && <p className="muted">Loading…</p>}
      {g && !a && <p className="err">No anatomy for “{fund}”.</p>}
      {a && g?.anatomy && <Anat key={fund} fund={fund} a={a} all={g.anatomy} />}
      {a && (
        <footer className="anat-src"><h2>Sources</h2><ul>{sources.map(u => <li key={u}><a href={u} target="_blank" rel="noreferrer">{host(u)}</a> <span className="muted">{u.length > 80 ? `${u.slice(0, 80)}…` : u}</span></li>)}</ul>
          <p className="muted small">Educational, not investment advice. Every line above is a fact from the Relate graph with its date; unconfirmed ones are marked.</p></footer>
      )}
    </div>
  )
}
