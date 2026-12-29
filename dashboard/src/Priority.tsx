import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import {
  ArrowDown,
  ArrowUp,
  Check,
  ChevronRight,
  GripVertical,
  MapPin,
  RotateCcw,
  SlidersHorizontal,
} from 'lucide-react'
import { districtChange, type District, type Survey } from './domain'
import { Badge } from './ui'
import { reduced } from './motion'

type Drag = { from: number; to: number; start: number; offset: number; height: number; pointer: number }
type Props = {
  low: District[]
  period: string
  prev?: Survey
  hover: string
  setHover: (v: string) => void
  open: (d: District) => void
}

export function Priority({ low, period, prev, hover, setHover, open }: Props) {
  const key = 'air-priority-' + period
  const defaults = low.map((d) => d.dong)
  const [order, sort] = useState<string[]>(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(key) ?? 'null')
      if (
        Array.isArray(saved) &&
        saved.length === defaults.length &&
        defaults.every((d) => saved.includes(d))
      )
        return saved
    } catch {
      /* Use survey order when storage is unavailable. */
    }
    return defaults
  })
  const [edit, editing] = useState(false)
  const [drag, move] = useState<Drag>()
  const [status, say] = useState('')
  const list = useRef<HTMLDivElement>(null)
  const last = useRef(new Map<string, number>())
  const moved = useRef(false)
  const different = order.some((v, i) => v !== defaults[i])

  function commit(next: string[]) {
    const rows = Array.from(list.current!.children)
    last.current = new Map(rows.map((row, i) => [order[i], row.getBoundingClientRect().top]))
    sort(next)
    move(undefined)
    say('점검 순서 ' + next.join(', '))
    try {
      localStorage.setItem(key, JSON.stringify(next))
    } catch {
      say('이 화면에서만 순서를 변경했습니다.')
    }
  }
  function reorder(from: number, to: number) {
    const next = order.slice()
    next.splice(to, 0, ...next.splice(from, 1))
    commit(next)
  }
  useLayoutEffect(() => {
    if (!last.current.size) return
    const rows = Array.from(list.current!.children)
    rows.forEach((row) => row.getAnimations().forEach((a) => a.cancel()))
    if (!reduced.matches) {
      const deltas = rows.map((row, i) => last.current.get(order[i])! - row.getBoundingClientRect().top)
      rows.forEach((row, i) => {
        if (deltas[i])
          row.animate([{ transform: 'translateY(' + deltas[i] + 'px)' }, { transform: 'none' }], {
            duration: 260,
            easing: 'cubic-bezier(.2,.78,.22,1)',
          })
      })
    }
    last.current.clear()
  }, [order])
  useEffect(() => {
    const escape = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !document.querySelector('dialog[open]')) {
        move(undefined)
        editing(false)
      }
    }
    window.addEventListener('keydown', escape)
    return () => window.removeEventListener('keydown', escape)
  }, [])
  return (
    <section className="card priority">
      <div className="card-title">
        <h2>우선 점검 지역</h2>
        <span className="count danger">{low.length}</span>
        {edit && different && (
          <button
            className="icon small right"
            aria-label="기본 순서 복원"
            title="기본 순서 복원"
            onClick={() => commit(defaults)}
          >
            <RotateCcw />
          </button>
        )}
        <button
          className={'order-mode text-btn ' + (edit && different ? '' : 'right')}
          aria-pressed={edit}
          onClick={() => editing(!edit)}
        >
          {edit ? <Check size={15} /> : <SlidersHorizontal size={15} />}
          {edit ? '완료' : different ? '내 순서' : '순서 편집'}
        </button>
      </div>
      <div className="sr-only" aria-live="polite">
        {status}
      </div>
      <div className="priority-list" ref={list} role="list" aria-label="우선 점검 지역 순서">
        {order.map((name, i) => {
          const d = low.find((area) => area.dong === name)!
          const lifted = drag?.from === i
          const y = !drag
            ? 0
            : lifted
              ? drag.offset
              : drag.from < i && i <= drag.to
                ? -drag.height
                : drag.to <= i && i < drag.from
                  ? drag.height
                  : 0
          return (
            <div
              key={name}
              role="listitem"
              className={'slot' + (drag ? (lifted ? ' lifted' : ' yielding') : '')}
              style={drag ? { transform: 'translateY(' + y + 'px)' } : undefined}
            >
              <button
                className="handle"
                aria-label={name + ' 순서 변경'}
                title="드래그하거나 눌러서 순서 편집"
                onClick={(e) => {
                  if (!e.detail || !moved.current) editing(!edit)
                }}
                onPointerDown={(e) => {
                  if (e.button !== 0 || !e.isPrimary || drag) return
                  moved.current = false
                  const el = e.currentTarget
                  el.setPointerCapture(e.pointerId)
                  const height = el.parentElement!.getBoundingClientRect().height
                  move({ from: i, to: i, start: e.clientY, offset: 0, height, pointer: e.pointerId })
                }}
                onPointerMove={(e) => {
                  if (!drag || drag.pointer !== e.pointerId) return
                  const delta = e.clientY - drag.start
                  if (Math.abs(delta) > 4) moved.current = true
                  const offset = Math.max(
                    -i * drag.height,
                    Math.min(delta, (order.length - 1 - i) * drag.height),
                  )
                  move({ ...drag, offset, to: i + Math.round(offset / drag.height) })
                }}
                onPointerUp={(e) => {
                  if (!drag || drag.pointer !== e.pointerId) return
                  if (moved.current) reorder(i, drag.to)
                  else move(undefined)
                }}
                onLostPointerCapture={() => move(undefined)}
                onKeyDown={(e) => {
                  if (e.key !== 'ArrowUp' && e.key !== 'ArrowDown') return
                  e.preventDefault()
                  const to = i + (e.key === 'ArrowUp' ? -1 : 1)
                  if (to >= 0 && to < order.length) reorder(i, to)
                }}
              >
                <GripVertical size={17} />
              </button>
              <button
                className={'priority-row ' + (hover === d.dong ? 'highlight' : '')}
                onMouseEnter={() => setHover(d.dong)}
                onMouseLeave={() => setHover('')}
                onClick={() => open(d)}
              >
                <span className="pin">
                  <MapPin size={17} />
                </span>
                <strong>{d.dong}</strong>
                <Badge>{districtChange(d, prev)}</Badge>
                <span className="fraction">
                  실효 <b>{d.eff}</b> / {d.reg}대
                </span>
                {!edit && (
                  <>
                    <span>취약시설 {d.school + d.welfare}곳</span>
                    <ChevronRight size={17} />
                  </>
                )}
              </button>
              {edit && (
                <div className="order-actions">
                  <button
                    className="icon"
                    disabled={!i}
                    aria-label={name + ' 위로'}
                    onClick={() => reorder(i, i - 1)}
                  >
                    <ArrowUp />
                  </button>
                  <button
                    className="icon"
                    disabled={i === order.length - 1}
                    aria-label={name + ' 아래로'}
                    onClick={() => reorder(i, i + 1)}
                  >
                    <ArrowDown />
                  </button>
                </div>
              )}
            </div>
          )
        })}
      </div>
    </section>
  )
}
