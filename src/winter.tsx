import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react'

/** Winter preference: stored on this device, mirrored on <html data-winter>, shared by every toggle on the page. */
const KEY = 'token-station-winter'
const EVENT = 'token-station-winter'

function read(): boolean {
  try { return localStorage.getItem(KEY) !== 'off' } catch { return true }
}
function apply(on: boolean) {
  if (typeof document !== 'undefined') document.documentElement.dataset.winter = on ? 'on' : 'off'
}
apply(read())

export function useWinter(): [boolean, () => void] {
  const on = useSyncExternalStore(
    cb => { window.addEventListener(EVENT, cb); window.addEventListener('storage', cb); return () => { window.removeEventListener(EVENT, cb); window.removeEventListener('storage', cb) } },
    read, () => true)
  useEffect(() => apply(on), [on])
  const toggle = useCallback(() => {
    const next = !read()
    try { localStorage.setItem(KEY, next ? 'on' : 'off') } catch { /* private mode: in-memory only */ }
    apply(next)
    window.dispatchEvent(new Event(EVENT))
  }, [])
  return [on, toggle]
}

export const reducedMotion = () => typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches

/**
 * Returns a counter that increases only when `value` changes after the first render, so an animation can be keyed
 * to a real app event (an approval committing, a value changing, a calculation completing) and never plays on load.
 */
export function usePlayOnChange(value: unknown, when: (prev: unknown, next: unknown) => boolean = () => true): number {
  const prev = useRef(value)
  const [n, setN] = useState(0)
  useEffect(() => {
    if (Object.is(prev.current, value)) return
    const fire = when(prev.current, value)
    prev.current = value
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the play counter must follow a committed change
    if (fire) setN(x => x + 1)
  }, [value, when])
  return n
}

export function WinterToggle({ className }: { className?: string }) {
  const [on, toggle] = useWinter()
  return <button type="button" className={'winter-toggle ' + (className ?? '')} aria-pressed={on} onClick={toggle}>
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 1v14M2 4.5l12 7M2 11.5l12-7" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" /></svg>
    Winter effects
  </button>
}
