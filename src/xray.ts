// Pure helpers for the X-ray page: turn raw fact rows into display lines. No React here.
export interface Fact { field: string; value: string; unit: string | null; scope: string | null; status: 'confirmed' | 'unconfirmed' | 'conflicting'; source_url: string; retrieved_at: string }
export interface Metric { metric: string; value: number; source: string; source_url: string; fetched_at: string }
export interface TwinRow { metric: string; value: number; is_net: number | null; source_url: string; as_of: string }

export const INSTITUTION = ['us_qualified_purchaser', 'non_us_institution']
const PERSONA_NAMES: Record<string, string> = { us_retail: 'US individual', us_accredited: 'US accredited', us_qualified_purchaser: 'US qualified purchaser', non_us_individual: 'Non-US individual', non_us_institution: 'Non-US institution' }
const FIELD_NAMES: Record<string, string> = { min_out_usd: 'minimum to sell', min_in_usd: 'minimum to buy', redemption_route: 'redemption route', redemption_route_standard: 'standard redemption route', circle_usdc_offramp: 'Circle USDC off-ramp', fee_waiver_note: 'fee waiver', yield_7d: 'reported yield', fee_pct: 'fee', eligibility: 'eligible buyers', redeem_24x7: '24/7 redemption', collateral_accepted: 'collateral use', settlement_speed: 'cash-back time', redemption_cutoff: 'order cutoff', redemption_limit: 'redemption limits' }
export const fieldLabel = (f: string) => FIELD_NAMES[f] ?? f.replace(/_/g, ' ')
export const parseVal = (v: string): unknown => { try { return JSON.parse(v) } catch { return v } }

export function show(f: Fact): string {
  const v = parseVal(f.value)
  if (v === null) return 'Not established'
  if (Array.isArray(v)) return f.field === 'eligibility' ? v.map(x => PERSONA_NAMES[String(x)] ?? String(x)).join(', ') : v.join(', ')
  if (typeof v === 'boolean') return v ? 'Yes' : 'No'
  if (typeof v === 'number') {
    if (f.unit === 'USD') return '$' + v.toLocaleString('en-US')
    if (f.unit?.startsWith('pct')) return v + '%' + (f.unit === 'pct/yr' ? ' per year' : f.unit === 'pct of yield' ? ' of yield' : '')
    return String(v)
  }
  if (typeof v === 'object') {
    const o = v as { value?: number }
    return typeof o.value === 'number' ? o.value + '%' : JSON.stringify(v)
  }
  return String(v)
}

export const host = (u: string) => { try { return new URL(u).host.replace(/^www\./, '') } catch { return u } }

export function factsFor(facts: Fact[], field: string): Fact[] { return facts.filter(f => f.field === field) }

/** Fee multiple vs. the twin: highest headline fee divided by the twin's expense ratio. */
export function feeMultiple(facts: Fact[], twinExpense: number | undefined): number | null {
  const fees = factsFor(facts, 'fee_pct').map(f => parseVal(f.value)).filter((x): x is number => typeof x === 'number')
  if (!fees.length || !twinExpense) return null
  return Math.round((Math.max(...fees) / twinExpense) * 10) / 10
}

export interface YieldMath { net: number; convention: string; asOf: string; twin: number; twinAsOf: string; comparable: boolean; gap: number | null; line: string }
/** Net-yield arithmetic. The gap is computed only when the yield is net AND uses the twin's convention (same rule as the verdict engine). */
export function yieldMath(facts: Fact[], twin: TwinRow[]): YieldMath | null {
  const y = factsFor(facts, 'yield_7d')[0]
  const t = twin.find(r => r.metric === 'sec_yield_30d_pct')
  if (!y || !t) return null
  const p = parseVal(y.value) as { value: number; convention: string; isNet: boolean | null; asOf: string }
  if (!p || typeof p.value !== 'number' || p.isNet !== true) return null
  const conv = p.convention.replace(/_/g, ' ')
  const comparable = p.convention === 'sec_30d' && t.is_net === 1
  if (!comparable) {
    return { net: p.value, convention: p.convention, asOf: p.asOf, twin: t.value, twinAsOf: t.as_of, comparable, gap: null,
      line: `${p.value}% (net, ${conv}) and SGOV ${t.value}% (net, 30-day SEC) are measured differently, so no gap is computed.` }
  }
  const gap = Math.round((p.value - t.value) * 100) / 100
  return { net: p.value, convention: p.convention, asOf: p.asOf, twin: t.value, twinAsOf: t.as_of, comparable, gap,
    line: `${p.value}% (net, ${conv}) − ${t.value}% (SGOV, net, 30-day SEC) = ${gap > 0 ? '+' : ''}${gap} points` }
}

export interface ProvRow { input: string; value: string; status: Fact['status'] | 'metric' | 'missing'; source_url: string | null; date: string | null }
const PROV_FIELDS: [string, string][] = [
  ['Eligible buyers', 'eligibility'], ['Minimum to enter', 'min_in_usd'], ['Fee', 'fee_pct'], ['24/7 redemption', 'redeem_24x7'],
  ['Collateral use', 'collateral_accepted'], ['Registered fund on-chain', 'registered_fund_on_chain'],
  ['Business days only', 'redemption_business_days_only'], ['Reported yield', 'yield_7d'],
]
/** Every input the verdict can read, with where it came from. Missing inputs are listed as missing, never guessed. */
export function provenance(facts: Fact[], metrics: Metric[]): ProvRow[] {
  const rows: ProvRow[] = []
  for (const [input, field] of PROV_FIELDS) {
    const fs = factsFor(facts, field)
    if (!fs.length) rows.push({ input, value: 'Not established', status: 'missing', source_url: null, date: null })
    for (const f of fs) rows.push({ input: input + (f.scope ? ` (${f.scope})` : ''), value: show(f), status: f.status, source_url: f.source_url, date: f.retrieved_at.slice(0, 10) })
  }
  const h = metrics.find(m => m.metric === 'holders')
  rows.push(h ? { input: 'Holders', value: Math.round(h.value).toLocaleString('en-US'), status: 'metric', source_url: h.source_url, date: h.fetched_at.slice(0, 10) }
    : { input: 'Holders', value: 'Not established', status: 'missing', source_url: null, date: null })
  return rows
}

/** Yearly fee on an amount, for the product and for the plain ETF. Illustration only: ignores yield and trading costs. */
export function feeDrag(amount: number, feePct: number, twinPct: number): { product: number; twin: number; extra: number } {
  const r = (x: number) => Math.round(x)
  const product = r((amount * feePct) / 100), twin = r((amount * twinPct) / 100)
  return { product, twin, extra: product - twin }
}

export const MIN_HISTORY_POINTS = 3
/** SVG polyline points for a small trend line. Needs at least two values; flat series draw mid-height. */
export function sparkPoints(values: number[], w: number, h: number, pad = 4): string {
  if (values.length < 2) return ''
  const min = Math.min(...values), max = Math.max(...values), span = max - min
  return values.map((v, i) => {
    const x = pad + (i * (w - 2 * pad)) / (values.length - 1)
    const y = span === 0 ? h / 2 : h - pad - ((v - min) * (h - 2 * pad)) / span
    return `${Math.round(x * 10) / 10},${Math.round(y * 10) / 10}`
  }).join(' ')
}

/** What a constant yield gap would be worth on an amount over whole years. Simple (no compounding); the gap itself moves with rates. */
export function gapOverYears(amount: number, gapPts: number, years: number[]): { years: number; dollars: number }[] {
  return years.map(y => ({ years: y, dollars: Math.round((amount * gapPts * y) / 100) }))
}

/** One line per verdict rule: what it checks and what would change the answer. Shown under every verdict. */
export const RULE_INFO: Record<string, { checks: string; changes: string }> = {
  R1_ELIGIBILITY: { checks: 'Whether your investor type is allowed to buy this product at all.', changes: 'A different investor type, or the issuer opening the product to more buyers.' },
  R2_MINIMUM: { checks: 'Whether your amount meets the product minimum.', changes: 'A larger amount, or a lower minimum.' },
  R3_COST_NO_BENEFIT: { checks: 'Whether the product costs more than SGOV without a verified benefit and without a higher comparable yield.', changes: 'A verified benefit (24/7 redemption, collateral use, registered fund on-chain) or a lower fee.' },
  R4_YES_INSTITUTION: { checks: 'For institutions that need 24/7 collateral: the product has verified collateral use or verified 24/7 redemption.', changes: 'Unticking the collateral box, or both benefits losing their verification.' },
  R5_YES_RETAIL: { checks: 'For individuals: the product is a registered fund held on-chain.', changes: 'The registration status changing.' },
  R6_DEFAULT: { checks: 'None of the rules above found a clear reason to choose or avoid the product.', changes: 'A verified benefit, a comparable higher yield, or a lower fee.' },
}

export type FactStatus = 'confirmed' | 'unconfirmed' | 'conflicting'
/** Status as symbol + word, so meaning never rests on colour alone. */
export const STATUS_MARK: Record<FactStatus, { symbol: string; label: string; help: string }> = {
  confirmed: { symbol: '✓', label: 'confirmed', help: 'Read from the issuer or another primary source.' },
  unconfirmed: { symbol: '?', label: 'unconfirmed', help: 'Seen only on a third-party page, or not re-checked.' },
  conflicting: { symbol: '⚠', label: 'conflicting', help: 'Sources disagree; the value shown is the best-supported one.' },
}
/** Oldest retrieval date among inputs that have a source. Null when no input has one. */
export function oldestInput(rows: { date: string | null }[]): string | null {
  const ds = rows.map(r => r.date).filter((d): d is string => !!d).sort()
  return ds[0] ?? null
}

/** 'R6_DEFAULT' -> 'Rule 6'. The full id stays in the rules explainer. */
export const ruleNo = (rule: string) => { const m = /^R(\d)/.exec(rule); return m ? `Rule ${m[1]}` : rule }

/** Plain names for the flag codes the engine can raise. */
export const FLAG_LABEL: Record<string, string> = {
  LOW_HOLDERS: 'Few holders', BUSINESS_DAYS_ONLY: 'Business days only', STALE_DATA: 'Stale data',
  SOURCES_DISAGREE: 'Sources disagree', YIELD_NOT_COMPARABLE: 'Yield not comparable',
}

/** A stored value as words: lists joined, strings unquoted, booleans as yes/no, null as not established. */
export function plainValue(v: unknown): string {
  if (v === null || v === undefined || v === '') return 'not established'
  if (Array.isArray(v)) return v.map(plainValue).join(', ')
  if (typeof v === 'boolean') return v ? 'yes' : 'no'
  if (typeof v === 'object') return Object.entries(v as Record<string, unknown>).map(([k, x]) => `${k.replace(/_/g, ' ')}: ${plainValue(x)}`).join('; ')
  return String(v)
}

const INPUT_NAMES: Record<string, [string, (v: number) => string]> = {
  minInUsd: ['minimum to buy', v => '$' + v.toLocaleString('en-US')], budgetUsd: ['your amount', v => '$' + v.toLocaleString('en-US')],
  feePct: ['fee', v => `${v}% a year`], twinFeePct: ['SGOV fee', v => `${v}% a year`], productYieldPct: ['net yield', v => `${v}%`], twinYieldPct: ['SGOV yield', v => `${v}%`],
  holders: ['holders', v => v.toLocaleString('en-US')],
}
/** Rule inputs as a plain sentence fragment, e.g. "minimum to buy: $100,000, fee: not established". */
export function plainInputs(inputs: Record<string, unknown>): string {
  const parts = Object.entries(inputs).map(([k, v]) => {
    const n = INPUT_NAMES[k]
    const label = n ? n[0] : k.replace(/([A-Z])/g, ' $1').replace(/_/g, ' ').toLowerCase().trim()
    const val = n && typeof v === 'number' ? n[1](v) : plainValue(v)
    return `${label}: ${val}`
  })
  return parts.join(', ') || 'none'
}
