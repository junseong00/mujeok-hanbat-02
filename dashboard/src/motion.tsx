import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Check, ChevronDown, Download, FileSpreadsheet, MapPin, TriangleAlert } from 'lucide-react'
import { exportDevices, risk, type Survey } from './domain'

export const reduced = matchMedia('(prefers-reduced-motion: reduce)')
const fine = matchMedia('(hover: hover) and (pointer: fine)')

// Keep the numerical value stable for assistive technology and copy/paste.
export function Count({ value }: { value: number }) {
  const ref = useRef<HTMLSpanElement>(null)
  useLayoutEffect(() => {
    if (reduced.matches || value === 0) return
    const el = ref.current!
    const start = performance.now()
    let frame: number
    function tick(now: number) {
      const t = Math.min(1, Math.max(0, (now - start) / 620))
      if (t === 1 || reduced.matches) {
        delete el.dataset.counting
        return
      }
      el.dataset.counting = String(Math.round(value * (1 - (1 - t) ** 3)))
      frame = requestAnimationFrame(tick)
    }
    tick(start)
    return () => {
      cancelAnimationFrame(frame)
      delete el.dataset.counting
    }
  }, [value])
  return (
    <span className="rolling">
      <span aria-hidden="true" ref={ref} />
      <span>{value}</span>
    </span>
  )
}

// FLIP by stable key. Interrupting a sort starts from the current visual position.
export function useRows(page = 0, tab = '') {
  const ref = useRef<HTMLTableSectionElement>(null)
  const last = useRef({ page, positions: new Map<string, number>(), tab, order: '' })
  useLayoutEffect(() => {
    const prev = last.current
    const positions = new Map<string, number>()
    const moves: { row: HTMLTableRowElement; dy: number }[] = []
    const rows = Array.from(ref.current?.rows ?? [])
    const order = rows.map((row) => row.dataset.row).join('|')
    if (page === prev.page && tab === prev.tab && order === prev.order) return
    for (const row of rows) {
      const id = row.dataset.row!
      const top = row.offsetTop
      positions.set(id, top)
      const old = prev.positions.get(id)
      if (old !== undefined && old !== top) moves.push({ row, dy: old - top })
    }
    last.current = { page, positions, tab, order }
    if (!ref.current || reduced.matches) return
    const direction = prev.tab === tab ? Math.sign(page - prev.page) : 0
    const timing = { duration: 300, easing: 'cubic-bezier(.2,.78,.22,1)' }
    if (direction || prev.tab !== tab) {
      ref.current.getAnimations().forEach((a) => a.cancel())
      rows.forEach((row) => row.getAnimations().forEach((a) => a.cancel()))
      ref.current.animate(
        [
          { transform: 'translateX(' + direction * 24 + 'px)', opacity: 0.42 },
          { transform: 'none', opacity: 1 },
        ],
        timing,
      )
      return
    }
    if (prev.positions.size) {
      for (const row of rows) {
        if (!prev.positions.has(row.dataset.row!))
          row.animate(
            [
              { opacity: 0.3, transform: 'translateY(10px)' },
              { opacity: 1, transform: 'none' },
            ],
            timing,
          )
      }
    }
    for (const move of moves) {
      const style = getComputedStyle(move.row).transform
      if (style !== 'none') move.dy += new DOMMatrix(style).m42
    }
    for (const { row, dy } of moves) {
      row.getAnimations().forEach((a) => a.cancel())
      row.animate([{ transform: 'translateY(' + dy + 'px)' }, { transform: 'none' }], timing)
    }
  })
  return ref
}

export function trackLight(e: React.PointerEvent<HTMLElement>) {
  if (!fine.matches || reduced.matches || e.pointerType !== 'mouse') return
  const el = e.currentTarget
  const rect = el.getBoundingClientRect()
  el.style.setProperty('--light-x', e.clientX - rect.left + 'px')
  el.style.setProperty('--light-y', e.clientY - rect.top + 'px')
}

export function Exports({ s, prev }: { s: Survey; prev?: Survey }) {
  const [open, setOpen] = useState(false)
  const [done, setDone] = useState(false)
  const timer = useRef<number>(undefined)
  const wrap = useRef<HTMLDivElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const areas = new Set(s.districts.filter(risk).map((d) => d.dong))
  const options = [
    { label: '전체 측정기', devices: s.devices, Icon: FileSpreadsheet },
    { label: '이상 의심 측정기', devices: s.devices.filter((d) => d.flags.length), Icon: TriangleAlert },
    { label: '우선 점검 지역', devices: s.devices.filter((d) => areas.has(d.dong)), Icon: MapPin },
  ]
  function download(i: number) {
    exportDevices(s, options[i].devices, prev)
    if (open) trigger.current?.focus()
    setOpen(false)
    clearTimeout(timer.current)
    setDone(true)
    timer.current = window.setTimeout(() => setDone(false), 1500)
  }
  useEffect(() => () => clearTimeout(timer.current), [])
  useEffect(() => {
    if (!open) return
    const outside = (e: Event) => {
      if (!wrap.current?.contains(e.target as Node)) setOpen(false)
    }
    function escape(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        setOpen(false)
        trigger.current?.focus()
      }
    }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('focusin', outside)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('focusin', outside)
      document.removeEventListener('keydown', escape)
    }
  }, [open])
  return (
    <div className="exports" ref={wrap}>
      <div
        className="magnet"
        onPointerMove={(e) => {
          if (open || !fine.matches || reduced.matches || e.pointerType !== 'mouse') return
          const el = e.currentTarget
          const r = el.getBoundingClientRect()
          el.style.setProperty('--mx', ((e.clientX - r.left) / r.width - 0.5) * 8 + 'px')
          el.style.setProperty('--my', ((e.clientY - r.top) / r.height - 0.5) * 5 + 'px')
        }}
        onPointerLeave={(e) => {
          e.currentTarget.style.removeProperty('--mx')
          e.currentTarget.style.removeProperty('--my')
        }}
      >
        <div className="export-pair">
          <button
            className="btn primary export-main"
            aria-label="점검표 내보내기"
            onClick={() => download(0)}
          >
            <span className="export-glyph" data-done={done} aria-hidden="true">
              <Download />
              <Check />
            </span>
            <span>
              <span className="long-label">점검표 </span>내보내기
            </span>
          </button>
          <button
            ref={trigger}
            className="btn primary export-more"
            aria-expanded={open}
            aria-controls="csv-options"
            aria-label="내보내기 범위 선택"
            onClick={() => setOpen(!open)}
          >
            <ChevronDown />
          </button>
        </div>
      </div>
      <div className="popover export-options" id="csv-options" inert={!open}>
        <h3>
          점검표 내보내기 <small>CSV</small>
        </h3>
        {options.map(({ label, devices, Icon }, i) => (
          <button key={label} disabled={!devices.length} onClick={() => download(i)}>
            <Icon />
            {label}
            <b className="right">{devices.length}대</b>
          </button>
        ))}
      </div>
    </div>
  )
}
