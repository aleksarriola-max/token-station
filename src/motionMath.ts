const GLYPHS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'

export function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
}

/** Settle schedule for a split-flap word: character i stops flipping at frame start + i. Pure, for tests. */
export function flapFrame(target: string, frame: number, start: number, rnd: () => number = Math.random): string {
  return [...target].map((ch, i) => (ch === ' ' || frame >= start + i ? ch : GLYPHS[Math.floor(rnd() * GLYPHS.length)])).join('')
}

export const STOPS = [
  { id: 'R1', name: 'Allowed to buy?' },
  { id: 'R2', name: 'Meets minimum?' },
  { id: 'R3', name: 'Cost with no benefit?' },
  { id: 'R4', name: 'Institution benefit?' },
  { id: 'R5', name: 'Registered fund?' },
  { id: 'R6', name: 'No clear edge' },
]

/** Index of the stop where the verdict was decided, from a rule id like 'R3_COST_NO_BENEFIT'. */
export function decidingStop(rule: string | undefined): number {
  const i = STOPS.findIndex(s => rule?.startsWith(s.id + '_'))
  return i < 0 ? STOPS.length - 1 : i
}

/** 0 → 1 while a tall section scrolls past its sticky stage. Pure, for tests. */
export function sectionProgress(top: number, height: number, viewport: number): number {
  const run = height - viewport
  return run <= 0 ? 1 : Math.max(0, Math.min(1, -top / run))
}
