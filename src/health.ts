// Turns the /api/health payload into one honest sentence about how fresh the numbers are.
export interface Health {
  lastRun: { ran_at: string; ok: number; rows: number; error: string | null } | null
  latestMetricAt: string | null
  latestFactAt: string | null
  currentFacts: number
}
export interface Freshness { level: 'ok' | 'warn' | 'none'; text: string }
export const STALE_HOURS = 36

const day = (iso: string) => iso.slice(0, 10)

export function freshness(h: Health, now: Date): Freshness {
  const facts = h.latestFactAt ? ` Facts last checked ${day(h.latestFactAt)}.` : ''
  if (h.lastRun && h.lastRun.ok === 0)
    return { level: 'warn', text: `The last daily refresh (${day(h.lastRun.ran_at)}) failed, so sizes, yields and holder counts may be out of date.${facts}` }
  if (h.lastRun && h.lastRun.ok === 1 && h.lastRun.error)
    return { level: 'warn', text: `The ${day(h.lastRun.ran_at)} refresh was partial: ${h.lastRun.error.replace(/^partial: /, '')}.${facts}` }
  if (!h.latestMetricAt)
    return { level: 'none', text: `Sizes, yields and holder counts have not been fetched yet; the first daily refresh runs at 06:00 ET.${facts}` }
  const ageH = (now.getTime() - new Date(h.latestMetricAt).getTime()) / 3_600_000
  if (ageH > STALE_HOURS)
    return { level: 'warn', text: `Sizes, yields and holder counts were last refreshed ${day(h.latestMetricAt)}, more than a day and a half ago.${facts}` }
  return { level: 'ok', text: `Sizes, yields and holder counts refreshed ${day(h.latestMetricAt)} (daily, 06:00 ET).${facts}` }
}
