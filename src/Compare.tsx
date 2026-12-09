import { useEffect, useState, type ReactNode } from 'react'
import { OUTCOME_LABEL, PERSONAS, hashFor, usd, type Persona, type ProductDto, type VerdictDto } from './api'
import { factsFor, host, parseVal, show, type Fact, type Metric, type TwinRow } from './xray'

interface CompareData { twin: (TwinRow)[]; items: { product: ProductDto; verdict: VerdictDto; facts: Fact[]; metrics: Metric[] }[] }

const Src = ({ url, date }: { url: string; date: string }) => (
  <span className="src"><a href={url} target="_blank" rel="noreferrer">{host(url)}</a> · {date.slice(0, 10)}</span>
)
const NA = () => <span className="na">Not established yet</span>

function factCell(facts: Fact[], field: string): ReactNode {
  const fs = factsFor(facts, field)
  if (!fs.length) return <NA />
  return fs.map((f, i) => (
    <div key={i}>{f.scope ? <span className="muted">{f.scope}: </span> : null}{show(f)}
      {f.status !== 'confirmed' && <span className={`badge ${f.status}`}>{f.status}</span>}
      <br /><Src url={f.source_url} date={f.retrieved_at} /></div>
  ))
}
function yieldCell(facts: Fact[]): ReactNode {
  const f = factsFor(facts, 'yield_7d')[0]
  if (!f) return <NA />
  const p = parseVal(f.value) as { value?: number; convention?: string; isNet?: boolean | null }
  if (typeof p?.value !== 'number') return <NA />
  return <div>{p.value}% <span className="muted">({p.isNet ? 'net' : 'net status unknown'}, {String(p.convention).replace(/_/g, ' ')})</span><br /><Src url={f.source_url} date={f.retrieved_at} /></div>
}
function metricCell(ms: Metric[], name: string, fmt: (n: number) => string, note?: string): ReactNode {
  const m = ms.find(x => x.metric === name)
  if (!m) return <NA />
  return <div>{fmt(m.value)}{note ? <span className="muted"> {note}</span> : null}<br /><Src url={m.source_url} date={m.fetched_at} /></div>
}

export function Compare({ persona }: { persona: Persona }) {
  const [d, setD] = useState<CompareData | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => {
    setD(null); setErr(null)
    fetch(`/api/compare?persona=${persona}`).then(r => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`)))).then(setD).catch(e => setErr(String(e.message ?? e)))
  }, [persona])
  const t = (m: string) => d?.twin.find(r => r.metric === m)

  return (
    <>
      <p><a href={hashFor(null, persona)}>← All products</a></p>
      <h1>Compare</h1>
      <p className="sub">Every cell shows its source and date. A blank means we have not established it yet, not that it is zero.</p>
      <div className="personas">
        {PERSONAS.map(p => <a key={p.id} href={`#/compare?persona=${p.id}`} aria-selected={p.id === persona}>{p.label}</a>)}
      </div>
      {err && <p className="err">Could not load ({err}).</p>}
      {!d && !err && <p className="muted">Loading…</p>}
      {d && (
        <div className="tablewrap">
          <table className="cmp">
            <thead><tr><th></th>
              {d.items.map(i => <th key={i.product.id}><a href={hashFor(i.product.id, persona)}>{i.product.symbols[0]}</a></th>)}
              <th>SGOV (the plain ETF)</th></tr></thead>
            <tbody>
              <tr><th>Verdict for {PERSONAS.find(p => p.id === persona)!.label}</th>
                {d.items.map(i => <td key={i.product.id}><span className={`pill ${i.verdict.outcome}`}>{OUTCOME_LABEL[i.verdict.outcome]}</span>
                  {i.verdict.flags.length > 0 && <div className="muted">{i.verdict.flags.map(f => f.code).join(', ')}</div>}</td>)}
                <td className="muted">Baseline</td></tr>
              <tr><th>Who can buy</th>{d.items.map(i => <td key={i.product.id}>{factCell(i.facts, 'eligibility')}</td>)}<td className="muted">Anyone with a brokerage account</td></tr>
              <tr><th>Fee</th>{d.items.map(i => <td key={i.product.id}>{factCell(i.facts, 'fee_pct')}</td>)}
                <td>{t('expense_ratio_pct') ? <div>{t('expense_ratio_pct')!.value}%<br /><Src url={t('expense_ratio_pct')!.source_url} date={t('expense_ratio_pct')!.as_of} /></div> : <NA />}</td></tr>
              <tr><th>Minimum to buy</th>{d.items.map(i => <td key={i.product.id}>{factCell(i.facts, 'min_in_usd')}</td>)}<td className="muted">One share</td></tr>
              <tr><th>Minimum to sell</th>{d.items.map(i => <td key={i.product.id}>{factCell(i.facts, 'min_out_usd')}</td>)}<td className="muted">One share</td></tr>
              <tr><th>How you redeem</th>{d.items.map(i => <td key={i.product.id}>{factCell(i.facts, 'redemption_route')}</td>)}<td className="muted">Sell on an exchange in market hours</td></tr>
              <tr><th>Yield</th>{d.items.map(i => <td key={i.product.id}>{yieldCell(i.facts)}</td>)}
                <td>{t('sec_yield_30d_pct') ? <div>{t('sec_yield_30d_pct')!.value}% <span className="muted">(net, 30-day SEC)</span><br /><Src url={t('sec_yield_30d_pct')!.source_url} date={t('sec_yield_30d_pct')!.as_of} /></div> : <NA />}</td></tr>
              <tr><th>Size</th>{d.items.map(i => <td key={i.product.id}>{metricCell(i.metrics, 'aum_usd', usd)}</td>)}<td className="muted">—</td></tr>
              <tr><th>Holders on Ethereum</th>{d.items.map(i => <td key={i.product.id}>{metricCell(i.metrics, 'holders_ethereum', n => n.toLocaleString('en-US'), '(one chain only)')}</td>)}<td className="muted">—</td></tr>
            </tbody>
          </table>
        </div>
      )}
      <p className="muted">Yields use different conventions, so they are shown but not ranked against each other. Size and holder counts appear after the daily 06:00 ET refresh.</p>
      <footer>Educational tool. Not investment advice. Yields move with rates; nothing here is guaranteed.</footer>
    </>
  )
}

interface Change { product_id: string; field: string; old_value: string | null; new_value: string | null; source_url: string | null; changed_at: string }
const disp = (v: string | null) => (v === null ? '—' : String(parseVal(v) === null ? 'Not established' : JSON.stringify(parseVal(v))).replace(/^"|"$/g, ''))

export function Changes({ persona }: { persona: Persona }) {
  const [rows, setRows] = useState<Change[] | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => { fetch('/api/changes').then(r => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`)))).then(setRows).catch(e => setErr(String(e.message ?? e))) }, [])
  return (
    <>
      <p><a href={hashFor(null, persona)}>← All products</a></p>
      <h1>What changed</h1>
      <p className="sub">Every time a recorded fact is replaced by a newer one, it is logged here with the new source.</p>
      {err && <p className="err">Could not load ({err}).</p>}
      {!rows && !err && <p className="muted">Loading…</p>}
      {rows && rows.length === 0 && <p className="muted">No changes recorded yet.</p>}
      <ul className="feed">
        {rows?.map((c, i) => (
          <li key={i}><strong>{c.product_id.toUpperCase()}</strong> · {c.field.replace(/_/g, ' ')}: <span className="muted">{disp(c.old_value)}</span> → {disp(c.new_value)}
            <br /><span className="src">{c.source_url ? <a href={c.source_url} target="_blank" rel="noreferrer">{host(c.source_url)}</a> : 'no source'} · {c.changed_at.slice(0, 10)}</span></li>
        ))}
      </ul>
      <footer>Educational tool. Not investment advice. Yields move with rates; nothing here is guaranteed.</footer>
    </>
  )
}
