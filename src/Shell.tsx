import { useEffect, useState, type ReactNode } from 'react'
import { PERSONAS, hashFor, viewHash, type Extras, type Persona } from './api'
import { freshness, sourceStatus, type Freshness, type Health, type SourceRow } from './health'

export function FreshnessBanner() {
  const [f, setF] = useState<Freshness | null>(null)
  const [src, setSrc] = useState<SourceRow[]>([])
  useEffect(() => {
    fetch('/api/health').then(r => (r.ok ? r.json() : Promise.reject())).then((h: Health) => { const n = new Date(); setF(freshness(h, n)); setSrc(sourceStatus(h, n)) }).catch(() => setF(null))
  }, [])
  if (!f) return null
  return (
    <div className={`fresh ${f.level}`} role={f.level === 'warn' ? 'alert' : 'status'}>
      <p>{f.text}</p>
      {src.length > 0 && (
        <details><summary>Status by data source</summary>
          <ul className="srcs">{src.map(r => <li key={r.key} className={r.level}><strong>{r.label}</strong>: {r.text}</li>)}</ul>
        </details>
      )}
    </div>
  )
}

/** Budget and collateral. Both are optional; the verdict says what it could not use. */
export function Controls({ persona, id, extras, institution, view }: { persona: Persona; id: string | null; extras: Extras; institution: boolean; view?: 'matrix' }) {
  const go = (e: Extras) => { location.hash = view ? viewHash(view, persona, e) : hashFor(id, persona, null, e) }
  return (
    <form className="controls" onSubmit={e => e.preventDefault()}>
      <label>Amount you could invest (optional)
        <input key={extras.budget ?? 'none'} inputMode="numeric" placeholder="e.g. 25000" defaultValue={extras.budget ?? ''}
          onBlur={e => { const n = Number(e.currentTarget.value.replace(/[$,\s]/g, '')); if ((n > 0 ? Math.round(n) : null) !== extras.budget) go({ ...extras, budget: n > 0 ? Math.round(n) : null }) }}
          onKeyDown={e => { if (e.key === 'Enter') e.currentTarget.blur() }} />
      </label>
      {institution && (
        <label className="check"><input type="checkbox" checked={extras.collateral} onChange={e => go({ ...extras, collateral: e.target.checked })} />
          I need 24/7 on-chain collateral</label>
      )}
    </form>
  )
}

export function CopyLink() {
  const [done, setDone] = useState(false)
  return <button className="linkbtn" onClick={() => { navigator.clipboard?.writeText(location.href).then(() => { setDone(true); setTimeout(() => setDone(false), 2000) }) }}>{done ? 'Link copied' : 'Copy link to this view'}</button>
}

export function PrintButton() {
  return <button className="linkbtn noprint" onClick={() => window.print()}>Print or save as PDF</button>
}

export function PersonaNav({ persona, make }: { persona: Persona; make: (p: Persona) => string }) {
  return (
    <nav className="personas" aria-label="Who are you?">
      {PERSONAS.map(p => <a key={p.id} href={make(p.id)} aria-current={p.id === persona ? 'page' : undefined}>{p.label}</a>)}
    </nav>
  )
}

export function Page({ title, children }: { title: string; children: ReactNode }) {
  useEffect(() => { document.title = title }, [title])
  return (
    <main className="ts" id="main" tabIndex={-1}>
      <a className="skip" href="#/" onClick={e => { e.preventDefault(); document.getElementById('main')?.focus() }}>Skip to content</a>
      <FreshnessBanner />
      {children}
    </main>
  )
}
