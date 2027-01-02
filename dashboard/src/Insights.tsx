import { useEffect, useRef, useState, useMemo } from 'react'
import { Activity, ArrowRight, ChevronRight, Clock3, Database, Search, Sparkles, X, AlertTriangle, Radar } from 'lucide-react'
import { api, identity, pct, type Navigate, type Page, type Survey } from './domain'
import { Modal } from './ui'

type Props = { s: Survey; go: Navigate }
type Answer = {
  method: string
  uid?: string
  period?: string
  rule?: string
  reason: string
  rows: { title: string; text: string; page: Page; params: Record<string, string> }[]
}

function Ask({ s, go, close }: { close: () => void } & Props) {
  const [message, write] = useState('')
  const [result, set] = useState<Answer>()
  const [busy, wait] = useState(false)
  const [error, warn] = useState(false)
  const controller = useRef<AbortController>(undefined)
  async function query(question: string, ai: boolean) {
    controller.current?.abort()
    const current = new AbortController()
    controller.current = current
    wait(true)
    warn(false)
    try {
      const response = await api<Answer>('ask', { ...identity(s), question, ai }, current.signal)
      if (!current.signal.aborted) set(response)
    } catch {
      if (!current.signal.aborted) warn(true)
    } finally {
      if (controller.current === current) wait(false)
    }
  }
  useEffect(() => {
    query('정기 점검 요약', false)
    return () => controller.current?.abort()
  }, [])
  return (
    <Modal title="점검 요약과 질문" close={close}>
      <p>
        회차를 지정하지 않으면 {s.round}차 기록을 조회합니다. AI는 질문을 분류하고 서버에서 근거를 대조합니다.
      </p>
      <form
        className="ask-form"
        onSubmit={(e) => {
          e.preventDefault()
          if (!busy && message.trim()) query(message, true)
        }}
      >
        <input
          aria-label="점검 질문"
          value={message}
          maxLength={240}
          disabled={busy}
          placeholder="지난 점검과 비교해 어디를 먼저 확인할까?"
          onChange={(e) => write(e.target.value)}
        />
        {busy ? (
          <button type="button" className="btn" onClick={() => controller.current?.abort()}>
            <X />
            취소
          </button>
        ) : (
          <button className="btn primary" disabled={!message.trim()}>
            <Sparkles />
            질문
          </button>
        )}
      </form>
      <div className="shortcuts">
        {[
          '정기 점검 요약',
          '우선 점검 지역',
          '동시 미갱신 후보',
          '노은2동 무보고 전환',
          '0110 판정',
          '상대동 학교',
        ].map((q) => (
          <button
            key={q}
            disabled={busy}
            onClick={() => {
              write(q)
              query(q, false)
            }}
          >
            {q}
          </button>
        ))}
        <button disabled={busy || !message.trim()} onClick={() => query(message, false)}>
          <Search size={14} />
          기록 검색
        </button>
      </div>
      {error && <p role="alert">질문을 처리하지 못했습니다. 회차와 서버 연결을 확인하세요.</p>}
      {busy ? (
        <p aria-live="polite">점검 근거를 찾는 중입니다.</p>
      ) : (
        result && (
          <>
            <p className="answer-meta">
              {result.method} · {result.uid} {result.period} · {result.rule}
            </p>
            {!result.rows.length && <p className="message warn">{result.reason}</p>}
            <div className="answer-list">
              {result.rows.map((r, i) => (
                <button
                  key={i}
                  onClick={() => {
                    close()
                    go(r.page, r.params)
                  }}
                >
                  <span>
                    <strong>{r.title}</strong>
                    {r.text}
                  </span>
                  <ChevronRight size={16} />
                </button>
              ))}
            </div>
          </>
        )
      )}
    </Modal>
  )
}

export function AskButton(props: Props) {
  const [open, show] = useState(false)
  return (
    <>
      <button className="text-btn ask-launch" onClick={() => show(true)}>
        <Sparkles size={16} />
        요약·질문
      </button>
      {open && <Ask {...props} close={() => show(false)} />}
    </>
  )
}

type Stats = {
  scheduled: number
  saved: number
  missing: number
  longest_missing_min: number
  counts: Record<string, number>
}
type Live = {
  available: boolean
  unpublished: number
  as_of: string
  start: string | null
  status: string | null
  total: Stats
  daily: Record<string, Stats>
}

function Collection({ admin }: { admin: boolean }) {
  const [busy, wait] = useState(false)
  const [error, warnRefresh] = useState(false)
  async function refresh() {
    wait(true)
    warnRefresh(false)
    try {
      await api('refresh', {})
      location.reload()
    } catch {
      warnRefresh(true)
      wait(false)
    }
  }
  const [state, update] = useState<Live>()
  const [failed, fail] = useState(false)
  useEffect(() => {
    let active = true
    const poll = () =>
      api<Live>('collection')
        .then((value) => {
          if (active) {
            update(value)
            fail(false)
          }
        })
        .catch(() => {
          if (active) fail(true)
        })
    poll()
    const timer = window.setInterval(poll, 60000)
    return () => {
      active = false
      clearInterval(timer)
    }
  }, [])
  const status = state?.status
  const warn = failed || (state && (!state.start || (status && status !== 'saved' && status !== 'pending')))
  const total = state?.total
  const pillText = failed
    ? '조회 실패'
    : !state
      ? '조회 중'
      : !state.available
        ? '대기'
        : !state.start
          ? '착수 전'
          : warn
            ? '주의'
            : status === 'pending'
              ? '응답 대기'
              : '정상 수집'
  const pillClass = failed || (state?.start && warn) ? 'warn' : state?.start ? 'ok' : 'idle'
  return (
    <div className="collector">
      <div className="collector-head">
        <h3>
          <Activity size={17} />
          연속 수집 <span className={'status-dot ' + (warn ? 'attention' : '')} />
        </h3>
        <span className={'pill-status ' + pillClass}>{pillText}</span>
      </div>
      <p aria-live="polite">
        {failed
          ? '원장 조회 실패 · 수집 상태 확인 필요'
          : !state
            ? '원장 조회 중'
            : !state.available
              ? '원장 없음 · 상태 미확인'
              : !state.start
                ? '수집 시작 전 · 인증 설정 확인 필요'
                : warn
                  ? '수집 이상 · 최근 예정 회차 미저장'
                  : status === 'pending'
                    ? '응답 대기 중'
                    : '최근 저장 기록 확인'}
      </p>
      {state?.start && total ? (
        <>
          <div className="collect-meter" aria-hidden="true">
            <i style={{ width: total.scheduled ? `${(100 * total.saved) / total.scheduled}%` : '0%' }} />
          </div>
          <p>
            정상 저장 {total.saved} / 예정 {total.scheduled}회 · {pct(total.saved, total.scheduled)}
            <br />
            누락 {total.missing}회 · 최장 연속 누락 {total.longest_missing_min}분
          </p>
          <details>
            <summary>일별 저장·누락</summary>
            {Object.entries(state.daily).map(([day, v]) => (
              <p key={day}>
                {day} · 저장 {v.saved}/{v.scheduled}회 · 누락 {pct(v.missing, v.scheduled)} · 최장{' '}
                {v.longest_missing_min}분
              </p>
            ))}
            <small>지금까지 도래한 5분 예정 횟수 기준 · 응답 대기는 누락에서 제외</small>
          </details>
        </>
      ) : !failed && state && !state.start ? (
        <div className="collect-standby">
          <span>보관된 1·2차 점검 회차 기준으로 분석 중</span>
          <span>5분 주기 · 28일 원장 자동 집계 대기</span>
        </div>
      ) : null}
      {!!state?.unpublished && (
        <p>
          새 점검 회차 {state.unpublished}개 ·{' '}
          {admin ? (
            <button className="text-btn" disabled={busy} onClick={refresh}>
              {busy ? '자료 검증 중…' : '회차 불러오기'}
            </button>
          ) : (
            '관리자 갱신 필요'
          )}
        </p>
      )}
      {error && <p role="alert">원자료 검증 또는 갱신 실패 · 기존 회차 유지</p>}
      <small>
        {state?.as_of ? state.as_of.slice(0, 19).replace('T', ' ') + ' KST · ' : ''}선택 회차와 별도 집계
      </small>
    </div>
  )
}

function IntervalStrip({ s }: { s: Survey }) {
  const total = s.intervals.length
  const anomalies = useMemo(
    () =>
      s.intervals
        .map((kind, i) => ({ kind, i }))
        .filter((item) => item.kind !== 'valid'),
    [s.intervals],
  )
  const label = total
    ? `수집 구간 ${s.valid}개 유효, 허브 정지 ${s.stalled}개, 공백 ${s.gaps}개` +
      (s.unknown ? `, 구분 불가 ${s.unknown}개` : '')
    : '수집 구간 자료 없음'
  return (
    <div className="interval-strip-wrap">
      <div className="interval-strip" role="img" aria-label={label}>
        <svg viewBox="0 0 360 12" preserveAspectRatio="none">
          <rect
            x="0"
            y="1"
            width="360"
            height="10"
            rx="5"
            fill={total && s.valid > 0 ? '#14b8a6' : '#94a3b8'}
            fillOpacity={total && s.valid > 0 ? '0.82' : '0.45'}
          />
          {total > 0 &&
            anomalies.map(({ kind, i }) => {
              const x = (i / total) * 360
              const w = Math.max(4, 360 / total)
              const fill = kind === 'gap' ? '#f43f5e' : kind === 'stalled' ? '#f59e0b' : '#94a3b8'
              const name = kind === 'gap' ? '수집 공백' : kind === 'stalled' ? '허브 정지' : '구분 불가'
              return (
                <rect key={i} x={Math.min(360 - w, x)} y="0" width={w} height="12" rx="2" fill={fill}>
                  <title>
                    {s.times[i]} ~ {s.times[i + 1]} · {name}
                  </title>
                </rect>
              )
            })}
        </svg>
      </div>
      <div className="interval-meta">
        <span>{s.start.slice(5)}</span>
        <span className="interval-keys">
          <i className="k-valid" />
          유효 {s.valid}
          <i className="k-stall" />
          정지 {s.stalled}
          <i className="k-gap" />
          공백 {s.gaps}
          {s.unknown > 0 && (
            <>
              <i className="k-unknown" />
              구분 불가 {s.unknown}
            </>
          )}
        </span>
        <span>{s.end.slice(5)}</span>
      </div>
    </div>
  )
}

function heatTone(ratio: number) {
  if (ratio <= 0) return { bg: 'var(--heat-0)', high: false }
  if (ratio < 0.2) return { bg: 'var(--heat-1)', high: false }
  if (ratio < 0.4) return { bg: 'var(--heat-2)', high: false }
  if (ratio < 0.65) return { bg: 'var(--heat-3)', high: true }
  return { bg: 'var(--heat-4)', high: true }
}

// End-of-interval KST hour. Each device contributes at most once per hour.
// An excluded interval contributes neither a zero nor an observation.
function Heatmap({ s, go }: Props) {
  const [hour, choose] = useState<number>()
  const [threshold, setThreshold] = useState(true)
  const cells = useMemo(() => {
    const grid = s.districts.map((r) => ({
      dong: r.dong,
      hours: Array.from({ length: 24 }, () => ({ n: 0, ids: [] as string[] })),
    }))
    const indices = s.times.slice(1).map((t) => Number(t.slice(11, 13)))
    const stamps = s.times.map((t) => Date.parse(t.replace(' ', 'T') + '+09:00'))
    for (const v of s.devices) {
      const row = grid.find((r) => r.dong === v.dong)!
      const valid = new Set<number>(),
        missed = new Set<number>()
      let minutes = 0
      for (let i = 0; i < indices.length; i++) {
        if (v.codes[i] === 'x') {
          if (s.intervals[i] !== 'stalled' || !v.obs[i] || !v.obs[i + 1]) minutes = 0
          continue
        }
        valid.add(indices[i])
        const before = minutes
        minutes = v.codes[i] === '-' ? minutes + (stamps[i + 1] - stamps[i]) / 60000 : 0
        if (threshold ? before < 30 && minutes >= 30 : minutes > 0) missed.add(indices[i])
      }
      for (const h of valid) row.hours[h].n++
      for (const h of missed) row.hours[h].ids.push(v.id)
    }
    return grid
  }, [s, threshold])

  const hourlyTotals = useMemo(() => {
    const totals = Array.from({ length: 24 }, (_, h) =>
      cells.reduce((sum, r) => sum + r.hours[h].ids.length, 0),
    )
    const max = Math.max(1, ...totals)
    const peakHour = totals.indexOf(Math.max(...totals))
    return { totals, max, peakHour, peakVal: totals[peakHour] }
  }, [cells])

  return (
    <details className="heat">
      <summary>
        <Clock3 size={16} />
        <span>시간대별 미갱신 히트맵</span>
        <span className="heat-preview" aria-hidden="true">
          <svg viewBox="0 0 120 20" width="120" height="20">
            {hourlyTotals.totals.map((val, h) => {
              const barH = val ? Math.max(3, (val / hourlyTotals.max) * 18) : 2
              return (
                <rect
                  key={h}
                  x={h * 5}
                  y={20 - barH}
                  width="3.6"
                  height={barH}
                  rx="1.2"
                  fill={val === hourlyTotals.peakVal && val > 0 ? '#f43f5e' : val > 0 ? '#3b82f6' : '#cbd5e1'}
                  fillOpacity={val > 0 ? 0.85 : 0.45}
                />
              )
            })}
          </svg>
          {hourlyTotals.peakVal > 0 && (
            <em className="peak-chip">
              최다 {hourlyTotals.peakHour}시 · {hourlyTotals.peakVal}대
            </em>
          )}
        </span>
      </summary>
      <div className="heat-toolbar">
        <div className="shortcuts" aria-label="미갱신 표시 기준">
          <button aria-pressed={threshold} onClick={() => setThreshold(true)}>
            30분 도달
          </button>
          <button aria-pressed={!threshold} onClick={() => setThreshold(false)}>
            모든 미갱신
          </button>
        </div>
        <div className="heat-scale" aria-hidden="true">
          <span>낮음</span>
          <i style={{ background: 'var(--heat-0)' }} />
          <i style={{ background: 'var(--heat-1)' }} />
          <i style={{ background: 'var(--heat-2)' }} />
          <i style={{ background: 'var(--heat-3)' }} />
          <i style={{ background: 'var(--heat-4)' }} />
          <span>높음</span>
        </div>
      </div>
      <p>
        {threshold
          ? '연속 미갱신이 30분을 처음 넘기거나 30분에 도달한 구간을 셉니다. 실제 장애가 시작된 시각은 알 수 없습니다.'
          : '한 번 이상 미갱신한 기기를 셉니다.'}{' '}
        구간 종료 시각(KST) 기준이며, 색이 진할수록 비교 가능한 기기 중 해당 비율이 높습니다.
      </p>
      <p>
        허브 정지·수집 공백·결측은 제외합니다. ‘—’는 비교 자료 없음, 0은 해당 기기가 없습니다. 칸을 누르면
        해당 기기를 확인할 수 있습니다.
      </p>
      <div className="heat-scroll">
        <div className="heat-row heat-head">
          <b>시간</b>
          {Array.from({ length: 24 }, (_, i) => (
            <span
              key={i}
              className={
                hourlyTotals.totals[i] === hourlyTotals.peakVal && hourlyTotals.peakVal > 0 ? 'peak-col' : ''
              }
            >
              {i}
            </span>
          ))}
        </div>
        {cells.map((r) => (
          <div key={r.dong} className="heat-row">
            <b>{r.dong}</b>
            {r.hours.map((c, h) => {
              const ratio = c.n ? c.ids.length / c.n : 0
              const tone = heatTone(ratio)
              const title =
                r.dong +
                ' ' +
                h +
                '시 · ' +
                (c.n
                  ? c.ids.length + ' / ' + c.n + (threshold ? '대 30분 도달' : '대 미갱신')
                  : '비교 자료 없음')
              return (
                <button
                  aria-label={title}
                  title={title}
                  key={h}
                  disabled={!c.ids.length}
                  data-high={tone.high}
                  data-empty={!c.n}
                  onFocus={() => choose(h)}
                  onMouseEnter={() => choose(h)}
                  onClick={() => go('devices', { dong: r.dong, ids: c.ids.join(',') })}
                  style={{
                    background: tone.bg,
                  }}
                >
                  {c.n ? c.ids.length : '—'}
                </button>
              )
            })}
          </div>
        ))}
        <div className="heat-row heat-totals">
          <b>합계</b>
          {hourlyTotals.totals.map((v, h) => (
            <span key={h} className={v === hourlyTotals.peakVal && v > 0 ? 'peak-col' : ''}>
              {v || '·'}
            </span>
          ))}
        </div>
      </div>
      {hour !== undefined && <small>{hour}시대 · 여러 날짜에 걸친 경우 기기 ID별로 중복을 제거합니다.</small>}
    </details>
  )
}

export function Insights({ s, go, admin }: Props & { admin: boolean }) {
  const held = s.devices.filter((v) => v.hold).length
  const pending = s.devices.filter((v) => v.pending).length
  const extra = s.districts.filter((r) => r.extra)
  return (
    <section className="card insights">
      <div className="card-title">
        <h2>점검 근거</h2>
        <span className="muted">
          {s.source} · {s.rule}
        </span>
        <div className="right">
          <AskButton s={s} go={go} />
        </div>
      </div>
      <div className="insight-grid">
        <div>
          <h3>
            <Database size={16} />
            선택 회차 · {s.uid}
          </h3>
          <p>
            {s.start} ~ {s.end} KST
          </p>
          <IntervalStrip s={s} />
          {s.collection && (
            <p>
              기간 내 정상 저장 {s.collection.saved} / 예정 {s.collection.scheduled}회 · 누락{' '}
              {s.collection.missing}회
            </p>
          )}
          <p>
            단면 {s.snaps}개 · 유효 {s.valid}구간 · 허브 정지 {s.stalled}구간 · 수집 공백 {s.gaps}구간 · 구분
            불가 {s.unknown}구간
          </p>
          <button className="text-btn" onClick={() => go('devices', { flag: '보류 사유 있음' })}>
            보류 항목이 있는 기기 {held}대 <ArrowRight size={14} />
          </button>
          <p>
            기기 전체 판정 보류 {pending}대 · 0 고착은 양수 관측 {s.minSamples}회 미만이면 해당 항목만
            보류합니다.
          </p>
          {s.previous && (
            <details>
              <summary>등록 변동·갱신 재개</summary>
              <p>
                신규 등록 {s.devices.filter((v) => v.change === '신규 등록').length}대 · 등록 제외{' '}
                {s.excluded.length}대 {s.excluded.join(', ')}
              </p>
              <p>
                전회 대비 갱신 재관측 {s.resumed.length}대 · 현장 복구 확인 기록{' '}
                {s.devices.filter((v) => v.field).length}대
              </p>
              {s.resumed.length > 0 && (
                <button className="text-btn" onClick={() => go('devices', { ids: s.resumed.join(',') })}>
                  재관측 기기 보기
                </button>
              )}
            </details>
          )}
        </div>
        <Collection admin={admin} />
      </div>
      <div className="insight-grid evidence-grid">
        <div>
          <h3>
            <Radar size={16} />
            공통 장애 후보
          </h3>
          {s.groups.length === 0 && <p>점검 기준에 해당하는 집단이 없습니다.</p>}
          {s.groups.map((g) => (
            <button
              className="evidence-link evidence-card"
              key={g.ids.join()}
              onClick={() => go('devices', { ids: g.ids.join(',') })}
            >
              <span className="ev-badge">{g.ids.length}대</span>
              <span className="ev-body">
                <strong>{g.title}</strong>
                {g.detail}
              </span>
              <ChevronRight size={16} />
            </button>
          ))}
        </div>
        <div>
          <h3>
            <AlertTriangle size={16} />
            추가 검토 지역
          </h3>
          {!extra.length && <p>추가 검토 대상이 없습니다.</p>}
          {extra.map((r) => {
            const ratio = r.reg ? Math.round((100 * r.eff) / r.reg) : 0
            return (
              <button
                className="evidence-link evidence-card watch-card"
                key={r.dong}
                onClick={() => go('devices', { dong: r.dong })}
              >
                <span className="ev-badge watch">{ratio}%</span>
                <span className="ev-body">
                  <strong>
                    {r.dong} · 실효 {r.eff} / {r.reg}대
                  </strong>
                  {r.extra}
                  <span className="ev-meter" aria-hidden="true">
                    <i style={{ width: ratio + '%' }} />
                  </span>
                </span>
                <ChevronRight size={16} />
              </button>
            )
          })}
        </div>
      </div>
      <Heatmap s={s} go={go} />
    </section>
  )
}
