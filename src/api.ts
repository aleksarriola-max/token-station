import type { Fact, Metric, TwinRow } from './xray'
export type Persona = 'us_retail' | 'us_accredited' | 'us_qualified_purchaser' | 'non_us_individual' | 'non_us_institution'
export const PERSONAS: { id: Persona; label: string }[] = [
  { id: 'us_retail', label: 'US individual' },
  { id: 'us_accredited', label: 'US accredited' },
  { id: 'us_qualified_purchaser', label: 'US qualified purchaser' },
  { id: 'non_us_individual', label: 'Non-US individual' },
  { id: 'non_us_institution', label: 'Non-US institution' },
]
export interface VerdictDto {
  outcome: 'YES' | 'NO' | 'NO_CLEAR_EDGE' | 'CANNOT_BUY'; headline: string; ruleVersion: string
  reasons: { rule: string; text: string; inputs: Record<string, string | number | boolean | null> }[]
  flags: { code: string; text: string }[]
}
export interface ProductDto { id: string; name: string; issuer: string; symbols: string[] }
export interface ProductDetail { product: ProductDto; verdict: VerdictDto; unconfirmed: string[]; facts: Fact[]; metrics: Metric[]; twin: TwinRow[]; input: { eligibility: string[] } }
export const OUTCOME_LABEL: Record<string, string> = { YES: 'Yes', NO: 'No', NO_CLEAR_EDGE: 'No clear edge', CANNOT_BUY: 'Cannot buy' }
export const usd = (n: number) => '$' + Math.round(n).toLocaleString('en-US')

/** Hash routes: #/?persona=x  or  #/p/<id>?persona=x&lens=3 */
export interface Extras { budget: number | null; collateral: boolean }
export function parseHash(h: string): { id: string | null; persona: Persona; lens: number | null; view: 'compare' | 'changes' | 'matrix' | 'methodology' | 'ride' | 'switch' | 'network' | 'anatomy' | null; budget: number | null; collateral: boolean } {
  const [path, qs = ''] = h.replace(/^#/, '').split('?')
  const q = new URLSearchParams(qs)
  const p = q.get('persona') as Persona | null
  const persona = PERSONAS.some(x => x.id === p) ? (p as Persona) : 'us_retail'
  const m = path.match(/^\/p\/([a-z0-9-]+)/)
  const lens = Number(q.get('lens'))
  const view = path === '/compare' ? 'compare' : path === '/changes' ? 'changes' : path === '/matrix' ? 'matrix' : path === '/methodology' ? 'methodology' : path === '/ride' ? 'ride' : path === '/switch' ? 'switch' : path === '/network' ? 'network' : path === '/anatomy' ? 'anatomy' : null
  const b = Number(q.get('budget'))
  return { id: m ? m[1] : null, persona, lens: lens >= 1 && lens <= 6 ? lens : null, view, budget: Number.isFinite(b) && b > 0 ? Math.round(b) : null, collateral: q.get('collateral') === '1' }
}
/** Budget and the collateral box live in the URL, so a link carries the whole question. */
export const currentExtras = (): Extras => {
  if (typeof location === 'undefined') return { budget: null, collateral: false }
  const { budget, collateral } = parseHash(location.hash)
  return { budget, collateral }
}
const extraQs = (e: Extras) => (e.budget ? `&budget=${e.budget}` : '') + (e.collateral ? '&collateral=1' : '')
export const hashFor = (id: string | null, persona: Persona, lens?: number | null, extras: Extras = currentExtras()) =>
  `#/${id ? 'p/' + id : ''}?persona=${persona}${lens ? '&lens=' + lens : ''}${extraQs(extras)}`
export const viewHash = (view: 'compare' | 'changes' | 'matrix' | 'methodology' | 'ride' | 'switch' | 'network' | 'anatomy', persona: Persona, extras: Extras = currentExtras()) => `#/${view}?persona=${persona}${extraQs(extras)}`
export const apiQuery = (persona: Persona, e: Extras) => `persona=${persona}${extraQs(e)}`
