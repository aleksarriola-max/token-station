import { useEffect, useMemo, useRef, useState } from 'react'
import { prefersReducedMotion } from './motionMath'
import { describeBlast, roleWord, stepLayout, type Blast, type GEdge, type GNode, type GraphData, type Pt } from './network'

let cache: Promise<GraphData | null> | null = null
export function useGraph(): GraphData | null {
  const [g, setG] = useState<GraphData | null>(null)
  useEffect(() => { cache ??= fetch('/graph.json').then(r => (r.ok ? r.json() : null)).catch(() => null); cache.then(setG) }, [])
  return g
}

const css = (n: string) => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || '#ece8d8'

interface Props { data: GraphData; mode: 'ambient' | 'explore'; selected?: string | null; onSelect?: (id: string | null) => void }

/** Canvas force graph. 'ambient' drifts quietly behind the hero; 'explore' settles and answers clicks. Static when reduced motion is on. */
export function GraphCanvas({ data, mode, selected = null, onSelect }: Props) {
  const wrap = useRef<HTMLDivElement>(null)
  const cv = useRef<HTMLCanvasElement>(null)
  const sel = useRef<string | null>(selected); sel.current = selected
  const hover = useRef<string | null>(null)
  const index = useMemo(() => new Map(data.nodes.map((n, i) => [n.id, i])), [data])
  const links = useMemo<[number, number][]>(() => data.edges.flatMap(e => (index.has(e.from) && index.has(e.to) ? [[index.get(e.from)!, index.get(e.to)!] as [number, number]] : [])), [data, index])

  useEffect(() => {
    const el = wrap.current, canvas = cv.current
    if (!el || !canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    const still = prefersReducedMotion()
    let w = 0, h = 0, raf = 0, alpha = 1, visible = true
    const pointer = { x: -999, y: -999, on: false }
    const pts: Pt[] = []
    const seed = () => {
      pts.length = 0
      const funds = data.nodes.filter(n => n.kind === 'Fund').length
      if (mode === 'ambient') {
        data.nodes.forEach((_, i) => { const g = 0.618033988749895; pts.push({ x: 40 + ((i * g * 7.3) % 1) * (w - 80), y: 40 + ((i * g * 3.7 + 0.3) % 1) * (h - 80), vx: 0, vy: 0 }) })
        return
      }
      data.nodes.forEach((n, i) => {
        const isFund = n.kind === 'Fund'
        const k = isFund ? data.nodes.filter(m => m.kind === 'Fund').indexOf(n) : i
        const a = (k / (isFund ? funds : data.nodes.length)) * Math.PI * 2 + (isFund ? 0 : 0.4)
        const r = Math.min(w, h) * (isFund ? 0.16 : 0.36)
        pts.push({ x: w / 2 + Math.cos(a) * r, y: h / 2 + Math.sin(a) * r, vx: 0, vy: 0 })
      })
    }
    const resize = () => {
      const r = el.getBoundingClientRect(); w = Math.max(280, r.width); h = Math.max(220, r.height)
      const dpr = Math.min(2, window.devicePixelRatio || 1)
      canvas.width = w * dpr; canvas.height = h * dpr; canvas.style.width = `${w}px`; canvas.style.height = `${h}px`
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      if (!pts.length) { seed(); if (still || mode === 'explore') for (let i = 0; i < 260; i++) stepLayout(pts, links, w, h, Math.max(0.05, 1 - i / 260)); }
      draw()
    }
    const near = (neighbours: Set<string>, id: string) => neighbours.has(id)
    const draw = () => {
      ctx.clearRect(0, 0, w, h)
      const text = css('--text'), muted = css('--muted'), accent = css('--accent'), line = css('--line')
      const focus = sel.current ?? hover.current
      const nb = new Set<string>()
      if (focus) { nb.add(focus); for (const e of data.edges) { if (e.from === focus) nb.add(e.to); if (e.to === focus) nb.add(e.from) } }
      const amb = mode === 'ambient'
      for (const e of data.edges) {
        const a = pts[index.get(e.from) ?? -1], b = pts[index.get(e.to) ?? -1]
        if (!a || !b) continue
        const on = focus && (e.from === focus || e.to === focus)
        ctx.globalAlpha = amb ? 0.5 : focus ? (on ? 1 : 0.1) : 0.55
        ctx.strokeStyle = on ? accent : e.status === 'confirmed' ? muted : accent
        ctx.lineWidth = on ? 2 : 1
        ctx.setLineDash(e.status === 'confirmed' ? [] : e.status === 'unconfirmed' ? [5, 5] : [2, 3])
        ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke()
      }
      ctx.setLineDash([])
      data.nodes.forEach((n, i) => {
        const p = pts[i], isFund = n.kind === 'Fund'
        const dim = focus && !near(nb, n.id)
        ctx.globalAlpha = amb ? 0.9 : dim ? 0.18 : 1
        const r = isFund ? 9 : 5
        ctx.fillStyle = isFund ? accent : n.id === focus ? accent : text
        ctx.strokeStyle = line
        if (isFund) ctx.fillRect(p.x - r, p.y - r, r * 2, r * 2)
        else { ctx.beginPath(); ctx.arc(p.x, p.y, r, 0, Math.PI * 2); ctx.fill() }
        if (!amb && (isFund || n.id === focus || nb.has(n.id) || !focus)) {
          ctx.fillStyle = isFund || n.id === focus ? text : muted
          ctx.font = `${isFund ? 600 : 400} ${isFund ? 15 : 12}px Barlow, sans-serif`
          const label = n.label.length > 26 ? `${n.label.slice(0, 25)}…` : n.label
          const flip = p.x + r + 8 + ctx.measureText(label).width > w
          ctx.textAlign = flip ? 'right' : 'left'
          ctx.fillText(label, flip ? p.x - r - 5 : p.x + r + 5, p.y + 4)
          ctx.textAlign = 'left'
        }
      })
      ctx.globalAlpha = 1
    }
    const tick = () => {
      raf = 0
      if (!visible) return
      alpha = mode === 'explore' ? Math.max(0, alpha - 0.004) : 0.12
      if (mode === 'ambient') stepLayout(pts, links, w, h, alpha, pointer.on ? pointer : null, true)
      else if (alpha > 0.01 || pointer.on) stepLayout(pts, links, w, h, Math.max(alpha, 0.05), pointer.on ? pointer : null)
      draw()
      if (mode === 'ambient' || alpha > 0.01 || pointer.on) raf = requestAnimationFrame(tick)
    }
    const kick = () => { if (!still && !raf && visible) raf = requestAnimationFrame(tick) }
    const pick = (x: number, y: number): string | null => {
      let best: string | null = null, bd = 18
      data.nodes.forEach((n, i) => { const d = Math.hypot(pts[i].x - x, pts[i].y - y); if (d < bd) { bd = d; best = n.id } })
      return best
    }
    const rel = (e: PointerEvent) => { const r = canvas.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top } }
    const move = (e: PointerEvent) => { const q = rel(e); pointer.x = q.x; pointer.y = q.y; pointer.on = true; if (mode === 'explore') { hover.current = pick(q.x, q.y); canvas.style.cursor = hover.current ? 'pointer' : 'default' } kick(); if (still) draw() }
    const leave = () => { pointer.on = false; hover.current = null; draw(); kick() }
    const click = (e: PointerEvent) => { if (mode !== 'explore') return; const q = rel(e); const id = pick(q.x, q.y); onSelect?.(id === sel.current ? null : id) }
    const ro = new ResizeObserver(resize); ro.observe(el)
    const io = new IntersectionObserver(([en]) => { visible = en.isIntersecting; if (visible) kick() }, { threshold: 0 }); io.observe(el)
    const vis = () => { if (document.hidden) { cancelAnimationFrame(raf); raf = 0 } else kick() }
    document.addEventListener('visibilitychange', vis)
    if (mode === 'explore' || !still) { canvas.addEventListener('pointermove', move); canvas.addEventListener('pointerleave', leave) }
    canvas.addEventListener('pointerdown', click)
    resize(); kick()
    const redraw = () => draw()
    el.addEventListener('redraw', redraw)
    return () => { cancelAnimationFrame(raf); ro.disconnect(); io.disconnect(); document.removeEventListener('visibilitychange', vis); canvas.removeEventListener('pointermove', move); canvas.removeEventListener('pointerleave', leave); canvas.removeEventListener('pointerdown', click); el.removeEventListener('redraw', redraw) }
  }, [data, mode, links, index, onSelect])

  useEffect(() => { wrap.current?.dispatchEvent(new Event('redraw')) }, [selected])
  return <div ref={wrap} className={`gcanvas ${mode}`}><canvas ref={cv} aria-hidden="true" /></div>
}

const KIND_ORDER = ['Fund', 'Custodian', 'Administrator', 'Auditor', 'TransferAgent', 'Chain', 'Obligor']

export function Network() {
  const data = useGraph()
  const [sel, setSel] = useState<string | null>(() => new URLSearchParams(location.hash.split('?')[1] ?? '').get('node'))
  const node: GNode | undefined = data?.nodes.find(n => n.id === sel)
  const blasts: Blast[] = sel && data ? data.blast[sel] ?? [] : []
  const edgesOf: GEdge[] = sel && data ? data.edges.filter(e => e.from === sel || e.to === sel) : []
  if (!data) return <section className="network"><p className="muted">Loading the graph…</p></section>
  const sorted = [...data.nodes].sort((a, b) => KIND_ORDER.indexOf(a.kind) - KIND_ORDER.indexOf(b.kind) || a.label.localeCompare(b.label))
  return (
    <section className="network" aria-labelledby="net-title">
      <header>
        <h1 id="net-title">The network</h1>
        <p className="sub">Who each fund depends on. Click a node to see its blast radius: what would be touched if that custodian, issuer or chain failed. A missing link is shown as unknown, never as safe.</p>
      </header>
      <div className="net-grid">
        <GraphCanvas data={data} mode="explore" selected={sel} onSelect={setSel} />
        <aside className="net-panel" aria-live="polite">
          {!node && <p className="muted">Select a node on the graph or from the list. Solid lines are confirmed, dashed are unconfirmed, dotted conflict between sources.</p>}
          {node && (
            <>
              <h2>{node.label}</h2>
              <p className="muted">{node.kind === 'Fund' ? (node.name ?? 'Fund') : [...new Set(node.roles ?? [node.kind])].map(roleWord).join(' and ')}</p>
              {blasts.map(b => <div key={b.kind} className="blast">{blasts.length > 1 && <h3>As {roleWord(b.kind)}</h3>}{describeBlast(b).map((t, i) => <p key={i}>{t}</p>)}</div>)}
              {node.kind === 'Fund' && <p>{node.aum ? `Size ${(node.aum / 1e9).toFixed(2)}B USD (DefiLlama, ${node.asOf})` : 'No size in the snapshot.'} <a href={`#/${node.id}`}>Open the X-ray</a></p>}
              <ul className="edges">{edgesOf.map((e, i) => <li key={i}><span className={`badge ${e.status}`}>{e.status}</span> {e.type.replaceAll('_', ' ').toLowerCase()} · {e.asOf}{e.source ? <> · <a href={e.source} target="_blank" rel="noreferrer">source</a></> : null}</li>)}</ul>
              <button className="linkbtn" onClick={() => setSel(null)}>Clear</button>
            </>
          )}
        </aside>
      </div>
      <details className="net-list"><summary>All {sorted.length} nodes as a list</summary>
        <ul>{sorted.map(n => <li key={n.id}><button className="linkbtn" aria-pressed={sel === n.id} onClick={() => setSel(n.id === sel ? null : n.id)}>{n.label}</button> <span className="muted">{n.kind}</span></li>)}</ul>
      </details>
      <p className="muted small">From the Relate graph, exported {data.generatedAt}. Blast radii are computed by plain code, not by a model.</p>
    </section>
  )
}
