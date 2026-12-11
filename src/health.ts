// Turns the /api/health payload into one honest sentence about how fresh the numbers are.
export interface Health {
  lastRun: { ran_at: string; ok: number; rows: number; error: string | null } | null
  latestMetricAt: string | null
  latestFactAt: string | null
  currentFacts: number
  sources?: { defillama: string | null; holders: string | null; treasury: string | null }
}
export interface Freshness { level: 'ok' | 'warn' | 'none'; text: string }
export const STALE_HOURS = 36

const day = (iso: string) => iso.slice(0, 10)

export function freshness(h: Health, now: Date): Freshness {
  const facts = h.latestFactAt ? ` Facts last checked ${day(h.latestFactAt)}.` : ''
  if (h.lastRun && h.lastRun.ok === 0)
    return { level: 'warn', text: `The last daily refresh (${day(h.lastRun.ran_at)}) failed, so sizes, yields and holder counts may be out of date.${facts}` }
  if (h.lastRun?.error && /^(?:partial: )?(?:Error: )?Blockscout [\s\S]*429/.test(h.lastRun.error) && !h.lastRun.error.split(';').some(part => !/Blockscout .*429/.test(part)))
    return { level: 'warn', text: `Market refresh ${day(h.lastRun.ran_at)}: Blockscout rate-limited holder counts. See each source for its last successful update.${facts}` }
  if (h.lastRun && h.lastRun.ok === 1 && h.lastRun.error)
    return { level: 'warn', text: `The ${day(h.lastRun.ran_at)} refresh was partial: ${h.lastRun.error.replace(/^partial: /, '').replace(/Error: /g, '')}.${facts}` }
  if (!h.latestMetricAt)
    return { level: 'none', text: `Sizes, yields and holder counts have not been fetched yet; the first daily refresh runs at 06:00 ET.${facts}` }
  const ageH = (now.getTime() - new Date(h.latestMetricAt).getTime()) / 3_600_000
  if (ageH > STALE_HOURS)
    return { level: 'warn', text: `Sizes, yields and holder counts were last refreshed ${day(h.latestMetricAt)}, more than a day and a half ago.${facts}` }
  return { level: 'ok', text: `Sizes, yields and holder counts refreshed ${day(h.latestMetricAt)} (daily, 06:00 ET).${facts}` }
}

export interface SourceRow { key: string; label: string; lastGood: string | null; level: 'ok' | 'warn' | 'none'; text: string }
/** Treasury publishes on business days only, so it gets 5 days before it counts as stale. */
const LIMITS: Record<string, number> = { defillama: STALE_HOURS, holders: STALE_HOURS, treasury: 120 }
const LABELS: Record<string, string> = { defillama: 'Size and APY (DefiLlama)', holders: 'Ethereum holders (Blockscout)', treasury: 'Treasury bill rates (U.S. Treasury)' }

export function sourceStatus(h: Health, now: Date): SourceRow[] {
  const src = h.sources
  return Object.keys(LABELS).map(key => {
    const t = src ? (src as Record<string, string | null>)[key] : null
    const label = LABELS[key]
    if (!t) return { key, label, lastGood: null, level: 'none' as const, text: 'No successful fetch yet' }
    const hours = (now.getTime() - new Date(t.length === 10 ? t + 'T23:59:59Z' : t).getTime()) / 3_600_000
    const stale = hours > LIMITS[key]
    return { key, label, lastGood: day(t), level: stale ? 'warn' as const : 'ok' as const, text: `Last good ${day(t)}${stale ? ', older than expected' : ''}` }
  })
}
