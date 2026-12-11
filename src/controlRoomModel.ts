/** Pure helpers for the Control Room exposure gauge. No data is invented here: every value comes from a saved audit. */

export type Alert = { publication: string; date: string; source: string; prior: number; weight: number; maximum: number }
export type WatchedAudit = { id: string; origin: string; target: string; limitBps?: number | null; weight?: number | null; weightPublication?: string | null; alerts?: Alert[]; revisions: number }
export type Position = { fund: string; underlying: string; date: string; source: string; weight_bps: number }

export type GaugeState = 'crossed' | 'above' | 'within' | 'at' | 'unknown'
export type Marker = { kind: 'previous' | 'current'; bps: number; left: number; label: string; row: 0 | 1 }
export type Gauge = { state: GaugeState; limitLeft: 50; limitLabel: string; markers: Marker[]; deltaText: string | null; headline: string }

export const pct = (bps: number) => (bps / 100).toFixed(2) + '%'
const limitText = (bps: number) => `${Number((bps / 100).toFixed(2))}%`

/** Places the saved limit at the centre and the observed weights around it, on a scale wide enough to show both. */
export function gauge(limitBps: number, currentBps: number | null, previousBps: number | null): Gauge {
  const values = [currentBps, previousBps].filter((v): v is number => v != null)
  const half = Math.max(200, ...values.map(v => Math.abs(v - limitBps) * 1.2))
  const left = (v: number) => Math.min(97, Math.max(3, 50 + ((v - limitBps) / half) * 50))
  const markers: Marker[] = []
  if (previousBps != null) markers.push({ kind: 'previous', bps: previousBps, left: left(previousBps), label: pct(previousBps), row: 0 })
  if (currentBps != null) markers.push({ kind: 'current', bps: currentBps, left: left(currentBps), label: pct(currentBps), row: 0 })
  if (markers.length === 2 && Math.abs(markers[0].left - markers[1].left) < 14) markers[0].row = 1
  let state: GaugeState = 'unknown'
  if (currentBps != null) {
    if (currentBps > limitBps) state = previousBps != null && previousBps <= limitBps ? 'crossed' : 'above'
    else state = currentBps === limitBps ? 'at' : 'within'
  }
  const diff = currentBps == null ? null : Math.abs(currentBps - limitBps) / 100
  const deltaText = diff == null ? null : state === 'at' ? 'At your limit'
    : `${diff.toFixed(2)} percentage points ${currentBps! > limitBps ? 'above' : 'below'} your limit`
  const headline = { crossed: 'Exposure limit crossed', above: 'Above your exposure limit', within: 'Within your exposure limit', at: 'At your exposure limit', unknown: 'Exposure unverified' }[state]
  return { state, limitLeft: 50, limitLabel: `${limitText(limitBps)} limit`, markers, deltaText, headline }
}

/** The most recent alert, but only if it still describes the latest approved weight. */
export function currentAlert(item: WatchedAudit): Alert | undefined {
  const latest = [...(item.alerts ?? [])].sort((a, b) => a.date.localeCompare(b.date)).at(-1)
  return latest && item.weight === latest.weight && item.limitBps === latest.maximum &&
    (!item.weightPublication || item.weightPublication === latest.publication) ? latest : undefined
}

export const positionOf = (positions: Position[] | undefined, target: string, origin: string) =>
  positions?.find(p => p.fund === target && p.underlying === origin)

export function currentWeight(item: WatchedAudit, position?: Position): number | null {
  return item.limitBps != null ? item.weight ?? null : position?.weight_bps ?? null
}

/** Previous weight: the alert's prior value, else the position in the revision before the latest one. */
export function previousWeight(item: WatchedAudit, priorPositions?: Position[]): number | null {
  const alert = currentAlert(item)
  if (alert) return alert.prior
  return positionOf(priorPositions, item.target, item.origin)?.weight_bps ?? null
}

/** Which audit the Control Room shows: the one opened, else the first one with a saved limit, else the first. */
export function pickAudit<T extends WatchedAudit>(saved: T[], openId?: string): T | undefined {
  return saved.find(s => s.id === openId) ?? saved.find(s => s.limitBps != null) ?? saved[0]
}

const PUBLISHERS: Record<string, string> = {
  'ondo.finance': 'Ondo Finance', 'franklintempleton.com': 'Franklin Templeton', 'blackrock.com': 'BlackRock',
  'superstate.com': 'Superstate', 'securitize.io': 'Securitize', 'hashnote.com': 'Hashnote', 'circle.com': 'Circle',
}
/** Names the publisher from the source URL's host; unknown hosts are shown as the host itself. */
export function publisher(url: string): string {
  let host = ''
  try { host = new URL(url).hostname.replace(/^www\./, '') } catch { return 'Source' }
  const known = Object.keys(PUBLISHERS).find(d => host === d || host.endsWith('.' + d))
  return known ? PUBLISHERS[known] : host
}

/** Six stops of the homepage rail and the product view each one opens. */
export const STOPS = [
  { id: 'wallet', title: 'Wallet', text: 'Start with the asset or cash you hold.', href: '#/anatomy?fund=buidl', cta: 'Ride a fund end to end' },
  { id: 'eligibility', title: 'Eligibility', text: 'Check the investor profile and documented entry requirements.', href: '#/matrix', cta: 'What changes my answer' },
  { id: 'fund', title: 'Fund', text: 'See which vehicle issues the exposure.', href: '#/compare', cta: 'Compare all six' },
  { id: 'vault', title: 'Vault', text: 'See the documented custodian and shared dependencies.', href: '#/network', cta: 'Open the network' },
  { id: 'holdings', title: 'Holdings', text: 'Follow the underlying positions and their dated sources.', href: '#/anatomy?fund=benji', cta: 'See BENJI positions' },
  { id: 'exit', title: 'Exit', text: 'Inspect redemption terms and open the cost receipt.', href: '#/switch', cta: 'Audit a switch' },
] as const
