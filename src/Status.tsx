import { STATUS_MARK, type FactStatus } from './xray'

/** Confirmed, unconfirmed or conflicting, shown as symbol plus word. */
export function StatusMark({ s }: { s: FactStatus | string }) {
  const m = STATUS_MARK[s as FactStatus]
  if (!m) return null
  return <span className={`badge ${s}`} title={m.help}><span aria-hidden="true">{m.symbol}</span> {m.label}</span>
}

export function StatusLegend() {
  return (
    <p className="legend" aria-label="What the markers mean">
      {(Object.keys(STATUS_MARK) as FactStatus[]).map(k => <span key={k}><StatusMark s={k} /> {STATUS_MARK[k].help}</span>)}
    </p>
  )
}
