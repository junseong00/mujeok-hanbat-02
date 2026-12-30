import { useEffect, useLayoutEffect, useRef, type ReactNode } from 'react'
import { X, Search, ChevronDown, Inbox } from 'lucide-react'
import { reduced as reduceMotion } from './motion'

let origin: { x: number; y: number; time: number } | undefined

export function usePressFeedback() {
  useEffect(() => {
    function pointer(e: PointerEvent) {
      if (reduceMotion.matches || e.button !== 0 || !(e.target instanceof Element)) return
      origin = { x: e.clientX, y: e.clientY, time: performance.now() }
      const btn = e.target.closest<HTMLButtonElement>('.btn')
      if (!btn || btn.disabled) return
      const rect = btn.getBoundingClientRect()
      btn.style.setProperty('--px', e.clientX - rect.left + 'px')
      btn.style.setProperty('--py', e.clientY - rect.top + 'px')
      btn.classList.remove('feedback')
      void btn.offsetWidth
      btn.classList.add('feedback')
    }
    const key = (e: KeyboardEvent) => {
      if (e.repeat || (e.key !== 'Enter' && e.key !== ' ') || reduceMotion.matches) return
      origin = undefined
      if (!(e.target instanceof HTMLButtonElement) || e.target.disabled) return
      e.target.animate([{ scale: '0.95' }, { scale: '1' }], { duration: 230, easing: 'ease-out' })
    }
    document.addEventListener('pointerdown', pointer, true)
    document.addEventListener('keydown', key, true)
    return () => {
      document.removeEventListener('pointerdown', pointer, true)
      document.removeEventListener('keydown', key, true)
    }
  }, [])
}
export function Modal({
  title,
  children,
  close,
  wide = false,
}: {
  title: string
  children: ReactNode
  close: () => void
  wide?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const startY = useRef<number | undefined>(undefined)
  const closing = useRef(false)
  function dismiss() {
    const el = ref.current!
    if (closing.current) return
    closing.current = true
    if (reduceMotion.matches) {
      close()
      return
    }
    const entry = el.getAnimations().filter((a) => a instanceof CSSAnimation && a.playState === 'running')
    if (entry.length) entry.forEach((a) => a.reverse())
    else el.classList.add('dismiss')
    Promise.allSettled(el.getAnimations().map((a) => a.finished)).then(() => {
      if (el.isConnected) close()
    })
  }
  useLayoutEffect(() => {
    const el = ref.current!
    if (origin && performance.now() - origin.time < 650) {
      el.style.setProperty('--dx', (origin.x - innerWidth / 2) * 0.25 + 'px')
      el.style.setProperty('--dy', (origin.y - innerHeight / 2) * 0.25 + 'px')
    }
    el.showModal()
    el.querySelector<HTMLInputElement>('.finder input')?.focus()
    const previous = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      el.close()
      document.body.style.overflow = previous
    }
  }, [])
  return (
    <dialog
      ref={ref}
      className={wide ? 'modal wide' : 'modal'}
      aria-label={title}
      onCancel={(e) => {
        e.preventDefault()
        dismiss()
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) dismiss()
      }}
    >
      <div>
        <header
          className="modal-head"
          onPointerDown={(e) => {
            if (innerWidth > 760 || (e.target as HTMLElement).closest('button')) return
            startY.current = e.clientY
            e.currentTarget.setPointerCapture(e.pointerId)
          }}
          onPointerMove={(e) => {
            if (startY.current !== undefined && !reduceMotion.matches)
              ref.current!.style.translate = '0 ' + Math.max(0, e.clientY - startY.current) + 'px'
          }}
          onPointerUp={(e) => {
            const el = ref.current!
            if (startY.current !== undefined && e.clientY - startY.current > 85) dismiss()
            else el.style.translate = ''
            startY.current = undefined
          }}
          onLostPointerCapture={() => {
            if (startY.current !== undefined) ref.current!.style.translate = ''
            startY.current = undefined
          }}
        >
          <h2>{title}</h2>
          <button className="icon" onClick={dismiss} aria-label="닫기">
            <X />
          </button>
        </header>
        <div className="modal-body">{children}</div>
      </div>
    </dialog>
  )
}
type ChoiceProps = {
  label: string
  value: string
  options: string[]
  onChange: (s: string) => void
}
export function Segments({ label, value, options, onChange }: ChoiceProps) {
  return (
    <div
      role="group"
      className="segments"
      aria-label={label}
      style={{ gridTemplateColumns: 'repeat(' + options.length + ',minmax(0,1fr))' }}
    >
      <i
        style={{
          width: 'calc((100% - 6px) / ' + options.length + ')',
          transform: 'translateX(' + options.indexOf(value) * 100 + '%)',
        }}
      />
      {options.map((option) => (
        <button key={option} type="button" aria-pressed={value === option} onClick={() => onChange(option)}>
          {option}
        </button>
      ))}
    </div>
  )
}
export function Select({ label, value, options, onChange }: ChoiceProps) {
  return (
    <label className="select">
      <select aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map((v) => (
          <option key={v} value={v}>
            {v}
          </option>
        ))}
      </select>
      <ChevronDown size={16} />
    </label>
  )
}
export function SearchBox({
  placeholder,
  value,
  onChange,
}: {
  placeholder: string
  value: string
  onChange: (q: string) => void
}) {
  return (
    <label className="search">
      <Search size={17} />
      <input
        type="search"
        aria-label={placeholder}
        placeholder={placeholder}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </label>
  )
}
export function Badge({ children }: { children: string }) {
  return (
    <span
      className={
        'badge ' +
        (
          {
            '추가 검토': 'yellow',
            보류: 'yellow',
            '판정 보류': 'yellow',
            지속: 'orange',
            신규: 'red',
            해제: 'green',
            실효: 'green',
            '점검 필요': 'red',
            무보고: 'blue',
            저보고: 'yellow',
            '간헐 보고': 'purple',
            '0 고착': 'orange',
          } as Record<string, string>
        )[children]
      }
    >
      {children}
    </span>
  )
}
export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="empty">
      <Inbox size={32} />
      {children}
    </div>
  )
}
export function Meter({ n, total }: { n: number; total: number }) {
  return (
    <span className={'meter ' + (n <= 1 ? 'low' : '')}>
      <i>
        <b style={{ width: (total ? n / total : 0) * 100 + '%' }} />
      </i>
      <span>
        <strong>{n}</strong> / {total}대
      </span>
    </span>
  )
}
export function Pagination({
  count,
  page,
  size,
  setPage,
}: {
  count: number
  page: number
  size: number
  setPage: (p: number) => void
}) {
  const n = Math.ceil(count / size)
  if (n <= 1) return null
  const first = Math.max(0, Math.min(page - 2, n - 5))
  return (
    <div className="pagination">
      <button disabled={!page} onClick={() => setPage(page - 1)}>
        이전
      </button>
      {Array.from({ length: Math.min(5, n) }, (_, k) => first + k).map((i) => (
        <button key={i} aria-current={page === i ? 'page' : undefined} onClick={() => setPage(i)}>
          {i + 1}
        </button>
      ))}
      <button disabled={page >= n - 1} onClick={() => setPage(page + 1)}>
        다음
      </button>
    </div>
  )
}
