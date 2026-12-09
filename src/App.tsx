import { useEffect, useState } from 'react'
import './App.css'
import { OUTCOME_LABEL, apiQuery, hashFor, parseHash, usd, viewHash, type Extras, type Persona } from './api'
import XRay from './XRay'
import { Compare, Changes } from './Compare'
import { Matrix } from './Matrix'
import { Methodology } from './Methodology'
import { Controls, CopyLink, Page, PersonaNav } from './Shell'
import { INSTITUTION, fieldLabel } from './xray'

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
  const extras: Extras = { budget: route.budget, collateral: route.collateral }
  if (route.view === 'compare') return <Page title="Compare · Token Station"><Compare persona={route.persona} extras={extras} /></Page>
  if (route.view === 'matrix') return <Page title="What changes my answer · Token Station"><Matrix persona={route.persona} extras={extras} /></Page>
  if (route.view === 'methodology') return <Page title="How it works · Token Station"><Methodology persona={route.persona} extras={extras} /></Page>
  if (route.view === 'changes') return <Page title="What changed · Token Station"><Changes persona={route.persona} /></Page>
  if (route.id) return <Page title={`${route.id.toUpperCase()} X-ray · Token Station`}><XRay id={route.id} persona={route.persona} lens={route.lens} extras={extras} /></Page>
  return <Page title="Token Station: six tokenized Treasuries, one honest verdict"><Overview persona={route.persona} extras={extras} /></Page>
}

function Overview({ persona, extras }: { persona: Persona; extras: Extras }) {
  const [items, setItems] = useState<Item[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const q = apiQuery(persona, extras)

  useEffect(() => {
    setItems(null); setError(null)
    fetch(`/api/verdicts?${q}`)
      .then(r => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then(setItems)
      .catch(e => setError(String(e.message ?? e)))
  }, [q])

  return (
    <>
      <header>
        <h1>Token Station</h1>
        <p className="sub">Six tokenized Treasury products, one rule-based verdict each, against the plain Treasury ETF (SGOV). Pick who you are; every number shows its source and date.</p>
        <PersonaNav persona={persona} make={p => hashFor(null, p, null, extras)} />
        <Controls persona={persona} id={null} extras={extras} institution={INSTITUTION.includes(persona)} />
        <p className="muted"><a href={viewHash('compare', persona, extras)}>Compare all six side by side →</a> · <a href={viewHash('matrix', persona, extras)}>What changes my answer →</a> · <a href={viewHash('changes', persona, extras)}>What changed →</a> · <a href={viewHash('methodology', persona, extras)}>How it works →</a> · <CopyLink /></p>
      </header>

      {error && <p className="err" role="alert">Could not load verdicts ({error}).</p>}
      {!items && !error && <p className="muted">Loading…</p>}

      <section className="grid" aria-label="Products">
        {items?.map(({ product, verdict, unconfirmed, metrics }) => {
          const aum = metrics.find(m => m.metric === 'aum_usd')
          return (
            <article key={product.id} className={`card ${verdict.outcome}`}>
              <div className="top">
                <div>
                  <h2><a href={hashFor(product.id, persona, null, extras)}>{product.symbols.join(' / ')}</a></h2>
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
                {unconfirmed.length > 0 ? <>Unconfirmed inputs: {unconfirmed.map(fieldLabel).join(', ')} · </> : null}
                Rules v{verdict.ruleVersion} · <a href={hashFor(product.id, persona, null, extras)}>X-ray →</a>
              </p>
            </article>
          )
        })}
      </section>

      <footer>Educational tool. Not investment advice. Yields move with rates; nothing here is guaranteed.</footer>
    </>
  )
}
