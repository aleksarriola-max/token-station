import { useEffect, useState } from 'react'

const GLYPHS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'

export function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
}

/** Settle schedule for a split-flap word: character i stops flipping at frame start + i. Pure, for tests. */
export function flapFrame(target: string, frame: number, start: number, rnd: () => number = Math.random): string {
  return [...target].map((ch, i) => (ch === ' ' || frame >= start + i ? ch : GLYPHS[Math.floor(rnd() * GLYPHS.length)])).join('')
}

/**
 * Text that flips through letters and settles, like a station departures board.
 * Runs when the text changes (first load, or a new investor type), never on a loop.
 * Screen readers get the final text only.
 */
export function SplitFlap({ text, delay = 0 }: { text: string; delay?: number }) {
  const [shown, setShown] = useState(text)
  useEffect(() => {
    if (prefersReducedMotion()) { setShown(text); return }
    let frame = 0
    const start = 4 + delay
    const end = start + text.length
    const id = window.setInterval(() => {
      frame++
      setShown(flapFrame(text, frame, start))
      if (frame >= end) window.clearInterval(id)
    }, 38)
    return () => window.clearInterval(id)
  }, [text, delay])
  return <span className="flap"><span aria-hidden="true">{shown}</span><span className="sr">{text}</span></span>
}

const STOPS = [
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

/**
 * The six rules drawn as a train line. A marker travels from the first stop and halts
 * where the verdict was decided; stops after it are greyed out because they never ran.
 */
export function RuleLine({ rule, outcome }: { rule: string | undefined; outcome: string }) {
  const stop = decidingStop(rule)
  const [at, setAt] = useState(prefersReducedMotion() ? stop : 0)
  useEffect(() => {
    if (prefersReducedMotion()) { setAt(stop); return }
    setAt(0)
    let i = 0
    const id = window.setInterval(() => { i++; setAt(Math.min(i, stop)); if (i >= stop) window.clearInterval(id) }, 260)
    return () => window.clearInterval(id)
  }, [stop, rule])
  const W = 640, gap = W / (STOPS.length - 1) * 0.92, x0 = 24
  const x = (i: number) => x0 + i * gap
  return (
    <figure className="ruleline">
      <svg viewBox={`0 0 ${W + 30} 92`} role="img" aria-label={`The rules run in order. This verdict was decided at ${STOPS[stop].id}: ${STOPS[stop].name}`}>
        <line x1={x(0)} y1="30" x2={x(STOPS.length - 1)} y2="30" className="track-off" />
        <line x1={x(0)} y1="30" x2={x(at)} y2="30" className="track-on" />
        {STOPS.map((s, i) => (
          <g key={s.id} className={i < at ? 'stop passed' : i === at ? `stop here ${i === stop ? outcome : ''}` : 'stop ahead'}>
            <circle cx={x(i)} cy="30" r={i === stop && at === stop ? 11 : 7} />
            <text x={x(i)} y="62" textAnchor="middle" className="sid">{s.id}</text>
            <text x={x(i)} y="80" textAnchor="middle" className="sname">{s.name}</text>
          </g>
        ))}
      </svg>
    </figure>
  )
}
