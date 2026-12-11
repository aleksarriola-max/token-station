import { useState } from 'react'
import { hashFor, type Extras, type Persona } from './api'
import { useJson } from './useJson'
import { ExposureScenario } from './ExposureScenario'
import { PolicyResearch } from './PolicyResearch'
import './MarketAnalytics.css'

const funds = ['OUSG', 'BUIDL', 'BENJI', 'USDY', 'USYC', 'USTB']
const metrics = { aum_usd: 'Tracked pool size', apy_defillama: 'Reported APY' } as const
type Metric = keyof typeof metrics
type Observation = { value: number; t: string }
const dollars = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', notation: 'compact', maximumFractionDigits: 2 })
const day = (t: string) => t.slice(0, 10)
const signed = (n: number, formatted: string) => n < 0 ? `−${formatted}` : n > 0 ? `+${formatted}` : formatted

export function MarketAnalytics({ persona, extras }: { persona: Persona; extras: Extras }) {
  const [fund, setFund] = useState('OUSG')
  const [metric, setMetric] = useState<Metric>('aum_usd')
  const series = useJson<Observation[]>(`/api/history?product=${fund.toLowerCase()}&metric=${metric}`)
  const points = series?.data ?? []
  const first = points[0]
  const last = points.at(-1)
  const change = first && last && points.length > 1 ? last.value - first.value : null
  const relative = metric === 'aum_usd' && change != null && first.value > 0 ? change / first.value * 100 : null
  const max = Math.max(1, ...points.map(p => Math.abs(p.value)))
  const format = (n: number) => metric === 'aum_usd' ? dollars.format(n) : `${n.toFixed(2)}%`

  return <section className="market-analytics" aria-labelledby="market-analytics-title">
    <header className="market-analytics-header">
      <div><h2 id="market-analytics-title">Treasury analytics</h2>
        <p>Explore changes in tracked market data and review how issuer evidence affects a saved audit.</p></div>
      <a className="market-audit-link" href="/?example=issuer#/switch">Review the OUSG exposure change →</a>
    </header>
    <ExposureScenario />
    <PolicyResearch persona={persona} />
    <h3>Market history</h3>
    <div className="market-controls">
      <label>Fund<select value={fund} onChange={e => setFund(e.target.value)}>{funds.map(symbol => <option key={symbol}>{symbol}</option>)}</select></label>
      <label>Metric<select value={metric} onChange={e => setMetric(e.target.value as Metric)}>{Object.entries(metrics).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></label>
      <a href={hashFor(fund.toLowerCase(), persona, null, extras)}>Open {fund} X-ray</a>
    </div>
    <div aria-live="polite">
      {!series && <p>Loading observations…</p>}
      {series?.error && <p role="alert">Historical data could not be loaded. Try refreshing the page.</p>}
      {series?.data && !last && <p>No DefiLlama observations are stored for {fund} and this metric.</p>}
      {last && <>
        <dl className="market-stats">
          <div><dt>Latest observed</dt><dd>{format(last.value)}</dd><small>{day(last.t)}</small></div>
          <div><dt>Change across observations</dt><dd>{change == null ? 'Unavailable' : signed(change, metric === 'aum_usd' ? dollars.format(Math.abs(change)) : `${Math.abs(change).toFixed(2)} pp`)}</dd>
            <small>{change == null ? 'At least two observations required' : `${day(first.t)} to ${day(last.t)}${relative == null ? '' : ` · ${signed(relative, `${Math.abs(relative).toFixed(2)}%`)}`}`}</small></div>
          <div><dt>Observations</dt><dd>{points.length}</dd><small>Stored snapshots</small></div>
        </dl>
        <details open={points.length <= 7}><summary>Observed values by date</summary>
          <ol className="market-bars">{points.slice(-14).map(point => <li key={point.t}>
            <time dateTime={point.t}>{day(point.t)}</time>
            <span className="market-track" aria-hidden="true"><i style={{ width: `${Math.abs(point.value) / max * 100}%` }} /></span>
            <strong>{format(point.value)}</strong>
          </li>)}</ol>
          {points.length > 14 && <p>Showing the latest 14 stored observations. The summary uses all {points.length} returned observations.</p>}
        </details>
      </>}
    </div>
    <p className="market-source">{metric === 'aum_usd' ? 'Pool size in USD can change with prices and coverage. Fund flows are unavailable here.' : 'Reported APY is a pool snapshot. Realized returns are unavailable here.'} Source: <a href="https://yields.llama.fi/pools">DefiLlama</a>.</p>
  </section>
}
