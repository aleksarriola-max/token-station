import { useState, type CSSProperties } from 'react'
import { STOPS } from './controlRoomModel'
import type { Persona } from './api'
import { WinterToggle } from './winter'
import './station.css'

const ICON: Record<string, string> = { wallet: '◈', eligibility: '▥', fund: '▤', vault: '▣', holdings: '▧', exit: '↗' }
const FLAKES = Array.from({ length: 10 }, (_, i) => ({ '--x': (i * 37 % 100) + '%', '--speed': (5 + i % 5) + 's', '--delay': (-i * 0.72) + 's' }) as CSSProperties)

/** Homepage concept: the amber token rides the station track to the stop you open; each stop opens its product view. */
export function FollowDollar({ persona }: { persona: Persona }) {
  const [stop, setStop] = useState(0)
  const withPersona = (href: string) => `${href}${href.includes('?') ? '&' : '?'}persona=${persona}`
  const platform = { '--stop': stop * 20 + '%', '--roll': stop * 100 + 'deg' } as CSSProperties
  return <section className="fd" aria-labelledby="fd-title">
    <div className="fd-top">
      <small className="cr-eyebrow">TOKENIZED TREASURIES · SIX FUNDS · ONE GRAPH</small>
      <WinterToggle />
    </div>
    <h1 id="fd-title" className="fd-title">Follow one dollar.</h1>
    <p className="cr-muted fd-sub">See how money enters a tokenized fund, who holds its assets, and what it costs to exit.</p>
    <div className="platform" style={platform}>
      <div className="snow" aria-hidden="true">{FLAKES.map((s, i) => <i key={i} style={s} />)}</div>
      <div className="token-run"><div className="fd-coin" role="img" aria-label={`Dollar token at stop ${stop + 1}, ${STOPS[stop].title}`}>$</div></div>
      <div className="fd-track" aria-hidden="true" />
    </div>
    <ol className="fd-stops">
      {STOPS.map((s, i) => <li key={s.id}>
        <details onToggle={e => { if ((e.currentTarget as HTMLDetailsElement).open) setStop(i) }}>
          <summary><b aria-hidden="true">{ICON[s.id]}</b><span className="fd-n">{String(i + 1).padStart(2, '0')}</span> {s.title}</summary>
          <p>{s.text}</p>
          <a href={withPersona(s.href)}>{s.cta} →</a>
        </details>
      </li>)}
    </ol>
    <p className="fd-links"><a href="/?example=ousg#/switch">Explore the OUSG audit example →</a>
      <button type="button" className="linkbtn" onClick={() => document.getElementById('board')?.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })}>Skip to the departures board</button></p>
  </section>
}
