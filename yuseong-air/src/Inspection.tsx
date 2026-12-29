import { useState } from 'react'
import {
  ArrowDownUp,
  ArrowUp,
  ArrowDown,
  Download,
  ChevronRight,
  FilePenLine,
  RadioTower,
  Info,
} from 'lucide-react'
import {
  type Survey,
  type Device,
  type Data,
  type Navigate,
  flags,
  formatFlag,
  change,
  rules,
  rate,
  pct,
  risk,
  exportDevices,
  csv,
  nearestAvailable,
} from './domain'
import { useRows } from './motion'
import { Select, Segments, SearchBox, Pagination, Badge, Empty, Modal } from './ui'

export type Props = {
  s: Survey
  prev?: Survey
  data: Data
  index: number
  q: URLSearchParams
  go: Navigate
}
const all = '전체 행정동'
function options(s: Survey) {
  return s.districts.map((d) => d.dong).sort((a, b) => a.localeCompare(b, 'ko'))
}
function match(d: Device, f: string) {
  if (f === '이상 의심') return d.flags.length > 0
  if (f === '실효') return !d.flags.length
  return f === '전체 판정' || d.flags.map(formatFlag).includes(f)
}
export function Devices({ s, prev, q, go }: Props) {
  const [dong, setDong] = useState(q.get('dong') || all)
  const [flag, setFlag] = useState(q.get('flag') || '전체 판정')
  const [status, setStatus] = useState('전체 변화')
  const [term, search] = useState(q.get('search') || '')
  const [page, setPage] = useState(0)
  const [selected, open] = useState<Device>()
  const [sort, sortBy] = useState<{ field: 'updates' | 'silence'; asc: boolean }>()
  const rows = useRows(page, status)
  const header = (field: 'updates' | 'silence', name: string) => {
    const asc = sort?.field === field ? sort.asc : undefined
    const Icon = asc === undefined ? ArrowDownUp : asc ? ArrowUp : ArrowDown
    return (
      <th aria-sort={asc === undefined ? 'none' : asc ? 'ascending' : 'descending'}>
        <button
          onClick={() => {
            setPage(0)
            const first = field === 'updates'
            if (asc === undefined) sortBy({ field, asc: first })
            else if (asc === first) sortBy({ field, asc: !first })
            else sortBy(undefined)
          }}
        >
          {name}
          <Icon size={14} />
        </button>
      </th>
    )
  }
  const sorted = s.districts.flatMap((d) =>
    s.devices
      .filter((v) => v.dong === d.dong)
      .sort((a, b) => Number(!!b.flags.length) - Number(!!a.flags.length) || a.updates - b.updates),
  )
  const list = sorted.filter(
    (d) =>
      (dong === all || d.dong === dong) &&
      match(d, flag) &&
      (status === '전체 변화' || change(d, prev) === status) &&
      d.id.includes(term.trim().toUpperCase()),
  )
  if (sort) list.sort((a, b) => (a[sort.field] - b[sort.field]) * (sort.asc ? 1 : -1))
  const size = 12
  return (
    <>
      <section className="card table-card">
        <div className="card-title">
          <h2>측정기 목록</h2>
          <span className="count">{list.length}대</span>
          <button
            className="btn primary right"
            disabled={!list.length}
            onClick={() => exportDevices(s, list, prev)}
          >
            <Download />
            점검표 내보내기
          </button>
        </div>
        <div className="controls filters" onChangeCapture={() => setPage(0)}>
          {prev && (
            <Segments
              label="이전 점검 대비"
              value={status}
              onChange={(v) => {
                setPage(0)
                setStatus(v)
              }}
              options={['전체 변화', '신규', '지속', '해제']}
            />
          )}
          <Select label="행정동" value={dong} onChange={setDong} options={[all, ...options(s)]} />
          <Select
            label="판정"
            value={flag}
            onChange={setFlag}
            options={['전체 판정', '실효', '이상 의심', ...flags.map(formatFlag)]}
          />
          <SearchBox placeholder="측정기 ID 검색" value={term} onChange={search} />
          <button
            className="text-btn"
            onClick={() => {
              setPage(0)
              sortBy(undefined)
              setFlag('전체 판정')
              setDong(all)
              setStatus('전체 변화')
              search('')
            }}
          >
            초기화
          </button>
        </div>
        <div className="scroll">
          <table className="device-table">
            <thead>
              <tr>
                <th>행정동</th>
                <th>측정기 ID</th>
                <th>판정</th>
                <th>변화</th>
                {header('updates', '보고율')}
                {header('silence', '최장 무갱신')}
                <th>마지막 측정시각</th>
                <th>근거</th>
              </tr>
            </thead>
            <tbody ref={rows}>
              {list.slice(page * size, (page + 1) * size).map((d) => (
                <tr data-row={d.id} key={d.id} onClick={() => open(d)}>
                  <td>
                    <strong>{d.dong}</strong>
                  </td>
                  <td className="mono">{d.id}</td>
                  <td>
                    <div className="tags">
                      {(d.flags.length ? d.flags : ['실효']).map((f) => (
                        <Badge key={f}>{formatFlag(f)}</Badge>
                      ))}
                    </div>
                  </td>
                  <td>{change(d, prev)}</td>
                  <td>{rate(d, s)}</td>
                  <td>{d.silence}분</td>
                  <td>{d.last}</td>
                  <td>
                    <button className="icon small" aria-label={d.id + ' 근거'}>
                      <ChevronRight />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!list.length && <Empty>조건에 맞는 기기가 없습니다.</Empty>}
        <Pagination page={page} size={size} count={list.length} setPage={setPage} />
      </section>
      <p className="footnote">
        대전 스마트시티 데이터허브 · 기기별 판정은 중복될 수 있습니다. 마지막 측정시각은 점검 이전일 수
        있습니다.
      </p>
      {selected && (
        <Modal title={selected.dong + ' 측정기 판정 근거'} close={() => open(undefined)}>
          <Evidence d={selected} s={s} prev={prev} />
          <div className="actions">
            <button
              className="btn"
              onClick={() =>
                csv(selected.id + '_측정기록', [
                  [
                    '수집시각(KST)',
                    '측정시각(KST)',
                    'PM2.5(µg/m³)',
                    'PM10(µg/m³)',
                    '상태 코드',
                    '구간',
                    '출처',
                  ],
                  ...selected.obs.map((r, i) => [
                    s.times[i],
                    ...r,
                    i === 0
                      ? '기준'
                      : selected.codes[i - 1] === 'x'
                        ? '제외'
                        : selected.codes[i - 1] === 'r'
                          ? '갱신'
                          : '무갱신',
                    '대전 스마트시티 데이터허브',
                  ]),
                ])
              }
            >
              <Download />
              측정 기록 CSV
            </button>
            <button
              className="btn primary"
              onClick={() => go('notice', { dong: selected.dong, id: selected.id })}
            >
              <FilePenLine />
              점검 건 열기
            </button>
          </div>
        </Modal>
      )}
    </>
  )
}
export function Evidence({ d, s, prev }: { d: Device; s: Survey; prev?: Survey }) {
  const [pos, setPos] = useState(s.times.length - 1)
  const [time, pm25, pm10, code] = d.obs[pos]
  const pd = prev?.devices.find((x) => x.id === d.id)
  const station = d.dong === '상대동' ? '상대동(대전)' : d.dong
  const hours = s.hourly[station]
  const max = Math.max(10, ...d.obs.flatMap((v) => [v[1], v[2]]), ...(hours ?? []).map((v) => v[1]))
  const scale = (x: number) => (x / (s.times.length - 1)) * 560
  const points = (k: 1 | 2) => d.obs.map((v, i) => scale(i) + ',' + (112 - (104 * v[k]) / max)).join(' ')
  const hourIndex = new Map(s.times.map((t, i) => [t, i]))
  const comparable = hours?.filter(([t]) => hourIndex.has(t)) ?? []
  const hourlyValue = comparable.find(([t]) => t === s.times[pos])?.[1]
  return (
    <>
      <div className="row">
        <strong className="mono">{d.id}</strong>
        {(d.flags.length ? d.flags : ['실효']).map((f) => (
          <Badge key={f}>{formatFlag(f)}</Badge>
        ))}
      </div>
      <div className="summary">
        <span>
          보고율<b>{rate(d, s)}</b>
        </span>
        <span>
          갱신 / 유효 구간
          <b>
            {d.updates} / {s.valid}
          </b>
        </span>
        <span>
          최장 무갱신<b>{d.silence}분</b>
        </span>
        <span>
          PM2.5 0 비율<b>{pct(d.zero, d.positive)}</b>
        </span>
      </div>
      {d.flags.map((f) => (
        <p key={f}>
          <strong>{formatFlag(f)}</strong>　{rules[flags.indexOf(f)]}
        </p>
      ))}
      <p>
        PM10 양수 관측 {d.positive}회 중 PM2.5가 0인 관측 {d.zero}회 · 동일 측정시각 제외
      </p>
      {pd && (
        <p>
          이전 점검　{pd.flags.map(formatFlag).join(' · ') || '실효'}　보고율 {rate(pd, prev!)}　
          {change(d, prev) !== '—' && <Badge>{change(d, prev)}</Badge>}
        </p>
      )}
      <h3>수집 시점별 측정 기록</h3>
      <div className="readings">
        <div className="row">
          <b>PM2.5　{pm25}</b>
          <b>PM10　{pm10}</b>
          <span>µg/m³</span>
        </div>
        {comparable.length > 0 && (
          <div className="station-label">
            ● {station} 국가측정소 PM2.5 {hourlyValue == null ? '· 매시 정각' : hourlyValue + ' µg/m³'}
          </div>
        )}
        <svg
          viewBox="0 0 560 124"
          onPointerMove={(e) => {
            const r = e.currentTarget.getBoundingClientRect()
            setPos(
              Math.max(
                0,
                Math.min(
                  s.times.length - 1,
                  Math.round(((e.clientX - r.left) / r.width) * (s.times.length - 1)),
                ),
              ),
            )
          }}
        >
          {[8, 60, 112].map((y) => (
            <line key={y} x1="0" x2="560" y1={y} y2={y} stroke="#dae4ef" strokeDasharray="4 4" />
          ))}
          <polyline fill="none" points={points(2)} stroke="#14b69e" strokeWidth="2" />
          <polyline fill="none" points={points(1)} stroke="#4066ec" strokeWidth="2" />
          {comparable.map(([t, v]) => (
            <circle
              key={t}
              cx={scale(hourIndex.get(t)!)}
              cy={112 - (104 * v) / max}
              r="4"
              fill="#ec803d"
              stroke="white"
            >
              <title>
                {t} · {station} PM2.5 {v} µg/m³
              </title>
            </circle>
          ))}
          <line x1={scale(pos)} x2={scale(pos)} y1="0" y2="115" stroke="#5b6780" />
          {[1, 2].map((k) => (
            <circle
              key={k}
              cx={scale(pos)}
              cy={112 - (104 * d.obs[pos][k as 1 | 2]) / max}
              r="4"
              fill={k === 1 ? '#4066ec' : '#14b69e'}
            />
          ))}
        </svg>
        <input
          type="range"
          min="0"
          max={s.times.length - 1}
          value={pos}
          aria-label="수집 시점"
          onChange={(e) => setPos(Number(e.target.value))}
        />
        <div className="row between">
          <span>{s.start.slice(5)}</span>
          <span>{s.end.slice(5)}</span>
        </div>
        <p>
          수집　{s.times[pos]}　
          {pos === 0
            ? '시작'
            : d.codes[pos - 1] === 'x'
              ? '판정 제외'
              : d.codes[pos - 1] === 'r'
                ? '갱신'
                : '무갱신'}
          <br />
          측정　{time}　상태 코드 {code}
        </p>
      </div>
      {hours ? (
        <p>
          같은 동의 {station} 국가측정소 · 해당 기간 PM2.5 {Math.min(...hours.map((h) => h[1]))}~
          {Math.max(...hours.map((h) => h[1]))} µg/m³ (에어코리아)
        </p>
      ) : (
        <p>같은 행정동 이름으로 대조할 수 있는 해당 기간 국가측정소 자료가 없습니다.</p>
      )}
    </>
  )
}
export function Facilities({ s, data, q, go }: Props) {
  const [dong, setDong] = useState(q.get('dong') || '점검 필요 지역')
  const [category, setCategory] = useState('전체 유형')
  const [term, search] = useState(q.get('search') || '')
  const [page, setPage] = useState(0)
  const [order, sort] = useState('가까운 순')
  const rows = useRows(page, category)
  const size = 10
  const low = s.districts.filter(risk).map((d) => d.dong)
  const list = data.facilities
    .map((f, row) => ({ ...f, row }))
    .filter(
      (f) =>
        (dong === all || dong === f.dong || (dong === '점검 필요 지역' && low.includes(f.dong))) &&
        (category === '전체 유형' || category === f.type) &&
        f.name.toLowerCase().includes(term.trim().toLowerCase()),
    )
    .sort((a, b) => (a.km - b.km) * (order === '가까운 순' ? 1 : -1))
    .map((f) => ({ ...f, alt: nearestAvailable(f, s, data.stations) }))
  function exportList() {
    csv('시설별_대체측정소_' + s.end.slice(0, 10), [
      [
        '시작(KST)',
        '종료(KST)',
        '행정동',
        '유형',
        '시설',
        '최근접 국가측정소',
        '직선거리(km)',
        '관측 가능 측정소',
        '관측소 거리(km)',
        '관측시각(KST)',
        'PM2.5(µg/m³)',
        '출처',
      ],
      ...list.map((f) => [
        s.start,
        s.end,
        f.dong,
        f.type,
        f.name,
        f.station,
        f.km,
        f.alt?.name || '',
        f.alt?.km.toFixed(2) || '',
        f.alt?.last[0] || '',
        f.alt?.last[1] ?? '',
        '유성구 · 한국교육시설안전원 · 한국환경공단 에어코리아 (공공누리 제3유형)',
      ]),
    ])
  }
  return (
    <>
      <section className="card table-card">
        <div className="card-title">
          <h2>시설별 대체 측정소</h2>
          <span className="count">{list.length}곳</span>
          <button className="btn primary right" disabled={!list.length} onClick={exportList}>
            <Download />
            안내표 내보내기
          </button>
        </div>
        <div className="controls filters" onChangeCapture={() => setPage(0)}>
          <Segments
            label="시설 유형"
            options={['전체 유형', '초등학교', '복지시설']}
            value={category}
            onChange={(v) => {
              setPage(0)
              setCategory(v)
            }}
          />
          <Select
            label="행정동"
            options={['점검 필요 지역', all, ...options(s)]}
            value={dong}
            onChange={setDong}
          />
          <Select label="거리 정렬" options={['가까운 순', '먼 순']} value={order} onChange={sort} />
          <SearchBox value={term} onChange={search} placeholder="시설명 검색" />
        </div>
        <div className="message">
          <Info />
          {Object.keys(s.hourly).length
            ? '점검 기간 중 PM2.5 관측값이 있는 측정소 가운데 가장 가까운 곳의 마지막 관측값입니다.'
            : '2차 점검 기간에 해당하는 에어코리아 관측 자료가 없습니다. 1차 점검을 선택하면 당시의 관측값을 볼 수 있습니다.'}
        </div>
        <div className="scroll">
          <table className="facility-table">
            <thead>
              <tr>
                <th>행정동</th>
                <th>유형</th>
                <th>시설명</th>
                <th>최근접 측정소</th>
                <th>직선거리</th>
                <th>관측 가능 측정소</th>
                <th>PM2.5 (µg/m³)</th>
                <th>관측시각</th>
                <th>조치</th>
              </tr>
            </thead>
            <tbody ref={rows}>
              {list.slice(page * size, (page + 1) * size).map((f) => (
                <tr key={f.row} data-row={f.row}>
                  <td>{f.dong}</td>
                  <td>{f.type}</td>
                  <td>
                    <strong>{f.name}</strong>
                  </td>
                  <td>{f.station}</td>
                  <td>{f.km.toFixed(2)} km</td>
                  <td>{f.alt ? f.alt.name + ' · ' + f.alt.km.toFixed(2) + ' km' : '자료 없음'}</td>
                  <td>{f.alt?.last[1] ?? '—'}</td>
                  <td>{f.alt?.last[0] ?? '—'}</td>
                  <td>
                    <button
                      className="text-btn"
                      onClick={() => go('notice', { dong: f.dong, facility: f.name })}
                    >
                      안내 작성
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!list.length && <Empty>이 조건으로 등록된 시설이 없습니다.</Empty>}
        <Pagination page={page} size={size} count={list.length} setPage={setPage} />
      </section>
      <p className="footnote">
        <RadioTower size={16} />
        대전·세종 국가측정소 {data.stations.length}곳 기준 직선거리 · 관측값은 시설 자체의 농도를 의미하지
        않습니다.
        <br />
        유성구 복지시설 · 한국교육시설안전원 · 한국환경공단 에어코리아 (공공누리 제3유형)
      </p>
    </>
  )
}
