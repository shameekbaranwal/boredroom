// Pasting a result from the clipboard: whether this browser lets us read it, which way the
// pasteboard leads (the hold zone or the box), and the hold zone itself.
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Clip } from './ui'

/** What reading the clipboard takes here:
 *  granted: chrome, already allowed. prompt: chrome asks once, on the first read.
 *  each: safari and firefox show their own paste bubble on every read.
 *  denied: blocked for this site. none: no clipboard reading at all. */
export type ClipState = 'granted' | 'prompt' | 'each' | 'denied' | 'none'

export function useClipboard(): [ClipState, (c: ClipState) => void] {
  const can = typeof navigator !== 'undefined' && !!navigator.clipboard?.readText
  const [c, setC] = useState<ClipState>(can ? 'each' : 'none')
  useEffect(() => {
    if (!can || !navigator.permissions) return
    let status: PermissionStatus | undefined
    const set = (s: PermissionState) => setC(s === 'granted' ? 'granted' : s === 'denied' ? 'denied' : 'prompt')
    // only chrome knows "clipboard-read"; the others throw, and stay "each"
    navigator.permissions.query({ name: 'clipboard-read' as PermissionName })
      .then(p => { status = p; set(p.state); p.onchange = () => set(p.state) }).catch(() => {})
    return () => { if (status) status.onchange = null }
  }, [can])
  return [c, setC]
}

/** Which way the pasteboard leads. Nothing chosen: the hold zone where the clipboard can be
 *  read without a bubble every time, else the box. The choice is per device. */
export type Lead = 'zone' | 'box'
const LEAD = 'boredroom.paste-lead'
export const readLead = (): Lead | null => { try { const v = localStorage.getItem(LEAD); return v === 'zone' || v === 'box' ? v : null } catch { return null } }
export const writeLead = (v: Lead) => { try { localStorage.setItem(LEAD, v) } catch { /* private window */ } }
export const autoLead = (c: ClipState): Lead => (c === 'granted' || c === 'prompt' ? 'zone' : 'box')

const HOLD_MS = 550
const easeInOut = (p: number) => (p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2)

/** Hold to paste: holding draws a solid edge round the dashed box, like selecting a cell.
 *  When it closes the box fills, the phone taps once, and `onHeld` runs. With `onRelease`
 *  it runs when the finger lifts instead: safari, and chrome's first ask, only read the
 *  clipboard from a tap. Keyboards don't hold: enter or space runs it at once. */
export function HoldZone({ label, sub, onHeld, onRelease, busy }:
  { label: string; sub: string; onHeld: () => Promise<void> | void; onRelease?: boolean; busy?: boolean }) {
  const zone = useRef<HTMLButtonElement>(null)
  const edge = useRef<SVGRectElement>(null)
  const hold = useRef<{ t0: number; raf: number; full: boolean } | null>(null)
  const [state, setState] = useState<'idle' | 'holding' | 'full' | 'done' | 'short'>('idle')
  const timer = useRef(0)

  useLayoutEffect(() => {
    const z = zone.current, e = edge.current
    if (!z || !e) return
    const size = () => { e.setAttribute('width', String(Math.max(0, z.offsetWidth - 1.5))); e.setAttribute('height', String(Math.max(0, z.offsetHeight - 1.5))) }
    size()
    const ro = new ResizeObserver(size)
    ro.observe(z)
    return () => ro.disconnect()
  }, [])
  useEffect(() => () => { if (hold.current) cancelAnimationFrame(hold.current.raf); clearTimeout(timer.current) }, [])

  const draw = (p: number, smooth = false) => {
    const e = edge.current
    if (!e) return
    e.classList.toggle('off', smooth)
    e.style.strokeDashoffset = String(100 * (1 - p))
  }
  const run = async () => {
    setState('done')
    try { await onHeld() } finally { setState('idle'); draw(0) }
  }
  const closed = () => {
    navigator.vibrate?.(12)  // the only buzz: when the edge closes
    if (onRelease) { setState('full'); return }
    hold.current = null
    run()
  }

  const down = (e: React.PointerEvent) => {
    if (e.button !== 0 || hold.current || busy || state === 'done') return
    zone.current?.setPointerCapture(e.pointerId)
    clearTimeout(timer.current)
    setState('holding')
    const h = { t0: performance.now(), raf: 0, full: false }
    hold.current = h
    const step = (now: number) => {
      if (hold.current !== h) return
      const p = Math.min(1, (now - h.t0) / HOLD_MS)
      draw(easeInOut(p))
      if (p >= 1) { h.full = true; closed(); return }
      h.raf = requestAnimationFrame(step)
    }
    h.raf = requestAnimationFrame(step)
  }
  const up = (e: React.PointerEvent) => {
    const h = hold.current
    if (!h) return
    cancelAnimationFrame(h.raf)
    hold.current = null
    if (h.full && e.type === 'pointerup') { run(); return }  // onRelease: read inside the tap
    setState('short')
    draw(0, true)  // the edge unwinds
    timer.current = window.setTimeout(() => setState(s => (s === 'short' ? 'idle' : s)), 1600)
  }

  const words = state === 'short' ? 'hold until the edge closes' : state === 'full' ? 'let go to paste' : state === 'done' ? 'reading it' : label
  return (
    <button ref={zone} type="button" className={`hz ${state}`} aria-label={label} aria-describedby="hz-sub" disabled={busy}
      onPointerDown={down} onPointerUp={up} onPointerCancel={up} onContextMenu={e => e.preventDefault()}
      onKeyDown={e => { if ((e.key === 'Enter' || e.key === ' ') && !e.repeat && state !== 'done') { e.preventDefault(); run() } }}>
      <svg className="hz-edge" aria-hidden="true"><rect ref={edge} x="0.75" y="0.75" rx="4.5" pathLength={100} /></svg>
      <Clip />
      <b>{words}</b>
      <small id="hz-sub">{sub}</small>
    </button>
  )
}

/** "ctrl+v" or "⌘v", for a keyboard with a mouse beside it; nothing on a phone. */
export function pasteKey(): string | null {
  if (typeof matchMedia === 'undefined' || !matchMedia('(pointer: fine)').matches) return null
  return /mac|iphone|ipad/i.test(navigator.platform || navigator.userAgent) ? '⌘v' : 'ctrl+v'
}
