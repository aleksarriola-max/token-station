import { useEffect, useRef, useState, type ReactNode, type RefObject } from 'react'
import { OUTCOME_LABEL, PERSONAS, hashFor, type Extras, type Persona, type ProductDto, type VerdictDto } from './api'
import { STATUS_MARK, fieldLabel, host, show, type Fact, type FactStatus } from './xray'
import { prefersReducedMotion } from './motion'
import { GraphCanvas, useGraph } from './GraphView'

type Row = { product: ProductDto; verdict: VerdictDto }
export const clamp = (x: number) => Math.max(0, Math.min(1, x))
export const seg = (p: number, a: number, b: number) => clamp((p - a) / (b - a))
export const easeOut = (x: number) => 1 - (1 - x) ** 3

/** 0 → 1 while a tall section scrolls past its sticky stage. Pure, for tests. */
export function sectionProgress(top: number, height: number, viewport: number): number {
  const run = height - viewport
  return run <= 0 ? 1 : clamp(-top / run)
}

export function useProgress(ref: RefObject<HTMLElement | null>): number {
  const [p, setP] = useState(prefersReducedMotion() ? 1 : 0)
  useEffect(() => {
    if (prefersReducedMotion()) return
    let raf = 0
    const tick = () => { raf = 0; const el = ref.current; if (el) { const r = el.getBoundingClientRect(); setP(sectionProgress(r.top, r.height, window.innerHeight)) } }
    const on = () => { if (!raf) raf = requestAnimationFrame(tick) }
    tick(); window.addEventListener('scroll', on, { passive: true }); window.addEventListener('resize', on)
    return () => { window.removeEventListener('scroll', on); window.removeEventListener('resize', on); if (raf) cancelAnimationFrame(raf) }
  }, [ref])
  return p
}

/** A passing train covers the screen at the end of a chapter and pulls away at the start of the next. */
function Wipe({ p, enter, exit }: { p: number; enter: boolean; exit: boolean }) {
  const inX = enter ? -110 * easeOut(seg(p, 0, 0.12)) : -110 // 0 → -110: leaves to the left
  const outX = exit ? 110 * (1 - easeOut(seg(p, 0.86, 1))) : 110 // 110 → 0: arrives from the right
  const x = enter && p < 0.12 ? inX : outX
  if (x <= -109 || x >= 109) return null
  return <div className="wipe" aria-hidden="true" style={{ transform: `translateX(${x}%)` }}><span /><span /><span /><span /><span /></div>
}

function Chapter({ id, screens, word, enter = true, exit = true, children }: { id: string; screens: number; word?: string; enter?: boolean; exit?: boolean; children: (p: number) => ReactNode }) {
  const ref = useRef<HTMLElement>(null)
  const p = useProgress(ref)
  return (
    <section id={id} ref={ref} className="ch" style={{ height: `${screens * 100}vh` }}>
      <div className="stage">
        {word && <div className="ghost" aria-hidden="true" style={{ transform: `translateX(${20 - p * 60}%)` }}>{word}</div>}
        {children(p)}
        {!prefersReducedMotion() && <Wipe p={p} enter={enter} exit={exit} />}
      </div>
    </section>
  )
}

const CHAPTERS = [{ id: 'ride-ticket', name: 'Your ticket' }, { id: 'ride-rules', name: 'The rules' }, { id: 'ride-tags', name: 'The tags' }, { id: 'board', name: 'The board' }]

/** Fixed train line at the side: one stop per chapter, a marker that follows the scroll. */
function Rail() {
  const [state, setState] = useState({ p: 0, at: 0 })
  useEffect(() => {
    const on = () => {
      const tops = CHAPTERS.map(c => document.getElementById(c.id)?.getBoundingClientRect().top ?? 0)
      const at = Math.max(0, tops.reduce((acc, t, i) => (t <= window.innerHeight * 0.5 ? i : acc), 0))
      const max = document.documentElement.scrollHeight - window.innerHeight
      const started = (document.getElementById(CHAPTERS[0].id)?.getBoundingClientRect().top ?? 0) <= window.innerHeight * 0.5
      setState({ p: max > 0 ? clamp(window.scrollY / max) : 0, at: started ? at : -1 })
    }
    on(); window.addEventListener('scroll', on, { passive: true }); return () => window.removeEventListener('scroll', on)
  }, [])
  return (
    <nav className={`rail ${state.at < 0 || state.at === CHAPTERS.length - 1 ? 'gone' : ''}`} aria-label="Chapters">
      <div className="rail-line"><div className="rail-fill" style={{ height: `${state.p * 100}%` }} /></div>
      <ol>{CHAPTERS.map((c, i) => <li key={c.id} className={i < state.at ? 'passed' : i === state.at ? 'here' : ''}><a href={`#/ride`} onClick={e => { e.preventDefault(); document.getElementById(c.id)?.scrollIntoView({ behavior: prefersReducedMotion() ? 'auto' : 'smooth' }) }}>{c.name}</a></li>)}</ol>
    </nav>
  )
}

const STOPS = [['R1', 'Allowed?'], ['R2', 'Minimum?'], ['R3', 'Cost, no benefit?'], ['R4', 'Institution benefit?'], ['R5', 'Registered fund?'], ['R6', 'No clear edge']]

export function Ride({ persona, extras, embedded = false }: { persona: Persona; extras: Extras; embedded?: boolean }) {
  const graph = useGraph()
  const [rows, setRows] = useState<Partial<Record<Persona, Row[]>> | null>(null)
  const [example, setExample] = useState<Row | null>(null)
  const [tags, setTags] = useState<(Fact & { product_id: string })[]>([])
  useEffect(() => {
    Promise.all(PERSONAS.map(p => fetch(`/api/verdicts?persona=${p.id}`).then(r => r.json()).then((x: Row[]) => [p.id, x] as const)))
      .then(pairs => setRows(Object.fromEntries(pairs))).catch(() => setRows({}))
    fetch('/api/verdicts?persona=non_us_institution&collateral=1').then(r => r.json()).then((x: Row[]) => setExample(x.find(r => r.verdict.outcome === 'YES') ?? x[0] ?? null)).catch(() => {})
    fetch('/api/facts').then(r => r.json()).then((fs: (Fact & { product_id: string })[]) => {
      const pick = (s: FactStatus) => fs.find(f => f.status === s && show(f).length < 44 && show(f) !== 'Not established')
      setTags((['confirmed', 'unconfirmed', 'conflicting'] as FactStatus[]).map(pick).filter((f): f is Fact & { product_id: string } => !!f))
    }).catch(() => {})
  }, [])

  const products = rows?.[PERSONAS[0].id]?.map(r => r.product) ?? []
  const decide = example ? Math.max(0, STOPS.findIndex(s => example.verdict.reasons[0]?.rule.startsWith(s[0] + '_'))) : 5

  return (
    <div className="ride">
      <Rail />

      <Chapter id="ride-open" screens={1.7} enter={false}>{p => {
        const k = easeOut(seg(p, 0, 0.8))
        return (
          <div className="portal" style={{ ['--k' as string]: k }}>
            {graph && <div className="portal-graph" style={{ opacity: 1 - seg(p, 0.5, 0.9) }}><GraphCanvas data={graph} mode="ambient" /></div>}
            <div className="portal-frame" />
            <h1 className="ride-title" style={{ transform: `scale(${1 + k * 1.6})`, opacity: 1 - seg(p, 0.6, 0.95) }}>Token<br />Station</h1>
            <p className="ride-cue" style={{ opacity: 1 - seg(p, 0, 0.2) }}>Scroll to board<br /><a href="#board" onClick={e => { e.preventDefault(); document.getElementById('board')?.scrollIntoView() }}>Skip to the departures board</a></p>
          </div>
        )
      }}</Chapter>

      <Chapter id="ride-ticket" screens={4} word="Passenger">{p => {
        const idx = Math.min(PERSONAS.length - 1, Math.floor(seg(p, 0.1, 0.95) * PERSONAS.length))
        const who = PERSONAS[idx]
        const list = rows?.[who.id] ?? []
        const inT = easeOut(seg(p, 0, 0.12))
        return (
          <div className="scene">
            <h2 className="big" style={{ opacity: inT, transform: `translateY(${(1 - inT) * 40}px)` }}>Who are you?</h2>
            <p className="lede">Most of these funds only let certain investors through the gate. Keep scrolling to change passenger.</p>
            <div className="ticket" style={{ transform: `translateX(${(1 - inT) * -120}%) rotate(${(1 - inT) * -6}deg)` }}>
              <span className="t-k">Passenger</span><strong key={who.id} className="t-who">{who.label}</strong>
              <span className="t-stub">Admit one<b>{idx + 1}/5</b></span>
            </div>
            <ul className="gates">{products.map(pr => {
              const v = list.find(r => r.product.id === pr.id)?.verdict
              const open = !!v && v.outcome !== 'CANNOT_BUY'
              return <li key={pr.id} className={open ? 'open' : ''}><span className="bar" /><b>{pr.symbols[0]}</b><small>{v ? OUTCOME_LABEL[v.outcome] : '…'}</small></li>
            })}</ul>
          </div>
        )
      }}</Chapter>

      <Chapter id="ride-rules" screens={4} word="Rule line">{p => {
        const run = seg(p, 0.1, 0.8)
        const pos = easeOut(run) * decide
        const arrived = run >= 1
        return (
          <div className="scene">
            <h2 className="big">Six rules. One line.</h2>
            <p className="lede">{example ? `${example.product.symbols[0]}, for a non-US institution that needs 24/7 collateral.` : 'Loading an example…'} The first rule that matches decides; the rest never run.</p>
            <div className="line">
              <div className="track" />
              {STOPS.map(([id, name], i) => {
                const passed = pos > i + 0.05 && !(arrived && i === decide)
                const here = arrived && i === decide
                return <div key={id} className={`stop ${passed ? 'passed' : ''} ${here ? 'here' : ''} ${i > decide ? 'never' : ''}`} style={{ left: `${(i / 5) * 100}%` }}>
                  <span className="sign">{here ? (example ? OUTCOME_LABEL[example.verdict.outcome] : id) : passed ? 'Pass' : id}</span><span className="pole" /><small>{name}</small>
                </div>
              })}
              <div className="train" style={{ left: `${(pos / 5) * 100}%` }} aria-hidden="true"><i /><i /><i /></div>
            </div>
            {arrived && example && <p className="lede strong">{example.verdict.reasons[0]?.text}</p>}
          </div>
        )
      }}</Chapter>

      <Chapter id="ride-tags" screens={3.5} word="Sources" exit={!embedded}>{p => (
        <div className="scene">
          <h2 className="big">Every number travels with a tag.</h2>
          <p className="lede">A source, a date, and an honest mark for how sure we are. These three come straight from the database.</p>
          <ul className="tags">{tags.map((f, i) => {
            const drop = easeOut(seg(p, 0.08 + i * 0.1, 0.25 + i * 0.1))
            const hit = p > 0.35 + i * 0.15
            return (
              <li key={i} style={{ transform: `translateY(${(1 - drop) * -120}%) rotate(${(i - 1) * 3}deg)`, opacity: drop }}>
                <span className="tag-k">{f.product_id.toUpperCase()}, {fieldLabel(f.field)}</span>
                <span className="tag-v">{show(f)}</span>
                <span className="tag-s"><a href={f.source_url} target="_blank" rel="noreferrer">{host(f.source_url)}</a>, {f.retrieved_at.slice(0, 10)}</span>
                <span className={`rubber ${f.status} ${hit ? 'hit' : ''}`}>{STATUS_MARK[f.status].label}</span>
              </li>
            )
          })}</ul>
        </div>
      )}</Chapter>

      {!embedded && <Chapter id="board" screens={2} word="Departures" exit={false}>{p => {
        const k = easeOut(seg(p, 0, 0.6))
        return (
          <div className="scene finale" style={{ ['--k' as string]: k }}>
            <h2 className="big">Now read the board.</h2>
            <p className="lede">Six products, five kinds of passenger, one honest verdict each.</p>
            <p className="ctas"><a className="stamp YES" href={hashFor(null, persona, null, extras)}>Open the departures board</a> <a href="#/methodology">How it works</a></p>
            <p className="muted small">Educational tool. Not investment advice. Yields move with rates; nothing here is guaranteed.</p>
          </div>
        )
      }}</Chapter>}
    </div>
  )
}
