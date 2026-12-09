// Pure helpers for the X-ray page: turn raw fact rows into display lines. No React here.
export interface Fact { field: string; value: string; unit: string | null; scope: string | null; status: 'confirmed' | 'unconfirmed' | 'conflicting'; source_url: string; retrieved_at: string }
export interface Metric { metric: string; value: number; source: string; source_url: string; fetched_at: string }
export interface TwinRow { metric: string; value: number; is_net: number | null; source_url: string; as_of: string }

export const parseVal = (v: string): unknown => { try { return JSON.parse(v) } catch { return v } }

export function show(f: Fact): string {
  const v = parseVal(f.value)
  if (v === null) return 'Not established'
  if (Array.isArray(v)) return v.join(', ')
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

export interface YieldMath { gross: number | null; net: number; convention: string; asOf: string; twin: number; twinAsOf: string; gap: number; line: string }
/** Net-yield arithmetic, only when the product's yield is known to be net and uses the twin's convention. */
export function yieldMath(facts: Fact[], twin: TwinRow[]): YieldMath | null {
  const y = factsFor(facts, 'yield_7d')[0]
  const t = twin.find(r => r.metric === 'sec_yield_30d_pct')
  if (!y || !t) return null
  const p = parseVal(y.value) as { value: number; convention: string; isNet: boolean; asOf: string }
  if (!p || typeof p.value !== 'number' || p.isNet !== true) return null
  const gap = Math.round((p.value - t.value) * 100) / 100
  return { gross: null, net: p.value, convention: p.convention, asOf: p.asOf, twin: t.value, twinAsOf: t.as_of, gap,
    line: `${p.value}% (net, ${p.convention.replace(/_/g, ' ')}) − ${t.value}% (SGOV, net, 30-day SEC) = ${gap > 0 ? '+' : ''}${gap} points` }
}
