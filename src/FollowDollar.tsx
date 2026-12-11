import { STOPS } from './controlRoom'
import type { Persona } from './api'
import './station.css'

const ICON: Record<string, string> = { wallet: '◈', eligibility: '▥', fund: '▤', vault: '▣', holdings: '▧', exit: '↗' }

/** Homepage concept: one amber token on a rail of six stops, each opening the product view that answers it. */
export function FollowDollar({ persona }: { persona: Persona }) {
  const withPersona = (href: string) => `${href}${href.includes('?') ? '&' : '?'}persona=${persona}`
  return <section className="fd" aria-labelledby="fd-title">
    <small className="cr-eyebrow">TOKENIZED TREASURIES · SIX FUNDS · ONE GRAPH</small>
    <h1 id="fd-title" className="fd-title">Follow one dollar.</h1>
    <p className="cr-muted fd-sub">See how money enters a tokenized fund, who holds its assets, and what it costs to exit.</p>
    <div className="fd-line" aria-hidden="true"><span className="fd-coin">$</span><span className="fd-track" /></div>
    <ol className="fd-stops">
      {STOPS.map((s, i) => <li key={s.id}>
        <details>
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
