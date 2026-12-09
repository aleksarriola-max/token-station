import { useEffect, useState } from 'react'
import './App.css'

type Persona = 'us_retail' | 'us_accredited' | 'us_qualified_purchaser' | 'non_us_individual' | 'non_us_institution'
const PERSONAS: { id: Persona; label: string }[] = [
  { id: 'us_retail', label: 'US individual' },
  { id: 'us_accredited', label: 'US accredited' },
  { id: 'us_qualified_purchaser', label: 'US qualified purchaser' },
  { id: 'non_us_individual', label: 'Non-US individual' },
  { id: 'non_us_institution', label: 'Non-US institution' },
]
interface Item {
  product: { id: string; name: string; issuer: string; symbols: string[] }
  verdict: { outcome: 'YES' | 'NO' | 'NO_CLEAR_EDGE' | 'CANNOT_BUY'; headline: string; ruleVersion: string
    reasons: { rule: string; text: string }[]; flags: { code: string; text: string }[] }
  unconfirmed: string[]
  metrics: { metric: string; value: number; asOf: string }[]
}
const LABEL: Record<string, string> = { YES: 'Yes', NO: 'No', NO_CLEAR_EDGE: 'No clear edge', CANNOT_BUY: 'Cannot buy' }
const usd = (n: number) => '$' + Math.round(n).toLocaleString('en-US')

export default function App() {
  const [persona, setPersona] = useState<Persona>('us_retail')
  const [items, setItems] = useState<Item[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setItems(null); setError(null)
    fetch(`/api/verdicts?persona=${persona}`)
      .then(r => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then(setItems)
      .catch(e => setError(String(e.message ?? e)))
  }, [persona])

  return (
    <main className="ts">
      <header>
        <h1>Token Station</h1>
        <p className="sub">Six tokenized Treasury products, one rule-based verdict each, against the plain Treasury ETF (SGOV).</p>
        <div className="personas" role="tablist" aria-label="Who are you?">
          {PERSONAS.map(p => (
            <button key={p.id} role="tab" aria-selected={p.id === persona} onClick={() => setPersona(p.id)}>{p.label}</button>
          ))}
        </div>
      </header>

      {error && <p className="err">Could not load verdicts ({error}).</p>}
      {!items && !error && <p className="muted">Loading…</p>}

      <section className="grid">
        {items?.map(({ product, verdict, unconfirmed, metrics }) => {
          const aum = metrics.find(m => m.metric === 'aum_usd')
          return (
            <article key={product.id} className={`card ${verdict.outcome}`}>
              <div className="top">
                <div>
                  <h2>{product.symbols.join(' / ')}</h2>
                  <p className="muted">{product.name} · {product.issuer}</p>
                </div>
                <span className={`pill ${verdict.outcome}`}>{LABEL[verdict.outcome]}</span>
              </div>
              <p className="headline">{verdict.headline}</p>
              <ul className="reasons">
                {verdict.reasons.map((r, i) => <li key={i}><code>{r.rule}</code> {r.text}</li>)}
              </ul>
              {verdict.flags.length > 0 && (
                <ul className="flags">{verdict.flags.map(f => <li key={f.code}>⚑ {f.text}</li>)}</ul>
              )}
              <p className="meta">
                {aum ? <>Size {usd(aum.value)} (DefiLlama, {aum.asOf.slice(0, 10)}) · </> : <>Size: not fetched yet · </>}
                {unconfirmed.length > 0 ? <>Unconfirmed inputs: {unconfirmed.join(', ')} · </> : null}
                Rules v{verdict.ruleVersion}
              </p>
            </article>
          )
        })}
      </section>

      <footer>Educational tool. Not investment advice. Yields move with rates; nothing here is guaranteed.</footer>
    </main>
  )
}
