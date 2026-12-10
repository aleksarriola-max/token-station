import { readJson } from './useJson'
import { useEffect, useState } from 'react'
import { OUTCOME_LABEL, PERSONAS, hashFor, viewHash, type Extras, type Persona, type ProductDto, type VerdictDto } from './api'
import { Controls, CopyLink } from './Shell'
import { ruleNo } from './xray'

type Row = { product: ProductDto; verdict: VerdictDto }
type ByPersona = Partial<Record<Persona, Row[]>>

/** Every product's verdict for every investor type on one screen, using the same amount and collateral setting. */
export function Matrix({ persona, extras }: { persona: Persona; extras: Extras }) {
  const query = new URLSearchParams()
  if (extras.budget) query.set("budget", String(extras.budget))
  if (extras.collateral) query.set("collateral", "1")
  const filters = query.toString()
  const [result, setResult] = useState<{ filters: string; data?: ByPersona; err?: string }>()
  const { data, err } = result?.filters === filters ? result : {}
  useEffect(() => {
    const controller = new AbortController()
    Promise.all(PERSONAS.map(async p => {
      const rows = await readJson<Row[]>(`/api/verdicts?persona=${p.id}&${filters}`, controller.signal)
      return [p.id, rows] as const
    })).then(pairs => { if (!controller.signal.aborted) setResult({ filters, data: Object.fromEntries(pairs) }) })
      .catch(error => { if (!controller.signal.aborted) setResult({ filters, err: String(error.message ?? error) }) })
    return () => controller.abort()
  }, [filters])

  const products = data?.[PERSONAS[0].id]?.map(r => r.product) ?? []
  return (
    <>
      <nav className="nav-links"><a href={hashFor(null, persona, null, extras)}>← All products</a><CopyLink /></nav>
      <h1>What changes my answer</h1>
      <p className="sub">Every product's verdict for every investor type, with the same amount and collateral setting. Change either below and all {products.length || 'six'} rows update. Open a cell for the rules and sources behind it.</p>
      <Controls persona={persona} id={null} extras={extras} institution view="matrix" />
      {err && <p className="err" role="alert">Could not load ({err}).</p>}
      {!data && !err && <p className="muted">Loading…</p>}
      {data && (
        <div className="matrix-wrap">
          <table className="matrix">
            <caption className="sr">Verdict by product and investor type</caption>
            <thead><tr><th scope="col">Product</th>{PERSONAS.map(p => <th scope="col" key={p.id}>{p.label}</th>)}</tr></thead>
            <tbody>
              {products.map(pr => (
                <tr key={pr.id}>
                  <th scope="row">{pr.symbols[0]}<br /><span className="muted">{pr.issuer}</span></th>
                  {PERSONAS.map(p => {
                    const v = data[p.id]?.find(r => r.product.id === pr.id)?.verdict
                    if (!v) return <td key={p.id}><span className="na">No data</span></td>
                    return (
                      <td key={p.id}>
                        <a className={`stamp sm ${v.outcome}`} href={hashFor(pr.id, p.id, null, extras)} aria-label={`${pr.symbols[0]} for ${p.label}: ${OUTCOME_LABEL[v.outcome]}. Open details.`}>{OUTCOME_LABEL[v.outcome]}</a>
                        <div className="muted rules">{v.reasons.map(r => ruleNo(r.rule)).join(', ')}{v.flags.length ? ` · ${v.flags.length} flag${v.flags.length > 1 ? 's' : ''}` : ''}</div>
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="muted">The collateral box applies to the institution columns only. <a href={viewHash('compare', persona, extras)}>Compare facts side by side</a> · <a href="#/methodology">How the rules work</a></p>
      <footer>Educational tool. Not investment advice. Yields move with rates; nothing here is guaranteed.</footer>
    </>
  )
}
