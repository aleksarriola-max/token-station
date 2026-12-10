// Turns database rows into engine inputs. Pure: no network, no clock (callers pass `now`).
import type { Persona, ProductInput, YieldFact } from './types'

export interface FactRow {
  product_id: string
  field: string
  value: string // JSON text
  scope: string | null
  status: 'confirmed' | 'unconfirmed' | 'conflicting'
  source_url: string
  retrieved_at: string
}
export interface MetricRowDb { product_id: string; metric: string; value: number; fetched_at: string }
export interface TwinMetricRow { metric: string; value: number; is_net: number | null; as_of: string }

const PERSONAS: Persona[] = ['us_retail', 'us_accredited', 'us_qualified_purchaser', 'non_us_individual', 'non_us_institution']
export const STALE_AFTER_HOURS = 72
const KEY_FIELDS = ['eligibility', 'fee_pct', 'min_in_usd', 'min_out_usd', 'redemption_route']

function parse(v: string): unknown { try { return JSON.parse(v) } catch { return null } }

export function twinYieldFrom(rows: TwinMetricRow[]): YieldFact | null {
  const r = rows.find(x => x.metric === 'sec_yield_30d_pct')
  return r ? { value: r.value, convention: 'sec_30d', isNet: r.is_net === null ? null : r.is_net === 1, asOf: r.as_of } : null
}

export function toProductInput(
  id: string, facts: FactRow[], metrics: MetricRowDb[], twinYield: YieldFact | null, now: Date,
): { input: ProductInput; unconfirmed: string[] } {
  const mine = facts.filter(f => f.product_id === id)
  const of = (field: string) => mine.filter(f => f.field === field)
  const nums = (rows: FactRow[]) => rows.map(f => parse(f.value))
    .filter((x): x is number => typeof x === 'number' && Number.isFinite(x))
  const confirmed = (field: string) => of(field).filter(f => f.status === 'confirmed')
  const flag = (field: string) => of(field).some(f => parse(f.value) === true && f.status === 'confirmed')
  const maxOf = (a: number[]) => (a.length ? Math.max(...a) : null)

  const elig = of('eligibility').flatMap(f => { const p = parse(f.value); return Array.isArray(p) ? p : [] })
    .filter((p): p is Persona => PERSONAS.includes(p as Persona))

  const myMetrics = metrics.filter(m => m.product_id === id)
  const latest = (metric: string) => myMetrics.filter(m => m.metric === metric).sort((a, b) => b.fetched_at.localeCompare(a.fetched_at))[0]
  const newest = myMetrics.map(m => m.fetched_at).sort().pop()
  const dataStale = newest ? (now.getTime() - new Date(newest).getTime()) / 36e5 > STALE_AFTER_HOURS : false

  let yieldFact: YieldFact | null = null
  const apy7 = latest('apy_7d')
  const yf = of('yield_7d')[0]
  if (apy7) yieldFact = { value: apy7.value, convention: 'apy_7d', isNet: null, asOf: apy7.fetched_at.slice(0, 10) }
  else if (yf) { const p = parse(yf.value) as YieldFact | null; if (p && typeof p.value === 'number') yieldFact = p }

  const holders = latest('holders')
  const unconfirmed = [...new Set(mine.filter(f => f.status !== 'confirmed').map(f => f.field))]

  const input: ProductInput = {
    id,
    eligibility: [...new Set(elig)],
    minInUsd: maxOf(nums(confirmed('min_in_usd'))),
    minOutUsd: maxOf(nums(confirmed('min_out_usd'))),
    feePct: maxOf(nums(of('fee_pct'))), // highest share-class fee: the conservative reading
    yield: yieldFact,
    twinYield,
    holders: holders ? holders.value : null,
    redeem24x7: of('redeem_24x7').some(f => f.status === 'confirmed') ? flag('redeem_24x7') : null,
    collateralAccepted: of('collateral_accepted').some(f => f.status === 'confirmed') ? flag('collateral_accepted') : null,
    registeredFundOnChain: flag('registered_fund_on_chain'),
    redemptionBusinessDaysOnly: flag('redemption_business_days_only'),
    dataStale,
    sourcesDisagree: mine.some(f => f.status === 'conflicting' && KEY_FIELDS.includes(f.field)),
  }
  return { input, unconfirmed }
}
