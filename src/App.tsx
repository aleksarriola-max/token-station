import { useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { prefersReducedMotion } from './motion'
import './App.css'
import { OUTCOME_LABEL, apiQuery, hashFor, parseHash, usd, viewHash, type Extras, type Persona } from './api'
import XRay from './XRay'
import { Compare, Changes } from './Compare'
import { Matrix } from './Matrix'
import { Methodology } from './Methodology'
import { Ride } from './Ride'
import { Network } from './GraphView'
import { Controls, CopyLink, Page, PersonaNav } from './Shell'
import { INSTITUTION, fieldLabel, ruleNo } from './xray'
import { SplitFlap } from './motion'

interface Item {
  product: { id: string; name: string; issuer: string; symbols: string[] }
  verdict: { outcome: 'YES' | 'NO' | 'NO_CLEAR_EDGE' | 'CANNOT_BUY'; headline: string; ruleVersion: string
    reasons: { rule: string; text: string }[]; flags: { code: string; text: string }[] }
  unconfirmed: string[]
  metrics: { metric: string; value: number; asOf: string }[]
}

// The ride plays from the top only on the first page of a visit; coming back from another page lands on the board.
let firstView = true

export default function App() {
  const [route, setRoute] = useState(() => parseHash(location.hash))
  const routeRef = useRef(route); routeRef.current = route
  useEffect(() => {
    const f = () => {
      const next = parseHash(location.hash)
      const doc = document as Document & { startViewTransition?: (cb: () => void) => unknown }
      // page changes morph (product name flies into the X-ray title); persona and amount changes stay instant
      const pageChange = next.view !== routeRef.current.view || next.id !== routeRef.current.id
      if (pageChange && doc.startViewTransition && !prefersReducedMotion()) doc.startViewTransition(() => flushSync(() => setRoute(next)))
      else setRoute(next)
    }
    addEventListener('hashchange', f); return () => removeEventListener('hashchange', f)
  }, [])
  const extras: Extras = { budget: route.budget, collateral: route.collateral }
  useEffect(() => { if (route.view || route.id) { firstView = false; window.scrollTo(0, 0) } }, [route.view, route.id])
  if (route.view === 'network') return <Page title="The network · Token Station"><Network /></Page>
  if (route.view === 'compare') return <Page title="Compare · Token Station"><Compare persona={route.persona} extras={extras} /></Page>
  if (route.view === 'ride') return <Page title="The ride · Token Station"><Ride persona={route.persona} extras={extras} /></Page>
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
  const [toBoard] = useState(() => { const go = !firstView; firstView = false; return go })
  useEffect(() => {
    // jump to the board when returning from another page; repeat once the list has loaded and the page is full height
    if (toBoard) requestAnimationFrame(() => document.getElementById('board')?.scrollIntoView())
  }, [toBoard, items === null])

  useEffect(() => {
    setItems(null); setError(null)
    fetch(`/api/verdicts?${q}`)
      .then(r => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then(setItems)
      .catch(e => setError(String(e.message ?? e)))
  }, [q])

  return (
    <>
      <Ride persona={persona} extras={extras} embedded />
      <section id="board" className="board-wrap" aria-labelledby="board-title">
      <header>
        <h2 id="board-title" className="board-title">Departures</h2>
        <p className="sub">Six tokenized Treasury products, each checked against the plain Treasury ETF (SGOV). Pick who you are. Every number shows its source and date.</p>
        <PersonaNav persona={persona} make={p => hashFor(null, p, null, extras)} />
        <Controls persona={persona} id={null} extras={extras} institution={INSTITUTION.includes(persona)} />
        <nav className="nav-links" aria-label="More views"><button className="linkbtn" onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}>Replay the ride</button><a href={viewHash('network', persona, extras)}>The network</a><a href={viewHash('compare', persona, extras)}>Compare all six</a><a href={viewHash('matrix', persona, extras)}>What changes my answer</a><a href={viewHash('changes', persona, extras)}>What changed</a><a href={viewHash('methodology', persona, extras)}>How it works</a><CopyLink /></nav>
      </header>

      {error && <p className="err" role="alert">Could not load verdicts ({error}).</p>}
      {!items && !error && <p className="muted">Loading…</p>}

      <ol className="board" aria-label="Products">
        {items?.map(({ product, verdict, unconfirmed, metrics }, row) => {
          const aum = metrics.find(m => m.metric === 'aum_usd')
          const why = verdict.reasons[0]
          return (
            <li key={`${product.id}-${persona}`} className={`slot ${verdict.outcome}`} style={{ ['--i' as string]: row }}>
              <div className="who">
                <h2><a href={hashFor(product.id, persona, null, extras)} style={{ viewTransitionName: `sym-${product.id}` }}>{product.symbols.join(' / ')}</a></h2>
                <p>{product.name}<br />{product.issuer}</p>
              </div>
              <div className="status"><span className={`stamp ${verdict.outcome}`}><SplitFlap text={OUTCOME_LABEL[verdict.outcome]} delay={row * 3} /></span></div>
              <div className="why">
                <p><span className="ruleno">{why ? ruleNo(why.rule) : ''}</span> {why?.text}</p>
                {verdict.flags.length > 0 && <ul className="flags">{verdict.flags.map(f => <li key={f.code}>{f.text}</li>)}</ul>}
                {unconfirmed.length > 0 && <p className="todo">Not yet verified: {unconfirmed.map(fieldLabel).join(', ')}.</p>}
              </div>
              <div className="size">
                {aum ? <><strong>{usd(aum.value)}</strong><span>size, DefiLlama, {aum.asOf.slice(0, 10)}</span></> : <><strong>Size pending</strong><span>first refresh not stored yet</span></>}
              </div>
            </li>
          )
        })}
      </ol>

      <footer>Educational tool. Not investment advice. Yields move with rates; nothing here is guaranteed.</footer>
      </section>
    </>
  )
}
