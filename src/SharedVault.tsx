import { useState } from 'react'
import type { Evidence } from './ControlRoom'

type Edge = { source: string; asOf: string; status: string; weightBps?: number }
type Path = { funds: string[]; holdings: Edge[]; custody: Edge; confidence: string }
type Scenario = { provider: string; status: string; paths: Path[] }
export type VaultAudit = { origin: string; target: string; custody: { status: string; shared: string[]; evidence: Evidence[] }; lookthrough: Scenario[] }

/**
 * Dependency map from the audit's existing Relate paths: direct custody edges, look-through paths through
 * underlying funds, and the funds whose direct custody is unresolved. Nothing outside the audit result is shown.
 */
export function SharedVault({ audit }: { audit: VaultAudit }) {
  const [trace, setTrace] = useState<{ hops: number; gap: boolean; n: number }>({ hops: 3, gap: false, n: 0 })
  const open = (hops: number, gap: boolean) => (e: React.SyntheticEvent<HTMLDetailsElement>) => {
    if (e.currentTarget.open) setTrace(t => ({ hops, gap, n: t.n + 1 }))
  }
  const O = audit.origin.toUpperCase(), T = audit.target.toUpperCase()
  const direct = audit.custody.evidence.filter(e => e.value != null && e.value !== '')
  const paths = audit.lookthrough.flatMap(s => s.paths.filter(p => p.holdings.length > 0).map(p => ({ provider: s.provider, path: p })))
  const unresolved = [audit.origin, audit.target].filter(f => !direct.some(e => e.fund === f))
  const vaults = [...new Set([...audit.custody.shared, ...audit.lookthrough.filter(s => s.status === 'retained').map(s => s.provider)])]
  const routes = direct.length + paths.length
  const words = ['No', 'One', 'Two', 'Three', 'Four', 'Five', 'Six']
  const n = (k: number) => words[k] ?? String(k)
  const headline = vaults.length ? `${n(routes)} route${routes === 1 ? '' : 's'}. ${vaults.length === 1 ? 'One vault.' : n(vaults.length) + ' shared vaults.'}` : 'No shared vault on record.'
  return <section className="sv" aria-labelledby="sv-title">
    <small className="cr-eyebrow">DEPENDENCY MAP</small>
    <h2 id="sv-title" className="cr-title">{headline}</h2>
    <p className="cr-muted">{vaults.length ? `Open a route to see how switching from ${O} to ${T} keeps a documented custody dependency.`
      : `The documented holdings and custody paths do not show a shared custodian for ${O} and ${T}. Unknown is not the same as none.`}</p>
    <div className="sv-map">
      <div className="sv-routes">
        {direct.map((e, i) => <details key={'d' + i} className="cr-card" onToggle={open(1, false)}>
          <summary>{e.fund.toUpperCase()} → {String(e.value)}</summary>
          <p>{e.fund.toUpperCase()} has a {e.status} custody relationship with {String(e.value)}. <a href={e.source}>View source · {e.date}</a></p>
        </details>)}
        {paths.map(({ provider, path }, i) => <details key={'p' + i} className="cr-card" onToggle={open(path.holdings.length + 1, path.confidence !== 'confirmed')}>
          <summary>{path.funds.map(f => f.toUpperCase()).join(' → ')} → {provider}</summary>
          <ul>{path.holdings.map((h, hop) => <li key={hop}>
            {path.funds[hop]?.toUpperCase()} held {path.funds[hop + 1]?.toUpperCase()}{h.weightBps != null && ` · ${(h.weightBps / 100).toFixed(2)}% of its portfolio`} · <a href={h.source}>{h.asOf}</a>
          </li>)}
            <li>{path.funds.at(-1)?.toUpperCase()} custody · {path.confidence} · <a href={path.custody.source}>{path.custody.asOf}</a></li></ul>
        </details>)}
        {unresolved.map(f => <details key={'u' + f} className="cr-card sv-unknown" onToggle={open(1, true)}>
          <summary>{f.toUpperCase()} · Direct custody unresolved</summary>
          <p>Evidence needed: a dated issuer disclosure identifying the direct custodian of {f.toUpperCase()}.</p>
        </details>)}
      </div>
      <div>
      {/* Traces the opened route hop by hop; an unsupported last hop stays dashed. */}
      <div key={trace.n} className={'route-light' + (trace.n ? ' play' : '')} aria-hidden="true">
        {Array.from({ length: trace.hops }, (_, i) => <span key={i} className={trace.gap && i === trace.hops - 1 ? 'gap' : undefined} style={{ '--hop': i } as React.CSSProperties} />)}
      </div>
      <div className={`sv-vault${vaults.length ? '' : ' fog'}`}>
        <strong aria-hidden="true">▣</strong>
        {vaults.length ? vaults.join(' · ') : 'Unknown'}
        <br /><span className="cr-muted">{vaults.length ? 'Shared custody dependency' : 'No shared custodian documented'}</span>
      </div>
      </div>
    </div>
  </section>
}
