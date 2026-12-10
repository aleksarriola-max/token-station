import { useEffect, useRef, useState } from 'react'
import { OUTCOME_LABEL, hashFor, usd, type Extras, type Persona } from './api'
import { SplitFlap } from './motion'
import { prefersReducedMotion } from './motionMath'
import { fieldLabel, ruleNo } from './xray'
import { useGraph } from './GraphView'
import { fundChips, tickerFacts } from './network'

export interface Item {
  product: { id: string; name: string; issuer: string; symbols: string[] }
  verdict: { outcome: 'YES' | 'NO' | 'NO_CLEAR_EDGE' | 'CANNOT_BUY'; headline: string; ruleVersion: string; reasons: { rule: string; text: string }[]; flags: { code: string; text: string }[] }
  unconfirmed: string[]
  metrics: { metric: string; value: number; asOf: string }[]
}

function useSeen<T extends HTMLElement>() {
  const ref = useRef<T>(null)
  const [seen, setSeen] = useState(prefersReducedMotion())
  useEffect(() => {
    const el = ref.current
    if (!el || seen) return
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { setSeen(true); io.disconnect() } }, { threshold: 0.25 })
    io.observe(el); return () => io.disconnect()
  }, [seen])
  return [ref, seen] as const
}

function Clock() {
  const [t, setT] = useState(() => new Date())
  useEffect(() => { const id = setInterval(() => setT(new Date()), 1000); return () => clearInterval(id) }, [])
  return <time className="b-clock" dateTime={t.toISOString()}>{t.toLocaleTimeString('en-GB', { hour12: false })}</time>
}

/** Scrolling facts from the Relate graph. Static (wrapped) under reduced motion. */
function Ticker() {
  const g = useGraph()
  if (!g) return null
  const facts = tickerFacts(g)
  if (!facts.length) return null
  const line = facts.map((f, i) => <span key={i}>{f}<i aria-hidden="true">◆</i></span>)
  return (
    <div className="b-ticker" role="region" aria-label="Facts from the dependency graph">
      <div className="b-track"><div className="b-run">{line}</div><div className="b-run" aria-hidden="true">{line}</div></div>
    </div>
  )
}

function Slot({ item, row, persona, extras, max }: { item: Item; row: number; persona: Persona; extras: Extras; max: number }) {
  const { product, verdict, unconfirmed, metrics } = item
  const [ref, seen] = useSeen<HTMLLIElement>()
  const g = useGraph()
  const aum = metrics.find(m => m.metric === 'aum_usd')
  const why = verdict.reasons[0]
  const chips = g ? fundChips(g, product.id) : []
  const spot = (e: React.PointerEvent<HTMLLIElement>) => { const r = e.currentTarget.getBoundingClientRect(); e.currentTarget.style.setProperty('--mx', `${e.clientX - r.left}px`) }
  return (
    <li ref={ref} onPointerMove={spot} className={`slot ${verdict.outcome} ${seen ? 'in' : ''}`} style={{ ['--i' as string]: row, ['--bar' as string]: aum ? Math.max(0.03, aum.value / max) : 0 }}>
      <div className="who">
        <span className="track" aria-hidden="true">TRACK<b>{row + 1}</b></span>
        <h2><a href={hashFor(product.id, persona, null, extras)} style={{ viewTransitionName: `sym-${product.id}` }}>{product.symbols.join(' / ')}</a></h2>
        <p>{product.name}<br />{product.issuer}</p>
      </div>
      <div className="status"><span className={`lamp ${verdict.outcome}`} aria-hidden="true" /><span className={`stamp ${verdict.outcome}`}><SplitFlap text={OUTCOME_LABEL[verdict.outcome]} delay={row * 3} /></span></div>
      <div className="why">
        <p><span className="ruleno">{why ? ruleNo(why.rule) : ''}</span> {why?.text}</p>
        {verdict.flags.length > 0 && <ul className="flags">{verdict.flags.map(f => <li key={f.code}>{f.text}</li>)}</ul>}
        {unconfirmed.length > 0 && <p className="todo">Not yet verified: {unconfirmed.map(fieldLabel).join(', ')}.</p>}
        <p className="anat-link"><a href={`#/anatomy?fund=${product.id}`}>See the anatomy →</a></p>
        {chips.length > 0 && (
          <ul className="chips" aria-label="What this fund depends on">
            {chips.map((c, i) => <li key={i}><a className={`chip ${c.status}`} href={`#/network?node=${encodeURIComponent(c.id)}`} title={c.status}>{c.text}</a></li>)}
          </ul>
        )}
      </div>
      <div className="size">
        {aum ? <><strong>{usd(aum.value)}</strong><span className="sizebar" aria-hidden="true"><i /></span><span>size, DefiLlama, {aum.asOf.slice(0, 10)}</span></> : <><strong>Size pending</strong><span>first refresh not stored yet</span></>}
      </div>
    </li>
  )
}

export function Board({ items, persona, extras }: { items: Item[]; persona: Persona; extras: Extras }) {
  const max = Math.max(1, ...items.map(i => i.metrics.find(m => m.metric === 'aum_usd')?.value ?? 0))
  return (
    <div className="boardwrap">
      <div className="b-head" aria-hidden="true"><span>Departures</span><span className="b-cols"><b>Track</b><b>Status</b><b>Why</b><b>Size</b></span><Clock /></div>
      <Ticker />
      <ol className="board" aria-label="Products">
        {items.map((it, row) => <Slot key={`${it.product.id}-${persona}`} item={it} row={row} persona={persona} extras={extras} max={max} />)}
      </ol>
    </div>
  )
}
