import { useEffect, useState, type ReactNode } from 'react'
import { OUTCOME_LABEL, PERSONAS, apiQuery, hashFor, usd, viewHash, type Extras, type Persona, type ProductDto, type VerdictDto } from './api'
import { INSTITUTION, FLAG_LABEL, factsFor, fieldLabel, host, parseVal, plainValue, show, type Fact, type Metric, type TwinRow } from './xray'
import { Controls, CopyLink, PersonaNav } from './Shell'
import { StatusMark, StatusLegend } from './Status'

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
      <StatusMark s={f.status} />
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

export function Compare({ persona, extras }: { persona: Persona; extras: Extras }) {
  const [d, setD] = useState<CompareData | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const q = apiQuery(persona, extras)
  useEffect(() => {
    setD(null); setErr(null)
    fetch(`/api/compare?${q}`).then(r => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`)))).then(setD).catch(e => setErr(String(e.message ?? e)))
  }, [q])
  const t = (m: string) => d?.twin.find(r => r.metric === m)
  const personaLabel = PERSONAS.find(p => p.id === persona)!.label

  const rows: { label: string; cells: ReactNode[]; twin: ReactNode }[] = d ? [
    { label: `Verdict for ${personaLabel}`, twin: <span className="muted">Baseline</span>,
      cells: d.items.map(i => <><span className={`pill ${i.verdict.outcome}`}>{OUTCOME_LABEL[i.verdict.outcome]}</span>
        {i.verdict.flags.length > 0 && <div className="muted">{i.verdict.flags.map(f => FLAG_LABEL[f.code] ?? f.code).join(', ')}</div>}</>) },
    { label: 'Who can buy', twin: <span className="muted">Anyone with a brokerage account</span>, cells: d.items.map(i => factCell(i.facts, 'eligibility')) },
    { label: 'Fee', cells: d.items.map(i => factCell(i.facts, 'fee_pct')),
      twin: t('expense_ratio_pct') ? <div>{t('expense_ratio_pct')!.value}%<br /><Src url={t('expense_ratio_pct')!.source_url} date={t('expense_ratio_pct')!.as_of} /></div> : <NA /> },
    { label: 'Minimum to buy', twin: <span className="muted">One share</span>, cells: d.items.map(i => factCell(i.facts, 'min_in_usd')) },
    { label: 'Minimum to sell', twin: <span className="muted">One share</span>, cells: d.items.map(i => factCell(i.facts, 'min_out_usd')) },
    { label: 'How you redeem', twin: <span className="muted">Sell on an exchange in market hours</span>, cells: d.items.map(i => factCell(i.facts, 'redemption_route')) },
    { label: 'Cash back in', twin: <span className="muted">Standard exchange settlement</span>, cells: d.items.map(i => factCell(i.facts, 'settlement_speed')) },
    { label: 'Order cutoff', twin: <span className="muted">Exchange trading hours</span>, cells: d.items.map(i => factCell(i.facts, 'redemption_cutoff')) },
    { label: 'Limits and lockups', twin: <span className="muted">None beyond market liquidity</span>, cells: d.items.map(i => factCell(i.facts, 'redemption_limit')) },
    { label: 'Yield', cells: d.items.map(i => yieldCell(i.facts)),
      twin: t('sec_yield_30d_pct') ? <div>{t('sec_yield_30d_pct')!.value}% <span className="muted">(net, 30-day SEC)</span><br /><Src url={t('sec_yield_30d_pct')!.source_url} date={t('sec_yield_30d_pct')!.as_of} /></div> : <NA /> },
    { label: 'Size', twin: <span className="muted">—</span>, cells: d.items.map(i => metricCell(i.metrics, 'aum_usd', usd)) },
    { label: 'Holders on Ethereum', twin: <span className="muted">—</span>, cells: d.items.map(i => metricCell(i.metrics, 'holders_ethereum', n => n.toLocaleString('en-US'), '(one chain only)')) },
  ] : []

  return (
    <>
      <nav className="nav-links"><a href={hashFor(null, persona, null, extras)}>← All products</a><CopyLink /></nav>
      <h1>Compare</h1>
      <p className="sub">Every cell shows its source and date. A blank means we have not established it yet, not that it is zero.</p>
      <StatusLegend />
      <PersonaNav persona={persona} make={p => viewHash('compare', p, extras)} />
      <Controls persona={persona} id={null} extras={extras} institution={INSTITUTION.includes(persona)} />
      {err && <p className="err" role="alert">Could not load ({err}).</p>}
      {!d && !err && <p className="muted">Loading…</p>}
      {d && (
        <>
          <div className="tablewrap cmp-table">
            <table className="cmp">
              <caption className="sr">Six tokenized Treasury products compared with SGOV</caption>
              <thead><tr><th scope="col"></th>
                {d.items.map(i => <th scope="col" key={i.product.id}><a href={hashFor(i.product.id, persona, null, extras)}>{i.product.symbols[0]}</a></th>)}
                <th scope="col">SGOV (the plain ETF)</th></tr></thead>
              <tbody>
                {rows.map(r => <tr key={r.label}><th scope="row">{r.label}</th>{r.cells.map((c, i) => <td key={i}>{c}</td>)}<td>{r.twin}</td></tr>)}
              </tbody>
            </table>
          </div>
          <div className="cmp-cards">
            {d.items.map((it, i) => (
              <article key={it.product.id} className="card">
                <h2><a href={hashFor(it.product.id, persona, null, extras)}>{it.product.symbols.join(' / ')}</a></h2>
                <dl>{rows.map(r => <div className="row" key={r.label}><dt>{r.label}</dt><dd>{r.cells[i]}</dd></div>)}</dl>
              </article>
            ))}
            <article className="card"><h2>SGOV (the plain ETF)</h2>
              <dl>{rows.map(r => <div className="row" key={r.label}><dt>{r.label}</dt><dd>{r.twin}</dd></div>)}</dl></article>
          </div>
        </>
      )}
      <p className="muted">Yields use different conventions, so they are shown but not ranked against each other. Size and holder counts come from the daily 06:00 ET refresh.</p>
      <footer>Educational tool. Not investment advice. Yields move with rates; nothing here is guaranteed.</footer>
    </>
  )
}

interface Change { product_id: string; field: string; old_value: string | null; new_value: string | null; source_url: string | null; changed_at: string }
const disp = (v: string | null, field = '') => { if (v === null) return '—'; const x = parseVal(v); return field.endsWith('_usd') && typeof x === 'number' ? '$' + x.toLocaleString('en-US') : field.endsWith('_pct') && typeof x === 'number' ? `${x}%` : plainValue(x) }

export function Changes({ persona }: { persona: Persona }) {
  const [rows, setRows] = useState<Change[] | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => { fetch('/api/changes').then(r => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`)))).then(setRows).catch(e => setErr(String(e.message ?? e))) }, [])
  return (
    <>
      <p><a href={hashFor(null, persona)}>← All products</a></p>
      <h1>What changed</h1>
      <p className="sub">Every time a recorded fact is replaced by a newer one, it is logged here with the new source. <a href="/api/changes.rss">RSS feed</a> (no account needed).</p>
      {err && <p className="err">Could not load ({err}).</p>}
      {!rows && !err && <p className="muted">Loading…</p>}
      {rows && rows.length === 0 && <p className="muted">No changes recorded yet.</p>}
      <ul className="feed">
        {rows?.map((c, i) => (
          <li key={i}><strong>{c.product_id.toUpperCase()}</strong> · {fieldLabel(c.field)}: <span className="muted">{disp(c.old_value, c.field)}</span> → {disp(c.new_value, c.field)}
            <br /><span className="src">{c.source_url ? <a href={c.source_url} target="_blank" rel="noreferrer">{host(c.source_url)}</a> : 'no source'} · {c.changed_at.slice(0, 10)}</span></li>
        ))}
      </ul>
      <footer>Educational tool. Not investment advice. Yields move with rates; nothing here is guaranteed.</footer>
    </>
  )
}
