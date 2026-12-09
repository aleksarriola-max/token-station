import { useEffect, useState } from 'react'
import './App.css'
import { OUTCOME_LABEL, PERSONAS, hashFor, parseHash, usd, viewHash, type Persona } from './api'
import XRay from './XRay'
import { Compare, Changes } from './Compare'

interface Item {
  product: { id: string; name: string; issuer: string; symbols: string[] }
  verdict: { outcome: 'YES' | 'NO' | 'NO_CLEAR_EDGE' | 'CANNOT_BUY'; headline: string; ruleVersion: string
    reasons: { rule: string; text: string }[]; flags: { code: string; text: string }[] }
  unconfirmed: string[]
  metrics: { metric: string; value: number; asOf: string }[]
}

export default function App() {
  const [route, setRoute] = useState(() => parseHash(location.hash))
  useEffect(() => { const f = () => setRoute(parseHash(location.hash)); addEventListener('hashchange', f); return () => removeEventListener('hashchange', f) }, [])
  if (route.view === 'compare') return <main className="ts"><Compare persona={route.persona} /></main>
  if (route.view === 'changes') return <main className="ts"><Changes persona={route.persona} /></main>
  if (route.id) return <main className="ts"><XRay id={route.id} persona={route.persona} lens={route.lens} /></main>
  return <Overview persona={route.persona} />
}

function Overview({ persona }: { persona: Persona }) {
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
            <button key={p.id} role="tab" aria-selected={p.id === persona} onClick={() => { location.hash = hashFor(null, p.id) }}>{p.label}</button>
          ))}
        </div>
        <p className="muted"><a href={viewHash('compare', persona)}>Compare all six side by side →</a> · <a href={viewHash('changes', persona)}>What changed →</a></p>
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
                  <h2><a href={hashFor(product.id, persona)}>{product.symbols.join(' / ')}</a></h2>
                  <p className="muted">{product.name} · {product.issuer}</p>
                </div>
                <span className={`pill ${verdict.outcome}`}>{OUTCOME_LABEL[verdict.outcome]}</span>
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
                Rules v{verdict.ruleVersion} · <a href={hashFor(product.id, persona)}>X-ray →</a>
              </p>
            </article>
          )
        })}
      </section>

      <footer>Educational tool. Not investment advice. Yields move with rates; nothing here is guaranteed.</footer>
    </main>
  )
}
