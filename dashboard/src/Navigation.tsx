import { useEffect, useState, useRef, useLayoutEffect } from 'react'
import { createPortal } from 'react-dom'
import {
  LayoutDashboard,
  RadioTower,
  Building2,
  FilePenLine,
  History,
  PanelLeftClose,
  PanelLeftOpen,
  CircleHelp,
  MapPin,
  Menu,
  Moon,
  Sun,
  X,
  Search,
  ChevronRight,
  CheckCircle2,
} from 'lucide-react'
import { pages, type Page, type Data, type Navigate, type Survey } from './domain'
import { Modal } from './ui'
import { Skyline } from './Artwork'

export const nav = ['대시보드', '측정기 점검', '시설 안내', '통보문 작성', '조치 이력']
const icons = [LayoutDashboard, RadioTower, Building2, FilePenLine, History]
function preference(key: string) {
  try {
    return localStorage.getItem('air-' + key) === 'on'
  } catch {
    return false
  }
}
function storePreference(key: string, active: boolean) {
  try {
    localStorage.setItem('air-' + key, active ? 'on' : 'off')
  } catch {
    /* Theme still applies to this tab. */
  }
}
type SearchItem = { label: string; meta: string; page: Page; params: Record<string, string> }
function Finder({ s, data, select }: { s: Survey; data: Data; select: Navigate }) {
  const [term, setTerm] = useState('')
  const [pos, setPos] = useState(0)
  const q = term.trim().toLowerCase()
  const records: SearchItem[] = [
    ...s.districts.map((d) => ({
      label: d.dong,
      meta: '측정기 ' + d.reg + '대',
      page: 'devices' as const,
      params: { dong: d.dong },
    })),
    ...data.facilities.map((f) => ({
      label: f.name,
      meta: f.dong + ' · ' + f.type,
      page: 'facilities' as const,
      params: { dong: f.dong, search: f.name, facilityId: f.id },
    })),
    ...s.devices.map((d) => ({
      label: d.id,
      meta: d.dong + ' · ' + (d.flags.join(', ') || '실효'),
      page: 'devices' as const,
      params: { dong: d.dong, search: d.id },
    })),
  ]
  const list = records.filter((x) => x.label.toLowerCase().includes(q) || x.meta.includes(q))
  return (
    <div className="finder">
      <label>
        <Search size={19} />
        <input
          aria-label="통합 검색"
          role="combobox"
          aria-autocomplete="list"
          aria-controls="finder-results"
          aria-expanded="true"
          aria-activedescendant={list.length ? 'option-' + pos : undefined}
          autoFocus
          placeholder="행정동, 측정기 ID, 시설명 검색"
          value={term}
          onChange={(e) => {
            setTerm(e.target.value)
            setPos(0)
          }}
          onKeyDown={(e) => {
            if (e.nativeEvent.isComposing || !list.length) return
            if (e.key === 'Enter') {
              // Closing the dialog restores focus to the previous button before native activation.
              e.preventDefault()
              select(list[pos].page, list[pos].params)
              return
            }
            if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
              e.preventDefault()
              const next = (pos + (e.key === 'ArrowUp' ? -1 : 1) + list.length) % list.length
              setPos(next)
              document.getElementById('option-' + next)?.scrollIntoView({ block: 'nearest' })
            }
          }}
        />
      </label>
      <div className="results" key={q} role="listbox" aria-label="검색 결과" id="finder-results">
        {list.length ? (
          list.map(({ label, meta, page, params }, i) => {
            const Icon = page === 'facilities' ? Building2 : params.search ? RadioTower : MapPin
            return (
              <button
                key={i}
                id={'option-' + i}
                role="option"
                aria-selected={i === pos}
                tabIndex={-1}
                className={i === pos ? 'highlight' : ''}
                onClick={() => select(page, params)}
                onPointerMove={() => setPos(i)}
              >
                <Icon />
                <span>
                  {label}
                  <small>{meta}</small>
                </span>
                <ChevronRight className="right" />
              </button>
            )
          })
        ) : (
          <p className="empty">일치하는 결과가 없습니다.</p>
        )}
      </div>
    </div>
  )
}

export function Navigation({
  page,
  index,
  data,
  go,
  guide,
}: {
  page: Page
  index: number
  data: Data
  go: Navigate
  guide: () => void
}) {
  const [collapsed, fold] = useState(() => preference('compact'))
  const [dark, theme] = useState(() => preference('night'))
  const [menu, setMenu] = useState(false)
  const [search, showSearch] = useState(false)
  const navRef = useRef<HTMLElement>(null)
  const mobileToggle = useRef<HTMLButtonElement>(null)
  const rail = useRef<HTMLElement>(null)
  useLayoutEffect(() => {
    document.documentElement.dataset.theme = dark ? 'night' : 'day'
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', dark ? '#0b1426' : '#f6faff')
    document.documentElement.classList.toggle('folded', collapsed)
    storePreference('night', dark)
    storePreference('compact', collapsed)
  }, [dark, collapsed])
  useLayoutEffect(() => {
    const root = navRef.current!
    function move() {
      const link = root.querySelector<HTMLElement>('[aria-current]')!
      root.style.setProperty('--start', link.offsetTop + 'px')
      root.style.setProperty('--height', link.offsetHeight + 'px')
    }
    move()
    const observer = new ResizeObserver(move)
    observer.observe(root)
    return () => observer.disconnect()
  }, [page, collapsed])
  useLayoutEffect(() => {
    if (!menu) return
    const previous = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    rail.current?.querySelector('a')?.focus()
    return () => {
      document.body.style.overflow = previous
    }
  }, [menu])
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (
        (e.ctrlKey || e.metaKey) &&
        e.key.toLowerCase() === 'k' &&
        !document.querySelector('dialog[open]')
      ) {
        e.preventDefault()
        setMenu(false)
        showSearch(true)
      }
      if (e.key === 'Escape' && menu) {
        setMenu(false)
        mobileToggle.current?.focus()
      }
      if (menu && e.key === 'Tab') {
        const focusables = rail.current!.querySelectorAll<HTMLElement>('button:not(.desktop), a')
        const first = focusables[0],
          last = focusables[focusables.length - 1]
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault()
          last.focus()
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault()
          first.focus()
        }
      }
    }
    function resetMenu() {
      setMenu(false)
      showSearch(false)
    }
    const media = matchMedia('(max-width: 900px)')
    media.addEventListener('change', resetMenu)
    addEventListener('hashchange', resetMenu)
    addEventListener('keydown', key)

    return () => {
      removeEventListener('keydown', key)
      removeEventListener('hashchange', resetMenu)
      media.removeEventListener('change', resetMenu)
    }
  }, [menu])
  const brand = (
    <a
      className="brand"
      aria-label="유성에어 홈"
      onClick={() => setMenu(false)}
      href={'#dashboard?round=' + encodeURIComponent(data.surveys[index].uid)}
    >
      <img src="/air.svg" alt="" />
      <span>유성에어</span>
      <span className="version">v4</span>
    </a>
  )
  const title = collapsed ? '사이드바 펼치기' : '사이드바 접기'
  const find = () => {
    setMenu(false)
    showSearch(true)
  }
  const toggleTheme = (
    <button
      className="rail-action theme-switch"
      title={dark ? '라이트 모드' : '다크 모드'}
      aria-label="다크 모드"
      aria-pressed={dark}
      onClick={() => theme(!dark)}
    >
      <div className="orbit" aria-hidden="true">
        <Moon />
        <Sun />
      </div>
      <span>다크 모드</span>
      <i />
    </button>
  )
  return (
    <>
      <header className="mobile-bar">
        {brand}
        <button className="icon right" onClick={find} aria-label="통합 검색 열기">
          <Search />
        </button>
        <button
          className="icon"
          ref={mobileToggle}
          aria-label="메뉴"
          aria-expanded={menu}
          onClick={() => setMenu(!menu)}
        >
          <Menu />
        </button>
      </header>
      {menu && <div className="scrim" onClick={() => setMenu(false)} />}
      <aside className={'rail ' + (menu ? 'opened' : '')} ref={rail} aria-label="주 메뉴">
        <div className="rail-head">
          {brand}
          <button className="icon desktop" aria-label={title} title={title} onClick={() => fold(!collapsed)}>
            {collapsed ? <PanelLeftOpen /> : <PanelLeftClose />}
          </button>
          <button className="icon mobile-only" aria-label="메뉴 닫기" onClick={() => setMenu(false)}>
            <X />
          </button>
        </div>
        <button className="rail-search" aria-label="통합 검색" title="통합 검색 (Ctrl + K)" onClick={find}>
          <Search />
          <span>통합 검색</span>
          <kbd>{navigator.platform.includes('Mac') ? '⌘ K' : 'Ctrl K'}</kbd>
        </button>
        <nav aria-label="주요 메뉴" ref={navRef}>
          <i className="slider" />
          {pages.map((p, i) => {
            const Icon = icons[i]
            return (
              <div key={p}>
                {(i === 0 || i === 3) && (
                  <div className="nav-group">
                    <span>{i === 0 ? '측정망' : '업무 관리'}</span>
                  </div>
                )}
                <a
                  href={'#' + p + '?round=' + encodeURIComponent(data.surveys[index].uid)}
                  onClick={() => setMenu(false)}
                  title={nav[i]}
                  aria-label={nav[i]}
                  aria-current={page === p ? 'page' : undefined}
                >
                  <Icon />
                  <span>{nav[i]}</span>
                </a>
              </div>
            )
          })}
        </nav>
        <div className="rail-bottom">
          <div className="district-art">
            <span>
              <MapPin size={15} />
              대전광역시 유성구
            </span>
            <Skyline />
          </div>
          <button
            className="rail-action"
            title="판정 기준 및 데이터 출처"
            aria-label="판정 기준 및 데이터 출처"
            onClick={() => {
              setMenu(false)
              guide()
            }}
          >
            <CircleHelp />
            <span>판정 기준 및 출처</span>
          </button>
          {toggleTheme}
        </div>
      </aside>
      <div className="dock" role="navigation" aria-label="바로가기">
        <i style={{ transform: 'translateX(' + pages.indexOf(page) * 100 + '%)' }} />
        {pages.map((p, i) => {
          const Icon = icons[i]
          return (
            <a
              key={p}
              aria-label={nav[i]}
              aria-current={page === p ? 'page' : undefined}
              href={'#' + p + '?round=' + encodeURIComponent(data.surveys[index].uid)}
            >
              <Icon />
              {['대시보드', '측정기', '시설 안내', '통보문', '조치 이력'][i]}
            </a>
          )
        })}
      </div>
      {search && (
        <Modal title="통합 검색" close={() => showSearch(false)}>
          <Finder
            s={data.surveys[index]}
            data={data}
            select={(p, v) => {
              showSearch(false)
              go(p, v)
            }}
          />
        </Modal>
      )}
    </>
  )
}

export function DownloadFeedback() {
  const [feedback, show] = useState('')
  useEffect(() => {
    let timer: number
    function report(e: Event) {
      show((e as CustomEvent<string>).detail)
      clearTimeout(timer)
      timer = window.setTimeout(() => show(''), 3000)
    }
    addEventListener('air-download', report)
    return () => {
      clearTimeout(timer)
      removeEventListener('air-download', report)
    }
  }, [])
  return feedback
    ? createPortal(
        <div className="toast" aria-live="polite">
          <CheckCircle2 size={19} />
          <span>
            {feedback}
            <small>다운로드를 시작했습니다.</small>
          </span>
          <button aria-label="알림 닫기" onClick={() => show('')}>
            <X size={17} />
          </button>
        </div>,
        document.querySelector('dialog[open]') || document.body,
      )
    : null
}
