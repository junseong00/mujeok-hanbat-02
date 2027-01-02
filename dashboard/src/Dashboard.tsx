import { useState, useRef } from 'react'
import {
  ArrowDownUp,
  CircleCheck,
  TriangleAlert,
  ChevronRight,
  Info,
  MapPin,
  ChevronDown,
  ArrowRight,
  X,
  FilePenLine,
  RadioTower,
  Building2,
  Download,
  TrendingDown,
  BarChart3,
} from 'lucide-react'
import {
  type Survey,
  type District,
  type Navigate,
  type MapData,
  risk,
  districtChange,
  flags,
  formatFlag,
  flagColors,
  pct,
  csv,
} from './domain'
import { Badge, Empty, Meter, Modal, Select } from './ui'
import { Count, trackLight, useRows } from './motion'
import { Priority } from './Priority'
import { Artwork } from './Artwork'
import { Insights } from './Insights'
import { AirMap } from './Map'

function totals(s: Survey) {
  const n = s.devices.length
  const bad = s.devices.filter((d) => d.flags.length).length
  return [n, n - bad - s.devices.filter((v) => v.pending).length, bad, s.districts.filter(risk).length]
}
const titles = ['등록 측정기', '실효 측정기', '이상 의심 측정기', '점검 필요 지역']
const metricFilters = ['전체 판정', '실효', '이상 의심', '전체 판정']
const statIcons = [RadioTower, CircleCheck, TriangleAlert, MapPin]
function Stats({
  s,
  prev,
  go,
  onRisk,
  map,
}: {
  map: MapData
  s: Survey
  prev?: Survey
  go: Navigate
  onRisk: () => void
}) {
  const [detail, show] = useState({ active: 0, expanded: false })
  const buttons = useRef<HTMLDivElement>(null)
  const { active, expanded } = detail
  const count = (d: District) => [d.reg, d.eff, d.reg - d.eff - d.pending, d.eff][active]
  const areas = s.districts
    .filter((d) => active !== 3 || risk(d))
    .sort((a, b) => (active === 3 ? a.eff - b.eff : count(b) - count(a)))
  const max = Math.max(1, ...areas.map(count))
  function close() {
    show({ active, expanded: false })
    buttons.current?.querySelector<HTMLButtonElement>('[aria-expanded=true]')?.focus({ preventScroll: true })
  }
  const current = totals(s),
    prior = prev && totals(prev)
  const notes = [
    s.districts.length + '개 행정동',
    prev ? '이전 대비' : '등록 대비 실효율',
    prev ? '이전 대비' : '등록 대비 의심률',
    '실효 1대 이하',
  ]
  return (
    <div
      className="summary-deck"
      onKeyDown={(e) => {
        if (e.key === 'Escape' && expanded) close()
      }}
    >
      <div className="stats" ref={buttons}>
        {titles.map((title, i) => {
          const Icon = statIcons[i]
          const diff = prior ? current[i] - prior[i] : 0
          return (
            <button
              key={i}
              className="card stat"
              aria-expanded={expanded && active === i}
              aria-controls="stat-detail"
              onPointerMove={trackLight}
              onClick={() => show({ active: i, expanded: active !== i || !expanded })}
            >
              <ChevronDown className="expand-mark" aria-hidden="true" />
              <span className="stat-name">
                <Icon />
                {title}
              </span>
              <span className="number">
                <Count value={current[i]} />
                <small>{i === 3 ? '개 동' : '대'}</small>
              </span>
              <span className="stat-footer">
                {diff !== 0 && (
                  <span
                    className={diff < 0 ? 'minus' : 'plus'}
                    title={'이전 점검 대비 ' + diff}
                    aria-label={'이전 점검 대비 ' + diff}
                  >
                    {diff < 0 ? '▼' : '▲'} {Math.abs(diff)}
                    {i === 3 ? '개 동' : '대'}
                  </span>
                )}
                {notes[i]}
              </span>
              <Artwork index={i} s={s} map={map} n={current[i]} />
            </button>
          )
        })}
      </div>
      <div className="stat-detail" id="stat-detail" inert={!expanded}>
        <div>
          <section className="card breakdown" data-index={active} aria-label={titles[active] + ' 상세'}>
            <div className="card-title">
              <h2>{active === 3 ? '우선 점검 지역의 실효 측정기' : '행정동별 ' + titles[active]}</h2>
              <span className="count">{areas.length}개 동</span>
              <button className="right icon small" onClick={close} aria-label="상세 접기">
                <X />
              </button>
            </div>
            <div className="rank-bars" key={active}>
              {areas.map((d) => (
                <button
                  key={d.dong}
                  onClick={() => go('devices', { dong: d.dong, flag: metricFilters[active] })}
                >
                  <span>{d.dong}</span>
                  <i>
                    <b style={{ width: (100 * count(d)) / (active === 3 ? d.reg : max) + '%' }} />
                  </i>
                  <strong>
                    {count(d)}
                    {active === 3 ? ' / ' + d.reg : ''}대
                  </strong>
                </button>
              ))}
            </div>
            <div className="breakdown-footer">
              <span className="muted">
                {
                  [
                    '등록 대수가 많은 순서입니다.',
                    '점검 기간에 측정시각이 갱신되고 이상 징후가 없는 기기입니다.',
                    '한 기기에서 여러 유형이 확인돼도 한 대로 셉니다.',
                    '등록 대수 중 실효 기기가 1대 이하인 동입니다.',
                  ][active]
                }
              </span>
              <button
                className="text-btn"
                onClick={() => (active === 3 ? onRisk() : go('devices', { flag: metricFilters[active] }))}
              >
                {['전체 측정기 보기', '실효 측정기 보기', '이상 의심 기기 보기', '진단표에서 보기'][active]}
                <ArrowRight size={16} />
              </button>
            </div>
          </section>
        </div>
      </div>
    </div>
  )
}
function Types({ s, go, guide }: { s: Survey; go: Navigate; guide: () => void }) {
  const counts = flags.map((f) => s.devices.filter((d) => d.flags.includes(f)).length)
  const total = counts.reduce((a, b) => a + b, 0)
  const [sel, setSel] = useState(-1)
  return (
    <section className="card types">
      <div className="card-title">
        <h2>이상 의심 유형</h2>
        <button
          className="info"
          title="판정 기준과 중복 집계 안내"
          aria-label="유형별 판정 기준"
          onClick={guide}
        >
          <Info />
        </button>
        <span className="muted right">중복 포함</span>
      </div>
      <div className="chart-wrap">
        <div className="donut">
          <svg viewBox="0 0 160 160" aria-label="이상 의심 유형 분포">
            {counts.map((n, i) => {
              if (!n) return null
              const arc = (n * 100) / total
              const gap = Math.min(arc / 3, 0.68)
              return (
                <circle
                  key={i}
                  cx="80"
                  cy="80"
                  r="66"
                  pathLength="100"
                  stroke={flagColors[i]}
                  strokeWidth={sel === i ? 25 : 21}
                  fill="none"
                  strokeDasharray={`${arc - gap} ${100 - arc + gap}`}
                  strokeDashoffset={(-counts.slice(0, i).reduce((a, b) => a + b, 0) * 100) / total - gap / 2}
                  transform="rotate(-90 80 80)"
                  opacity={sel < 0 || i === sel ? 1 : 0.5}
                  onMouseEnter={() => setSel(i)}
                  onMouseLeave={() => setSel(-1)}
                  onClick={() => go('devices', { flag: formatFlag(flags[i]) })}
                />
              )
            })}
          </svg>
          <span>
            {sel < 0 ? '전체 판정' : formatFlag(flags[sel])}
            <b>
              {sel < 0 ? total : counts[sel]}
              <small>건</small>
            </b>
          </span>
        </div>
        <div className="type-list">
          {flags.map((f, i) => (
            <button
              key={f}
              className={sel === i ? 'highlight' : ''}
              onFocus={() => setSel(i)}
              onBlur={() => setSel(-1)}
              onMouseEnter={() => setSel(i)}
              onMouseLeave={() => setSel(-1)}
              onClick={() => go('devices', { flag: formatFlag(f) })}
            >
              <i style={{ background: flagColors[i] }} />
              {formatFlag(f)}
              <strong>{counts[i]}건</strong>
              <span>{pct(counts[i], total)}</span>
            </button>
          ))}
        </div>
      </div>
    </section>
  )
}
function DistrictCompare({
  s,
  prev,
  open,
  hover,
  setHover,
}: {
  s: Survey
  prev?: Survey
  open: (d: District) => void
  hover: string
  setHover: (v: string) => void
}) {
  const [view, setView] = useState<'shift' | 'stack'>(prev ? 'shift' : 'stack')
  const mode = !prev && view === 'shift' ? 'stack' : view
  const prevMap = new Map((prev?.districts ?? []).map((d) => [d.dong, d]))
  const maxReg = Math.max(1, ...s.districts.map((d) => Math.max(d.reg, prevMap.get(d.dong)?.reg ?? 0)))
  const rows = s.districts
    .map((d) => {
      const before = prevMap.get(d.dong)
      const held = d.priority === null || (before ? before.priority === null : false)
      const beforeEff = before ? before.eff : d.eff
      const delta = held ? 0 : d.eff - beforeEff
      const devs = s.devices.filter((v) => v.dong === d.dong)
      const singleCounts = flags.map((f) => devs.filter((v) => v.flags.length === 1 && v.flags[0] === f).length)
      const multi = devs.filter((v) => v.flags.length > 1).length
      const eff = devs.filter((v) => !v.flags.length && !v.pending).length
      const pending = devs.filter((v) => v.pending).length
      return { d, beforeEff, delta, held, eff, singleCounts, multi, pending }
    })
    .sort((a, b) =>
      mode === 'shift'
        ? Number(a.held) - Number(b.held) ||
          a.delta - b.delta ||
          a.d.eff / Math.max(1, a.d.reg) - b.d.eff / Math.max(1, b.d.reg) ||
          a.d.dong.localeCompare(b.d.dong, 'ko')
        : Number(a.d.priority === null) - Number(b.d.priority === null) ||
          a.d.eff / Math.max(1, a.d.reg) - b.d.eff / Math.max(1, b.d.reg) ||
          a.d.eff - b.d.eff ||
          a.d.dong.localeCompare(b.d.dong, 'ko'),
    )
  const droppedCount = rows.filter((r) => !r.held && r.delta < 0).length
  const gainedCount = rows.filter((r) => !r.held && r.delta > 0).length
  const netDelta = rows.reduce((sum, r) => sum + (r.held ? 0 : r.delta), 0)
  const shiftSummary =
    droppedCount || gainedCount
      ? [
          droppedCount ? `${droppedCount}개 동 감소` : '',
          gainedCount ? `${gainedCount}개 동 증가` : '',
          `순변화 ${netDelta > 0 ? '+' : ''}${netDelta}대`,
        ]
          .filter(Boolean)
          .join(' · ')
      : '행정동별 실효 대수 변동 없음'
  const hasMulti = rows.some((r) => r.multi > 0)
  const hasPending = rows.some((r) => r.pending > 0)
  const hasAnomaly = rows.some((r) => r.singleCounts[4] > 0)
  return (
    <section className="card compare-card">
      <div className="card-title">
        <h2>{mode === 'shift' ? '행정동별 실효 변화' : '행정동별 측정망 구성'}</h2>
        <span className="muted">
          {mode === 'shift' ? shiftSummary : '등록 기기 대비 실효·이상 유형 비율(기기당 1회 집계)'}
        </span>
        <div className="compare-tabs right" role="group" aria-label="비교 보기">
          {prev && (
            <button aria-pressed={mode === 'shift'} onClick={() => setView('shift')}>
              <TrendingDown size={14} />
              회차 변화
            </button>
          )}
          <button aria-pressed={mode === 'stack'} onClick={() => setView('stack')}>
            <BarChart3 size={14} />
            유형 구성
          </button>
        </div>
      </div>
      {mode === 'shift' ? (
        <>
          <div className="compare-legend">
            <span>
              <i className="dot-prev" />
              {prev!.round}차 실효
            </span>
            <span>
              <i className="dot-curr" />
              {s.round}차 실효
            </span>
            <span>
              <i className="dot-drop" />
              감소 구간
            </span>
            {gainedCount > 0 && (
              <span>
                <i className="dot-gain" />
                증가 구간
              </span>
            )}
            <span className="muted">오른쪽 눈금 기준 · 최대 {maxReg}대</span>
          </div>
          <div className="dumbbell-list">
            {rows.map(({ d, beforeEff, delta, held }) => {
              const xPrev = (beforeEff / maxReg) * 100
              const xCurr = (d.eff / maxReg) * 100
              const xReg = (d.reg / maxReg) * 100
              const left = Math.min(xPrev, xCurr)
              const width = Math.abs(xCurr - xPrev)
              const tone = held ? 'same' : delta < 0 ? 'drop' : delta > 0 ? 'gain' : 'same'
              return (
                <button
                  key={d.dong}
                  className={
                    'dumbbell-row ' +
                    tone +
                    (risk(d) ? ' is-risk' : d.extra ? ' is-watch' : '') +
                    (hover === d.dong ? ' highlight' : '')
                  }
                  onMouseEnter={() => setHover(d.dong)}
                  onMouseLeave={() => setHover('')}
                  onFocus={() => setHover(d.dong)}
                  onBlur={() => setHover('')}
                  onClick={() => open(d)}
                >
                  <span className="db-dong">
                    <strong>{d.dong}</strong>
                    {risk(d) ? (
                      <em className="mini-tag risk">우선</em>
                    ) : d.extra ? (
                      <em className="mini-tag watch">추가</em>
                    ) : null}
                  </span>
                  <span className="db-track" aria-hidden="true">
                    <span className="db-cap" style={{ width: xReg + '%' }} />
                    {!held && width > 0 && (
                      <span className={'db-span ' + tone} style={{ left: left + '%', width: width + '%' }} />
                    )}
                    {!held && <span className="db-dot prev" style={{ left: xPrev + '%' }} />}
                    {!held && <span className={'db-dot curr ' + tone} style={{ left: xCurr + '%' }} />}
                  </span>
                  <span className="db-vals">
                    <b>{held ? '판정 보류' : `${beforeEff} → ${d.eff}대`}</b>
                    <small>/{d.reg}</small>
                  </span>
                  <span className={'db-delta ' + tone}>
                    {held ? '보류' : delta < 0 ? `▼ ${Math.abs(delta)}` : delta > 0 ? `▲ ${delta}` : '유지'}
                  </span>
                </button>
              )
            })}
          </div>
        </>
      ) : (
        <>
          <div className="compare-legend">
            <span>
              <i style={{ background: 'var(--success)' }} />
              실효
            </span>
            {flags.slice(0, hasAnomaly ? 5 : 4).map((f, i) => (
              <span key={f}>
                <i style={{ background: flagColors[i] }} />
                {formatFlag(f)}
              </span>
            ))}
            {hasMulti && (
              <span>
                <i style={{ background: '#6366f1' }} />
                복합 이상
              </span>
            )}
            {hasPending && (
              <span>
                <i style={{ background: '#94a3b8' }} />
                판정 보류
              </span>
            )}
          </div>
          <div className="stack-list">
            {rows.map(({ d, eff, singleCounts, multi, pending }) => {
              const denom = Math.max(1, d.reg)
              const detailText = [
                `실효 ${eff}대`,
                ...flags
                  .map((f, i) => (singleCounts[i] ? `${formatFlag(f)} ${singleCounts[i]}대` : ''))
                  .filter(Boolean),
                multi ? `복합 이상 ${multi}대` : '',
                pending ? `판정 보류 ${pending}대` : '',
              ].join(', ')
              return (
                <button
                  key={d.dong}
                  aria-label={`${d.dong} 등록 ${d.reg}대 중 ${detailText}`}
                  title={`${d.dong} · ${detailText}`}
                  className={'stack-row' + (hover === d.dong ? ' highlight' : '')}
                  onMouseEnter={() => setHover(d.dong)}
                  onMouseLeave={() => setHover('')}
                  onFocus={() => setHover(d.dong)}
                  onBlur={() => setHover('')}
                  onClick={() => open(d)}
                >
                  <span className="db-dong">
                    <strong>{d.dong}</strong>
                    {risk(d) ? (
                      <em className="mini-tag risk">우선</em>
                    ) : d.extra ? (
                      <em className="mini-tag watch">추가</em>
                    ) : null}
                  </span>
                  <span className="stack-bar" aria-hidden="true">
                    {eff > 0 && <i style={{ width: (eff * 100) / denom + '%', background: 'var(--success)' }} />}
                    {singleCounts.map(
                      (c, i) =>
                        c > 0 && (
                          <i
                            key={flags[i]}
                            style={{ width: (c * 100) / denom + '%', background: flagColors[i] }}
                          />
                        ),
                    )}
                    {multi > 0 && <i style={{ width: (multi * 100) / denom + '%', background: '#6366f1' }} />}
                    {pending > 0 && (
                      <i style={{ width: (pending * 100) / denom + '%', background: '#94a3b8' }} />
                    )}
                  </span>
                  <span className="db-vals">
                    <b>
                      {d.eff}/{d.reg}대
                    </b>
                    <small>{d.priority === null ? '보류' : pct(d.eff, d.reg)}</small>
                  </span>
                </button>
              )
            })}
          </div>
        </>
      )}
    </section>
  )
}
type Props = {
  data: import('./domain').Data
  s: Survey
  prev?: Survey
  map: MapData
  go: Navigate
  guide: () => void
}
export function Dashboard({ s, prev, map, go, guide, data }: Props) {
  const [detail, open] = useState<District>()
  const [hover, setHover] = useState('')
  const [filter, setFilter] = useState('전체 행정동')
  const [sort, setSort] = useState('실효 대수순')
  const low = s.districts.filter(risk)
  const rows = useRows()
  const list = (
    filter === '점검 필요' ? low : filter === '추가 검토' ? s.districts.filter((r) => r.extra) : s.districts
  )
    .slice()
    .sort((a, b) =>
      sort === '실효 대수순'
        ? a.eff - b.eff
        : sort === '실효율순'
          ? a.eff / a.reg - b.eff / b.reg
          : a.dong.localeCompare(b.dong, 'ko'),
    )
  const byFlag = (d: District, flag: string) =>
    s.devices.filter((x) => x.dong === d.dong && x.flags.includes(flag)).length
  function exportTable() {
    csv('행정동별_진단표_' + s.end.slice(0, 10), [
      [
        '시작(KST)',
        '종료(KST)',
        '행정동',
        '등록(대)',
        '실효(대)',
        '실효율',
        ...flags,
        '초등학교',
        '복지시설',
        '점검 필요',
        '이전 대비',
        '출처',
        '회차 ID',
        '판정 규칙',
        '추가 검토 근거',
        '전체 판정 보류(대)',
        '근거 버전',
        '원본 회차 버전',
        '신규 무보고(전회 실효, 대)',
        '무보고 전환(전회 보고, 대)',
      ],
      ...list.map((d) => [
        s.start,
        s.end,
        d.dong,
        d.reg,
        d.eff,
        d.priority === null ? '—' : pct(d.eff, d.reg),
        ...flags.map((f) => byFlag(d, f)),
        d.school,
        d.welfare,
        d.priority === null ? '보류' : risk(d) ? '예' : '아니요',
        districtChange(d, prev),
        '대전 스마트시티 데이터허브 · 유성구 · 한국교육시설안전원',
        s.uid,
        s.rule,
        d.extra ?? '',
        d.pending,
        s.revision,
        s.inputRevision,
        d.new_no_report ?? '',
        d.became_no_report ?? '',
      ]),
    ])
  }
  return (
    <>
      <Stats
        map={map}
        s={s}
        prev={prev}
        go={go}
        onRisk={() => {
          setFilter('점검 필요')
          document.querySelector('#diagnosis')?.scrollIntoView({
            behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth',
          })
        }}
      />
      <div className="overview">
        <AirMap map={map} ds={s.districts} prevDs={prev?.districts} open={open} hover={hover} setHover={setHover} />
        <Types s={s} go={go} guide={guide} />
        <Priority
          key={s.start}
          period={s.start}
          low={low}
          prev={prev}
          hover={hover}
          setHover={setHover}
          open={open}
        />
      </div>
      <DistrictCompare s={s} prev={prev} open={open} hover={hover} setHover={setHover} />
      <Insights s={s} go={go} admin={data.actor.role === 'admin'} />
      <section className="card table-card" id="diagnosis">
        <div className="card-title">
          <h2>행정동별 진단표</h2>
          <span className="count">{list.length}</span>
          <div className="controls right">
            <Select
              label="점검 여부"
              value={filter}
              onChange={setFilter}
              options={['전체 행정동', '점검 필요', '추가 검토']}
            />
            <Select
              label="행정동 정렬"
              value={sort}
              onChange={setSort}
              options={['실효 대수순', '실효율순', '가나다순']}
            />
            <button
              className="icon"
              onClick={exportTable}
              aria-label="진단표 CSV 저장"
              title="진단표 CSV 저장"
            >
              <Download />
            </button>
          </div>
        </div>
        <div className="scroll">
          <table className="districts">
            <thead>
              <tr>
                <th>행정동</th>
                <th>점검 상태</th>
                <th>
                  <button onClick={() => setSort(sort === '실효 대수순' ? '실효율순' : '실효 대수순')}>
                    실효 / 등록 <ArrowDownUp size={14} />
                  </button>
                </th>
                <th>실효율</th>
                <th>무보고</th>
                <th>저보고</th>
                <th>간헐 보고</th>
                <th>0 고착</th>
                <th>이상값</th>
                <th>취약시설</th>
                <th>상세</th>
              </tr>
            </thead>
            <tbody ref={rows}>
              {list.map((d) => (
                <tr data-row={d.dong} key={d.dong} onClick={() => open(d)}>
                  <td>
                    <strong>{d.dong}</strong>
                  </td>
                  <td>
                    {d.priority === null ? (
                      <span className="muted">보류</span>
                    ) : risk(d) ? (
                      <Badge>{districtChange(d, prev)}</Badge>
                    ) : (
                      <span className="muted">
                        {d.extra ? '추가 검토' : districtChange(d, prev) === '해제' ? '해제' : '일반'}
                      </span>
                    )}
                  </td>
                  <td>
                    <Meter n={d.eff} total={d.reg} />
                  </td>
                  <td>{d.priority === null ? '—' : pct(d.eff, d.reg)}</td>
                  {['무보고', '저보고', '간헐', '0 고착', '이상값'].map((f) => (
                    <td key={f}>{byFlag(d, f) || '–'}</td>
                  ))}
                  <td>{d.school + d.welfare}곳</td>
                  <td>
                    <button className="icon small" aria-label={d.dong + ' 상세'}>
                      <ChevronRight />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!list.length && <Empty>점검 필요 지역이 없습니다.</Empty>}
      </section>
      {detail && (
        <Modal title={detail.dong + ' 측정망 진단'} close={() => open(undefined)}>
          <div className="row">
            <Badge>
              {detail.priority === null
                ? '보류'
                : risk(detail)
                  ? districtChange(detail, prev)
                  : detail.extra
                    ? '추가 검토'
                    : '일반'}
            </Badge>
            {s.start} ~ {s.end}
          </div>
          <div className="summary">
            <span>
              등록 <b>{detail.reg}대</b>
            </span>
            <span>
              실효 <b>{detail.eff}대</b>
            </span>
            <span>
              실효율 <b>{detail.priority === null ? '—' : pct(detail.eff, detail.reg)}</b>
            </span>
            {prev && (
              <span>
                이전 실효 <b>{prev.districts.find((d) => detail.dong === d.dong)?.eff}대</b>
              </span>
            )}
          </div>
          <h3>판정별 측정기</h3>
          <div className="groups">
            {flags.map((f, i) => (
              <button key={f} onClick={() => go('devices', { dong: detail.dong, flag: formatFlag(f) })}>
                <i style={{ background: flagColors[i] }} />
                {formatFlag(f)}
                <b>{byFlag(detail, f)}대</b>
              </button>
            ))}
          </div>
          {detail.became_no_report != null && detail.nr > 0 && (
            <p>
              현재 무보고 {detail.nr}대 중 전회에 보고가 있었던 기기는 {detail.became_no_report}대입니다. 이
              중 전회에 실효였던 신규 무보고 기기는 {detail.new_no_report}대입니다.
            </p>
          )}
          <h3>권장 조치</h3>
          <p>
            {detail.priority === null
              ? '유효한 판정 자료가 부족해 우선순위를 보류했습니다.'
              : risk(detail)
                ? '실효 기기가 1대 이하입니다. 기기별 이상 징후와 통신 상태를 확인하세요.'
                : detail.extra
                  ? '추가 검토 · ' + detail.extra
                  : '기기별 판정과 이전 점검 대비 변화를 확인하세요.'}
          </p>
          <p>
            실효율 낮은 순 {detail.ranks.eff_pct ?? '—'}위 · 신규 이상 많은 순 {detail.ranks.new ?? '—'}위 ·
            시설 많은 순 {detail.ranks.facilities ?? '—'}위
          </p>
          <p>
            {Object.keys(s.hourly).length
              ? '관측시각과 최근접 측정소를 확인한 뒤 시설에 안내하세요.'
              : '이 기간의 국가측정소 관측 자료는 없습니다.'}
          </p>
          <p>
            초등학교 {detail.school}곳 · 복지시설 {detail.welfare}곳
          </p>
          <div className="actions">
            <button className="btn" onClick={() => go('devices', { dong: detail.dong })}>
              <RadioTower />
              측정기 점검
            </button>
            <button className="btn" onClick={() => go('facilities', { dong: detail.dong })}>
              <Building2 />
              시설 안내
            </button>
            <button className="btn primary" onClick={() => go('notice', { dong: detail.dong })}>
              <FilePenLine />
              점검 건 열기
            </button>
          </div>
        </Modal>
      )}
    </>
  )
}
