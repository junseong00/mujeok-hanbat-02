import { memo, useEffect, useRef, useState } from 'react'
import { LocateFixed, Maximize, Minimize, Minus, Plus } from 'lucide-react'
import {
  risk,
  type District,
  type MapData,
  type Facility,
  type Survey,
  type Station,
  type Navigate,
  kmText,
  nearestAvailable,
} from './domain'
import { Modal } from './ui'

// Label anchors in the projected OSM tile coordinate system. Offset small districts for readability.
const anchors: Record<string, [number, number]> = {
  구즉동: [185, -410],
  관평동: [296, -212],
  전민동: [293, -70],
  신성동: [95, -117],
  노은2동: [-128, -149],
  노은3동: [-147, -40],
  노은1동: [-181, 56],
  온천2동: [133, 45],
  온천1동: [-41, 133],
  학하동: [-184, 201],
  상대동: [-23, 232],
  원신흥동: [185, 230],
  진잠동: [-163, 430],
}
const regionLabels: [string, number, number, boolean][] = [
  ['세종특별자치시', -490, -480, true],
  ['대덕구', 560, -136, true],
  ['동구', 677, 403, true],
  ['서구', 360, 400, true],
  ['계룡산국립공원', -590, 100, false],
  ['계룡시', -560, 515, true],
  ['금강', 570, -492, false],
  ['갑천', 366, 43, false],
  ['대청호', 835, -374, false],
  ['중구', 479, 329, true],
  ['금남면', -325, -244, false],
  ['신탄진동', 530, -326, false],
]
const Background = memo(function Background({ map }: { map: MapData }) {
  const b = map.base
  return (
    <g pointerEvents="none" fill="none" strokeLinecap="round" strokeLinejoin="round">
      <path d={b.field} fill="#edf1ea" />
      <path d={b.park} fill="#dcebe2" />
      <path d={b.urban} fill="#e9edef" />
      <path d={b.water} fill="#b5dbfa" />
      <path d={b.waterway} stroke="#bbdcf9" strokeWidth="4" />
      <path d={b.street} stroke="white" strokeWidth="2.6" />
      <path d={b.rail} stroke="#bcc6d2" strokeWidth="2" strokeDasharray="5 5" />
      <path d={b.road} stroke="#dae0e5" strokeWidth="7" />
      <path d={b.road} stroke="#fff" strokeWidth="5" />
      <path d={b.highway} stroke="#d8dfe6" strokeWidth="10" />
      <path d={b.highway} stroke="white" strokeWidth="7" />
    </g>
  )
})
type MapProps = {
  map: MapData
  ds: District[]
  open: (d: District) => void
  hover: string
  setHover: (d: string) => void
}
const initial = { x: 0, y: 0, z: 1 }
export function AirMap(props: MapProps) {
  const [big, setBig] = useState(false)
  const [rates, setRates] = useState(false)
  const tabs = (
    <div className="mode-tabs" role="group" aria-label="지도 표시">
      <button aria-pressed={!rates} onClick={() => setRates(false)}>
        점검 상태
      </button>
      <button aria-pressed={rates} onClick={() => setRates(true)}>
        실효율
      </button>
    </div>
  )
  return (
    <section className="card map-card">
      <div className="card-title">
        <h2>행정동별 측정망</h2>
        {tabs}
        <button
          className="icon small"
          title="지도 크게 보기"
          aria-label="지도 크게 보기"
          onClick={() => setBig(true)}
        >
          <Maximize />
        </button>
      </div>
      <MapViewport {...props} rates={rates} />
      {big && (
        <Modal title="행정동별 측정망 지도" wide close={() => setBig(false)}>
          {tabs}
          <MapViewport
            rates={rates}
            {...props}
            open={(d) => {
              setBig(false)
              props.open(d)
            }}
            fullscreen={() => setBig(false)}
          />
        </Modal>
      )}
    </section>
  )
}
function MapViewport({
  map,
  ds,
  open,
  hover,
  setHover,
  rates,
  fullscreen,
  layer,
}: MapProps & { rates: boolean; fullscreen?: () => void; layer?: Layer }) {
  const [view, setView] = useState(initial)
  const [size, resize] = useState([640, 460])
  const ref = useRef<HTMLDivElement>(null)
  const pointer = useRef<{ sx: number; sy: number; x: number; y: number; moved: boolean } | null>(null)
  useEffect(() => {
    const observe = new ResizeObserver(([e]) => resize([e.contentRect.width, e.contentRect.height]))
    observe.observe(ref.current!)
    return () => observe.disconnect()
  }, [])
  const [w, h] = size
  const unit = layer ? Math.min(h / 1350, w / 1080) : Math.min(h / 1245, w / 925)
  const scale = unit * view.z
  function zoom(by: number) {
    const z = Math.max(1, Math.min(4, view.z * by))
    setView(z === 1 ? initial : { x: (view.x * z) / view.z, y: (view.y * z) / view.z, z })
  }
  const at = (x: number, y: number) => ({
    left: w / 2 + view.x + x * scale,
    top: h / 2 + view.y + y * scale,
  })
  return (
    <div
      className={'map ' + (fullscreen ? 'bigmap ' : '') + (rates ? 'rates' : '')}
      style={{ touchAction: !fullscreen && view.z === 1 ? 'pan-y pinch-zoom' : 'none' }}
      ref={ref}
      onPointerDown={(e) => {
        if ((e.target as Element).closest('.map-tools,a')) return
        pointer.current = { sx: e.clientX, sy: e.clientY, x: view.x, y: view.y, moved: false }
      }}
      onPointerMove={(e) => {
        const p = pointer.current
        if (!p || !e.buttons) return
        const dx = e.clientX - p.sx,
          dy = e.clientY - p.sy
        if (Math.hypot(dx, dy) > 6) {
          p.moved = true
          e.currentTarget.setPointerCapture(e.pointerId)
        }
        if (p.moved) {
          const clamp = (v: number, n: number) => Math.min(n, Math.max(-n, v))
          setView({ ...view, x: clamp(p.x + dx, 390 * scale), y: clamp(p.y + dy, 585 * scale) })
        }
      }}
      onPointerUp={() => {
        if (pointer.current?.moved) setTimeout(() => (pointer.current = null), 80)
        else pointer.current = null
      }}
      onPointerCancel={() => (pointer.current = null)}
      onClickCapture={(e) => {
        if (pointer.current?.moved) e.stopPropagation()
      }}
      onMouseLeave={() => setHover('')}
    >
      <svg width="100%" height="100%" aria-hidden="true">
        <g transform={`translate(${w / 2 + view.x} ${h / 2 + view.y}) scale(${scale})`}>
          <g className="base-layer">
            <Background map={map} />
          </g>
          {ds.map((d) => (
            <path
              key={d.dong}
              className={
                'area ' + (!layer && !rates && risk(d) ? 'alert ' : '') + (hover === d.dong ? 'focus' : '')
              }
              d={map.areas[d.dong]}
              style={
                rates
                  ? {
                      fill: 'var(--heat)',
                      fillOpacity:
                        hover === d.dong ? 1 : d.priority === null ? 0 : 0.1 + (0.79 * d.eff) / d.reg,
                    }
                  : undefined
              }
              vectorEffect="non-scaling-stroke"
              onClick={() => open(d)}
              onMouseEnter={() => setHover(d.dong)}
              onMouseLeave={() => setHover('')}
            />
          ))}
          <path
            d={map.outline}
            fill="none"
            stroke="#537de5"
            vectorEffect="non-scaling-stroke"
            strokeWidth="1.5"
            pointerEvents="none"
          />
          {!layer && (
            <g fill="#365993" pointerEvents="none">
              <path d="M58 222L75 230H145" fill="none" stroke="#365993" vectorEffect="non-scaling-stroke" />
              <circle cx="58" cy="222" r={2 / scale} />
            </g>
          )}
        </g>
      </svg>
      {!layer &&
        regionLabels
          .filter(([, x, y]) => {
            const pt = at(x, y)
            return pt.left > 42 && pt.left < w - 42 && pt.top > 16 && pt.top < h - 20
          })
          .map(([label, x, y, large]) => (
            <span className={'place ' + (large ? 'large' : '')} key={label} style={at(x, y)}>
              {label}
            </span>
          ))}
      {!layer &&
        ds.map((d) => {
          const [x, y] = anchors[d.dong]
          const percent = d.priority === null ? '보류' : Math.round((100 * d.eff) / d.reg) + '%'
          const label =
            d.dong + (rates ? ' 실효율 ' + percent : '') + ' 실효 ' + d.eff + '대 / 등록 ' + d.reg + '대'
          return (
            <button
              key={d.dong}
              style={at(x, y)}
              aria-label={label}
              className={
                'map-label ' + (!rates && risk(d) ? 'alert ' : '') + (hover === d.dong ? 'focus' : '')
              }
              onClick={() => open(d)}
              onMouseEnter={() => setHover(d.dong)}
              onMouseLeave={() => setHover('')}
              onFocus={() => setHover(d.dong)}
              onBlur={() => setHover('')}
            >
              {rates ? (
                percent
              ) : (
                <>
                  {risk(d) && <i />}
                  {d.dong}
                </>
              )}
              {hover === d.dong && (
                <span className="map-tip">
                  {rates && d.dong + ' · '}실효 {d.eff} / {d.reg}대
                </span>
              )}
            </button>
          )
        })}
      {layer &&
        layer.points.map((point) => {
          const [x, y] = project(map, point)
          return (
            <button
              key={point.id}
              title={point.label}
              aria-label={point.label}
              className={'map-pin ' + point.type}
              style={at(x, y)}
              aria-pressed={layer.active === point.id}
              onClick={() => layer.choose(point.id)}
            />
          )
        })}
      <div className="legend">
        {layer ? (
          <>
            <span>
              <i />
              학교
            </span>
            <span>
              <i />
              복지
            </span>
            <span>
              <i />
              측정소
            </span>
          </>
        ) : rates ? (
          <>
            <span>0%</span>
            <div className="gradient" />
            <span>100%</span>
          </>
        ) : (
          <>
            <span>
              <i />
              일반
            </span>
            <span>
              <i />
              점검 필요
            </span>
          </>
        )}
      </div>
      <div className="map-tools">
        <div>
          <button disabled={view.z >= 4} aria-label="지도 확대" title="확대" onClick={() => zoom(1.4)}>
            <Plus />
          </button>
          <button disabled={view.z <= 1} aria-label="지도 축소" title="축소" onClick={() => zoom(1 / 1.4)}>
            <Minus />
          </button>
        </div>
        <div>
          <button title="전체 영역" aria-label="전체 영역" onClick={() => setView(initial)}>
            <LocateFixed />
          </button>
        </div>
        {fullscreen && (
          <div>
            <button aria-label="큰 지도 닫기" onClick={fullscreen}>
              <Minimize />
            </button>
          </div>
        )}
      </div>
      <div className="credit">
        <a href="https://openfreemap.org/" target="_blank" rel="noreferrer">
          OpenFreeMap
        </a>{' '}
        ©{' '}
        <a href="https://openmaptiles.org/" target="_blank" rel="noreferrer">
          OpenMapTiles
        </a>{' '}
        ·{' '}
        <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">
          © OpenStreetMap
        </a>{' '}
        ·{' '}
        <a href="https://github.com/vuski/admdongkor" target="_blank" rel="noreferrer">
          SGIS / vuski
        </a>
      </div>
    </div>
  )
}

type Pin = { id: string; label: string; type: string; lon: number; lat: number }
type Layer = { points: Pin[]; active: string; choose: (key: string) => void }

function project(map: MapData, p: Pin) {
  const n = 2 ** map.zoom
  return [
    (n * (p.lon / 360 + 0.5) - map.cx) * map.scale,
    ((n * (1 - Math.asinh(Math.tan((p.lat * Math.PI) / 180)) / Math.PI)) / 2 - map.cy) * map.scale,
  ]
}

export function FacilityMap({
  map,
  s,
  facilities,
  stations,
  go,
}: {
  map: MapData
  s: Survey
  facilities: Facility[]
  stations: Station[]
  go: Navigate
}) {
  const [visible, show] = useState(false)
  const [key, choose] = useState('')
  const points: Pin[] = [
    ...facilities.map((f) => ({
      ...f,
      label: f.name + ' · ' + f.id,
      type: f.type === '초등학교' ? 'school' : 'welfare',
    })),
    ...stations.map((p) => ({ ...p, id: p.name, label: p.name + ' 국가측정소', type: 'station' })),
  ]
  const active = points.some((p) => p.id === key) ? key : points[0]?.id
  const selected = facilities.find((f) => f.id === active)
  const observed = selected ? nearestAvailable(selected, s) : undefined
  const reading = s.hourly[active]?.at(-1)
  return (
    <div className="facility-map">
      <button className="text-btn" aria-expanded={visible} onClick={() => show(!visible)}>
        {visible ? <Minus size={16} /> : <Plus size={16} />}시설·국가측정소 지도 {visible ? '접기' : '열기'}
      </button>
      <span>좌표 기준 · 행정동과 운영 상태는 현장 확인 필요</span>
      {visible && (
        <div className="facility-grid">
          <MapViewport
            map={map}
            ds={s.districts}
            rates={false}
            open={() => {}}
            hover=""
            setHover={() => {}}
            layer={{ points, active, choose }}
          />
          <div className="pin-detail">
            <h3>
              시설 {facilities.length}곳 · 측정소 {stations.length}곳
            </h3>
            <select value={active} aria-label="지도 지점 선택" onChange={(e) => choose(e.target.value)}>
              {points.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </select>
            {selected ? (
              <>
                <strong>{selected.name}</strong>
                <p>{selected.address}</p>
                <p>
                  기존 {selected.originalDong} → 좌표 {selected.dong} · {selected.match}
                  <br />
                  {selected.allocation} · 기준 {selected.asOf}
                </p>
                <p>
                  최근접 {selected.station} · {kmText(selected.km)} km
                </p>
                <p>
                  {observed
                    ? observed.name +
                      ' · ' +
                      observed.km.toFixed(2) +
                      ' km · ' +
                      observed.last[0] +
                      ' · PM2.5 ' +
                      observed.last[1] +
                      ' µg/m³'
                    : '해당 기간 국가측정소 자료 없음'}
                </p>
                <button
                  disabled={selected.match === '미배정'}
                  className="btn"
                  onClick={() =>
                    go('notice', { dong: selected.dong, facility: selected.name, facilityId: selected.id })
                  }
                >
                  이 시설 안내 작성
                </button>
              </>
            ) : (
              <>
                <strong>{active} 국가측정소</strong>
                <p>
                  {reading ? reading[0] + ' · PM2.5 ' + reading[1] + ' µg/m³' : '해당 기간 관측 자료 없음'}
                </p>
              </>
            )}
            <small>겹치는 지점과 지도 범위 밖의 측정소는 목록에서 선택하세요. 거리는 직선거리입니다.</small>
          </div>
        </div>
      )}
    </div>
  )
}
