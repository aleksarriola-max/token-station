// Pure helpers for the network view. The numbers are computed by graph/xray.py (exported to public/graph.json); nothing is recomputed here.

export interface GNode { id: string; label: string; kind: string; roles?: string[]; name?: string; aum?: number | null; asOf?: string | null }
export interface GEdge { from: string; to: string; type: string; status: string; asOf?: string; source?: string; usd?: number }
export interface Dep { fund: string; aum_usd?: number; exposure_usd?: number; status?: string; asOf?: string; source?: string; share_of_fund_holdings_pct?: number }
export interface Blast {
  node: string; kind: string; dependents: Dep[]; unknown_funds: string[]; unknown_reason: string
  aum_at_stake_usd?: number; share_of_total_aum_pct?: number | null; of_which_unconfirmed_usd?: number; total_aum_usd?: number; unknown_aum_usd?: number; total_exposure_usd?: number
}
export interface Tri { value: unknown; status: string; asOf?: string | null; source?: string | null }
export interface Prov { name: string; status: string; asOf?: string; source?: string }
export interface Anatomy {
  name: string; issuer: string | null; legal: string | null; aum: number | null; aumAsOf: string | null; aumSource: string | null; underlying: string | null
  apy: { v: number; asOf: string; source: string } | null
  chains: Prov[]; agent: Prov[]; custodian: Prov[]; administrator: Prov[]; auditor: Prov[]
  eligibility: { who: string; status: string; asOf?: string; source?: string }[]
  fees: { kind: string; ratePct: number; scope: string | null; status: string; asOf?: string; source?: string }[]
  redemption: Record<string, Tri>; facts: Record<string, Tri>
  holdings: { obligor: string; usd: number; share_pct: number; classes: string[]; asOf: string; source: string }[]
  holdingsTotal: number | null; holdingsAsOf: string | null; wam: number | null
}
export interface GraphData { generatedAt: string; nodes: GNode[]; edges: GEdge[]; blast: Record<string, Blast[]>; anatomy?: Record<string, Anatomy> }

/** Yearly cost in dollars of each ongoing percentage fee for a given holding. Straight multiplication, no assumptions. */
export function feeDrag(fees: Anatomy['fees'], amount: number) {
  return fees.filter(f => f.kind === 'fee_pct').map(f => ({ scope: f.scope, status: f.status, ratePct: f.ratePct, usdPerYear: Math.round(amount * f.ratePct) / 100, source: f.source }))
}

/** First fact whose field starts with the prefix (seed keys carry a hashed scope suffix). */
export const pickFact = (facts: Record<string, Tri>, prefix: string): Tri | null => { const k = Object.keys(facts).find(x => x.startsWith(prefix)); return k ? facts[k] : null }

export const WHO: Record<string, string> = { us_retail: 'US retail investors', us_accredited: 'US accredited investors', us_qualified_purchaser: 'US qualified purchasers', non_us_individual: 'Non-US individuals', non_us_institution: 'Non-US institutions' }

export const money = (x: number) => (x >= 1e9 ? `$${(x / 1e9).toFixed(2)}B` : `$${Math.round(x / 1e6)}M`)

const ROLE_WORD: Record<string, string> = { Custodian: 'custodian', Auditor: 'auditor', Administrator: 'administrator', TransferAgent: 'transfer agent', Chain: 'chain', Obligor: 'issuer of what the funds hold' }
export const roleWord = (k: string) => ROLE_WORD[k] ?? k.toLowerCase()

/** Plain-English sentences for one blast radius. A missing edge is reported as unknown, never as unaffected. */
export function describeBlast(b: Blast): string[] {
  const out: string[] = []
  const names = b.dependents.map(d => d.fund.toUpperCase()).join(', ')
  if (b.aum_at_stake_usd !== undefined) {
    out.push(`It touches ${b.dependents.length} fund${b.dependents.length === 1 ? '' : 's'} (${names}): ${money(b.aum_at_stake_usd)}, ${b.share_of_total_aum_pct}% of the ${money(b.total_aum_usd ?? 0)} the graph can see.`)
    if ((b.of_which_unconfirmed_usd ?? 0) > 0) out.push(`${money(b.of_which_unconfirmed_usd ?? 0)} of that rests on a link the sources have not confirmed.`)
  } else if (b.total_exposure_usd !== undefined) {
    out.push(`The funds hold ${money(b.total_exposure_usd)} of what it issues or sits behind (${names}).`)
  }
  if (b.unknown_funds.length) out.push(`Unknown, not safe: ${b.unknown_funds.map(f => f.toUpperCase()).join(', ')}. ${b.kind === 'Obligor' ? 'The graph has no sourced holdings for' : `The graph has no ${roleWord(b.kind)} link for`} ${b.unknown_funds.length === 1 ? 'it' : 'them'}, so ${b.unknown_funds.length === 1 ? 'it' : 'they'} may or may not depend on this.`)
  return out
}

export type Pt = { x: number; y: number; vx: number; vy: number }

/** One step of a small force layout: repulsion between all nodes, springs along edges, a pull to the centre. Pure given positions. */
export function stepLayout(pts: Pt[], links: [number, number][], w: number, h: number, alpha: number, pointer?: { x: number; y: number } | null, loose = false): void {
  const n = pts.length
  for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
    let dx = pts[j].x - pts[i].x, dy = pts[j].y - pts[i].y
    const d2 = Math.max(dx * dx + dy * dy, 36), d = Math.sqrt(d2)
    const f = (2600 / d2) * alpha
    dx /= d; dy /= d
    pts[i].vx -= dx * f; pts[i].vy -= dy * f; pts[j].vx += dx * f; pts[j].vy += dy * f
  }
  const rest = Math.min(w, h) * (loose ? 0.34 : 0.2), pull = loose ? 0.0007 : 0.004
  for (const [a, b] of links) {
    const dx = pts[b].x - pts[a].x, dy = pts[b].y - pts[a].y, d = Math.max(Math.hypot(dx, dy), 1)
    const f = (d - rest) * 0.02 * alpha
    pts[a].vx += (dx / d) * f; pts[a].vy += (dy / d) * f; pts[b].vx -= (dx / d) * f; pts[b].vy -= (dy / d) * f
  }
  for (const p of pts) {
    p.vx += (w / 2 - p.x) * pull * alpha; p.vy += (h / 2 - p.y) * pull * alpha
    if (pointer) { const dx = p.x - pointer.x, dy = p.y - pointer.y, d = Math.hypot(dx, dy); if (d < 140 && d > 1) { p.vx += (dx / d) * (140 - d) * 0.02; p.vy += (dy / d) * (140 - d) * 0.02 } }
    p.vx *= 0.82; p.vy *= 0.82
    p.x = Math.min(w - 24, Math.max(24, p.x + p.vx)); p.y = Math.min(h - 24, Math.max(24, p.y + p.vy))
  }
}

const short = (s: string) => s.replace(/^The /, '').replace(/ (Corporation|Corp\.|LLP|LLC|Inc\.)$/i, '').replace(/ \(.*\)$/, '')

export interface Chip { id: string; text: string; status: string }
/** Dependency chips for one fund, straight from the graph's edges: custodian, auditor, chains. */
export function fundChips(g: GraphData, fund: string): Chip[] {
  const es = g.edges.filter(e => e.from === fund)
  const chips: Chip[] = []
  for (const [type, word] of [['CUSTODIED_BY', 'custody'], ['AUDITED_BY', 'audit'], ['TRANSFER_AGENT_IS', 'agent']] as const)
    for (const e of es.filter(x => x.type === type)) chips.push({ id: e.to, text: `${word}: ${short(e.to)}`, status: e.status })
  const chains = es.filter(e => e.type === 'ON_CHAIN')
  if (chains.length) chips.push({ id: chains[0].to, text: `${chains.length} chain${chains.length === 1 ? '' : 's'}`, status: chains.every(c => c.status === 'confirmed') ? 'confirmed' : 'unconfirmed' })
  const hold = es.filter(e => e.type === 'HOLDS')
  if (hold.length) chips.push({ id: hold[0].to, text: `${hold.length} issuers held`, status: 'confirmed' })
  return chips
}

/** Short true sentences for the board ticker, taken from the largest blast radii. Nothing is estimated here. */
export function tickerFacts(g: GraphData): string[] {
  const rows = Object.values(g.blast).flat().filter(b => b.aum_at_stake_usd !== undefined && (b.share_of_total_aum_pct ?? 0) > 0)
  rows.sort((a, b) => (b.share_of_total_aum_pct ?? 0) - (a.share_of_total_aum_pct ?? 0))
  const out = rows.slice(0, 3).map(b => `${short(b.node)} (${roleWord(b.kind)}) touches ${b.dependents.length} fund${b.dependents.length === 1 ? '' : 's'}: ${b.share_of_total_aum_pct}% of the size the graph can see`)
  const unconf = rows.find(b => (b.of_which_unconfirmed_usd ?? 0) > 0)
  if (unconf) out.push(`${money(unconf.of_which_unconfirmed_usd ?? 0)} rests on a link not yet confirmed by sources`)
  const unknown = rows[0]?.unknown_funds ?? []
  if (unknown.length) out.push(`No ${roleWord(rows[0].kind)} on record for ${unknown.map(u => u.toUpperCase()).join(', ')}: unknown, not safe`)
  return out
}
