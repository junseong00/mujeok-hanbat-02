import { useEffect, useState, useRef } from 'react'
import { createRoot } from 'react-dom/client'
import { CalendarDays, ChevronDown, Check, Clock3, BookOpen } from 'lucide-react'
import {
  pages,
  period,
  rules,
  flags,
  formatFlag,
  type Data,
  type MapData,
  type Navigate,
  type Page,
} from './domain'
import { Modal, usePressFeedback } from './ui'
import { atmosphere } from './Atmosphere'
import { AskButton } from './Insights'
import { Dashboard } from './Dashboard'
import { Devices, Facilities } from './Inspection'
import { Notices, Records } from './Cases'
import { Navigation, nav, DownloadFeedback } from './Navigation'
import { Exports } from './motion'
import './style.css'
import './motion.css'
import './v4.css'

const headings = ['미세먼지 측정망 현황', '측정기 점검', '취약시설 안내', '점검 통보문 작성', '조치 이력']
function getRoute(data: Data) {
  const [raw, str] = location.hash.slice(1).split('?')
  const q = new URLSearchParams(str)
  const page = pages.includes(raw as Page) ? (raw as Page) : 'dashboard'
  const key = q.get('round')
  const found = data.surveys.findIndex((s) => s.uid === key || String(s.round) === key)
  return {
    page,
    q,
    direction: 0,
    index: found < 0 ? data.surveys.length - 1 : found,
    missing: !!key && found < 0,
  }
}
function App({ data, map }: { data: Data; map: MapData }) {
  usePressFeedback()
  const [route, setRoute] = useState(() => getRoute(data))
  const [searchRevision, reviseSearch] = useState(0)
  const [guide, setGuide] = useState(false)
  const [calendar, setCalendar] = useState(false)
  const pop = useRef<HTMLDivElement>(null)
  const { page, index, q } = route
  const pos = pages.indexOf(page)
  const s = data.surveys[index],
    prev = data.surveys.find((v) => v.uid === s.previous)
  const go: Navigate = (p, params = {}) => {
    const next = '#' + p + '?' + new URLSearchParams({ round: s.uid, ...params })
    if (location.hash === next && (p === 'devices' || p === 'facilities') && params.dong) {
      reviseSearch((n) => n + 1)
      window.scrollTo(0, 0)
    } else location.hash = next
    setCalendar(false)
  }
  useEffect(() => {
    const update = () => {
      const next = getRoute(data)
      setRoute((old) => ({
        ...next,
        direction: Math.sign(pages.indexOf(next.page) - pages.indexOf(old.page) || next.index - old.index),
      }))
      setGuide(false)

      setCalendar(false)
      window.scrollTo(0, 0)
    }
    const outside = (e: PointerEvent) => {
      if (!pop.current?.contains(e.target as Node)) setCalendar(false)
    }
    const key = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setCalendar(false)
      }
    }
    window.addEventListener('hashchange', update)
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', key)
    return () => {
      window.removeEventListener('hashchange', update)
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('keydown', key)
    }
  }, [])
  useEffect(() => {
    document.title = nav[pos] + ' · 유성에어 v4'
  }, [pos])
  if (route.missing)
    return (
      <main className="shell">
        <h2>해당 회차의 자료가 없습니다.</h2>
        <button className="btn" onClick={() => go('dashboard')}>
          최근 점검 열기
        </button>
      </main>
    )
  const props = { data, s, prev, index, q, go }
  return (
    <>
      {atmosphere}
      <Navigation page={page} index={index} data={data} go={go} guide={() => setGuide(true)} />
      <div className="workspace">
        <main className="shell">
          <div className="title-row">
            <div>
              <h1>{headings[pos]}</h1>
              {page !== 'history' ? (
                <div className="subtitle">
                  <Clock3 size={15} />
                  {s.end.replaceAll('-', '.')} 기준
                  <span className="sep" />
                  {s.round}차 점검
                  {page === 'dashboard' && <AskButton s={s} go={go} />}
                </div>
              ) : (
                <div className="subtitle">점검 건별로 저장한 통보문과 담당자 조치를 확인합니다.</div>
              )}
            </div>
            {page !== 'history' && (
              <div className="title-tools">
                <div className="calendar" ref={pop}>
                  <button
                    className="btn"
                    onClick={() => setCalendar(!calendar)}
                    aria-haspopup="true"
                    aria-expanded={calendar}
                  >
                    <CalendarDays />
                    {period(s)}
                    <ChevronDown size={16} />
                  </button>
                  {calendar && (
                    <div className="popover">
                      <h3>점검 기간 선택</h3>
                      {data.surveys.map((v, i) => (
                        <button
                          key={v.uid}
                          onClick={() => go(page, { ...Object.fromEntries(q), round: v.uid })}
                        >
                          <span>
                            <b>
                              {v.round}차 점검 · {v.source}
                              {v.period === 'week' ? ' · 주간' : v.period === 'day' ? ' · 일간' : ''}
                              {v.partial ? ' (부분)' : ''}
                            </b>
                            <small>
                              {v.start} ~ {v.end.slice(5)}
                            </small>
                          </span>
                          {i === index && <Check />}
                        </button>
                      ))}
                      {data.empty.map((uid) => (
                        <small key={uid}>{uid} · 자료 없음</small>
                      ))}
                    </div>
                  )}
                </div>
                {page === 'dashboard' && <Exports key={index} s={s} prev={prev} />}
              </div>
            )}
          </div>
          <div
            className="page"
            data-direction={route.direction}
            key={page + q.toString() + ':' + searchRevision}
          >
            {page === 'dashboard' && <Dashboard {...props} map={map} guide={() => setGuide(true)} />}
            {page === 'devices' && <Devices {...props} />}
            {page === 'facilities' && <Facilities {...props} map={map} />}
            {page === 'notice' && <Notices {...props} />}
            {page === 'history' && <Records {...props} />}
          </div>
        </main>
        <footer className="shell">
          <span>
            유성에어 <span className="sep" /> 무적한밭2호기
          </span>
          <button onClick={() => setGuide(true)}>
            <BookOpen size={15} />
            판정 기준 및 데이터 출처
          </button>
        </footer>
      </div>
      <DownloadFeedback />
      {guide && (
        <Modal title="판정 기준 및 데이터 출처" close={() => setGuide(false)}>
          <h3>유성구 미세먼지 측정망</h3>
          <p>
            실효 기기는 점검 기간에 측정시각이 갱신되고 아래 이상 의심 기준에 해당하지 않은 기기입니다. 실효
            기기가 1대 이하인 동을 우선 점검합니다. 농도 정확도와 실제 고장 여부는 별도 확인이 필요합니다.
          </p>
          <p>
            이전 점검과 비교해 처음 기준에 해당하면 신규, 연속으로 해당하면 지속, 더 이상 해당하지 않으면
            해제로 표시합니다. 1차는 비교 대상이 없습니다.
          </p>
          <h3>점검 자료 · {s.round}차</h3>
          <p>
            {s.start} ~ {s.end} (KST)
            <br />
            {s.uid} · {s.rule}
            <br />
            {s.source}
            <br />
            {s.snaps}회 수집 · 허브 정지 {s.stalled}구간 · 15분 초과 수집 공백 {s.gaps}구간
          </p>
          <p>
            보고율은 허브 전체 정지와 수집 공백을 제외한 {s.valid}개 구간 중 해당 기기를 양쪽에서 확인할 수
            있는 구간을 분모로 측정시각이 바뀐 비율입니다.
          </p>
          <h3>이상 의심 판정</h3>
          <p>
            기기 수는 중복을 제거합니다. 유형별 차트는 하나의 기기가 여러 유형에 해당하면 유형마다 1건으로
            집계합니다.
          </p>
          {flags.map((f, i) => (
            <p key={f}>
              <strong>{formatFlag(f)}</strong>　{rules[i]}
              {f === '0 고착' && ' 양수 관측 ' + s.minSamples + '회 미만이면 보류합니다.'}
            </p>
          ))}
          <h3>원자료와 분석 근거</h3>
          <ul className="sources">
            <li>대전광역시 스마트시티 데이터허브 · 미세먼지 측정 데이터</li>
            <li>
              한국환경공단 에어코리아 · 대기오염정보, 측정소정보 (공공누리 제3유형). 해당 기간의 시간자료만
              표시합니다.
            </li>
            <li>
              유성구 노인 및 장애인 복지시설 현황 · 한국교육시설안전원 초중등학교위치. 행정동은 원본 경계에
              시설 좌표를 대조한 후보입니다. 기존 배정과 함께 확인하세요.
            </li>
            <li>
              통계청 SGIS 행정동 경계 (공공누리 제1유형),{' '}
              <a href="https://github.com/vuski/admdongkor" target="_blank" rel="noreferrer">
                vuski/admdongkor
              </a>{' '}
              2026.07.01판 단순화. 기본 배경은 OpenFreeMap · OpenMapTiles · OpenStreetMap 기여자 (ODbL),
              위성·상세 배경은 Esri · Maxar, Earthstar Geographics · HERE, Garmin, OpenStreetMap.
            </li>
            <li>
              무적한밭2호기 수행계획서 · 길기훈·노도원 경진대회 발표자료 ·{' '}
              <a
                href={'https://github.com/junseong00/mujeok-hanbat-02/tree/' + data.commit}
                target="_blank"
                rel="noreferrer"
              >
                분석 코드 {data.commit.slice(0, 7)}
              </a>
            </li>
          </ul>
        </Modal>
      )}
    </>
  )
}
const root = createRoot(document.getElementById('root')!)
Promise.all(
  ['data.json', 'map.json', 'api/session'].map(async (n) => {
    const res = await fetch('/' + n)
    if (!res.ok) throw Error()
    return res.json()
  }),
)
  .then(([data, map, actor]) => root.render(<App data={{ ...data, actor }} map={map} />))
  .catch(() =>
    root.render(
      <main className="shell">
        <h2>점검 자료를 불러오지 못했습니다.</h2>
        <button className="btn" onClick={() => location.reload()}>
          다시 시도
        </button>
      </main>,
    ),
  )
