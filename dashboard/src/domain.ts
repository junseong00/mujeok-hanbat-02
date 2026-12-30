export const flags = ['무보고', '0 고착', '간헐', '저보고', '이상값']
export const flagColors = ['#4a70f4', '#ff8c67', '#9b81f7', '#f6c44d', '#8c9aaf']
export const rules = [
  '유효한 수집 구간 동안 측정시각이 한 번도 바뀌지 않았습니다.',
  'PM10이 양수인 고유 측정시각 중 PM2.5가 0인 비율이 95% 이상입니다.',
  '보고율이 50% 이상이지만 측정시각이 30분 이상 연속으로 갱신되지 않았습니다.',
  '보고율이 0% 초과, 50% 미만입니다.',
  '측정시각이 수집시각보다 60초 넘게 앞서거나 PM10 또는 PM2.5가 500 µg/m³를 초과했습니다.',
]
export type DeviceRow = {
  hold?: string
  pending?: boolean
  field?: string
  resumedWithin: string[]
  resumed?: string
  valid: number
  rateLabel: string
  change?: string
  id: string
  dong: string
  flags: string[]
  updates: number
  silence: number
  positive: number
  zero: number
  last: string
  status: number
}
export type Device = DeviceRow & {
  codes: string
  obs: ([string, number, number, number] | null)[]
}
export type District = {
  dong: string
  reg: number
  eff: number
  nr: number
  new_no_report: number | null
  became_no_report: number | null
  zero: number
  school: number
  welfare: number
  rep: number
  old?: number
  extra?: string
  priority: boolean | null
  pending: number
  ranks: Record<string, number | null>
}
export type Station = { name: string; lat: number; lon: number; gu: string }
export type Facility = {
  name: string
  lat: number
  lon: number
  type: string
  dong: string
  station: string
  km: number | null
  id: string
  originalDong: string
  allocation: string
  address: string
  asOf: string
  status: string
  issues: string[]
  match: string
}
export type Group = { title: string; detail: string; ids: string[] }
export type Period = {
  uid: string
  rule: string
  revision: string
  inputRevision: string
  valid: number
  start: string
  end: string
}
export type Survey = Period & {
  round: number
  previous?: string
  source: string
  partial: boolean
  period: string
  collection: { saved: number; scheduled: number; missing: number } | null
  unknown: number
  intervals: string[]
  inputs: { ref: string; sha256: string }[]
  minSamples: number
  groups: Group[]
  excluded: string[]
  resumed: string[]
  observed: Record<string, { name: string; km: number } | null>
  snaps: number
  gaps: number
  stalled: number
  times: string[]
  devices: Device[]
  districts: District[]
  hourly: Record<string, [string, number][]>
}
export type Actor = {
  name: string
  role: 'viewer' | 'author' | 'reviewer' | 'operator' | 'admin'
  local: boolean
}
export type Data = {
  empty: string[]
  rules: { low_pct: number; new_min: number }
  surveys: Survey[]
  facilities: Facility[]
  stations: Station[]
  commit: string
  actor: Actor
}
export type Step = { at: string; by: string; state: string; note: string }
export type RecordItem = {
  trashed: boolean
  state: string
  events: Step[]
  author?: string
  uid?: string
  rule?: string
  revision?: string
  inputRevision?: string
  valid?: number
  start?: string
  end?: string
  evidence?: DeviceRow[]
  facilityEvidence?: Facility & { available: string; kmObserved: number; last: [string, number] | null }
  attempts?: number
  original?: string
  edited?: boolean
  id: number
  round: number
  dong: string
  ids: string[]
  kind: string
  memo: string
  document: string
  created: string
  method: string
  model?: string
  warning?: string
  facility?: string
}
export type MapData = {
  areas: Record<string, string>
  outline: string
  base: Record<string, string>
  scale: number
  cx: number
  cy: number
  zoom: number
}
export const pages = ['dashboard', 'devices', 'facilities', 'notice', 'history'] as const
export type Page = (typeof pages)[number]
export type Navigate = (page: Page, params?: Record<string, string>) => void
export const kmText = (value: number | null) => (value === null ? '—' : value.toFixed(2))
export const formatFlag = (f: string) => (f === '간헐' ? '간헐 보고' : f)
export function change(d: DeviceRow, prev?: Survey) {
  if (d.change) return d.change
  const before = prev?.devices.find((v) => v.id === d.id)
  if (!before) return prev ? '신규 등록' : '—'
  return d.flags.length ? (before.flags.length ? '지속' : '신규') : before.flags.length ? '해제' : '—'
}
export const risk = (d: District) => !!d.reg && !d.pending && d.eff <= 1
export function districtChange(d: District, prev?: Survey) {
  const before = prev?.districts.find((v) => v.dong === d.dong)
  if (!before) return risk(d) ? '점검 필요' : '—'
  return risk(d) ? (risk(before) ? '지속' : '신규') : risk(before) ? '해제' : '—'
}
export const pct = (n: number, total: number) => (total ? ((100 * n) / total).toFixed(1) + '%' : '—')
export const rate = (d: DeviceRow, s: Period) => d.rateLabel ?? pct(d.updates, d.valid ?? s.valid)
export const labels = (d: DeviceRow) => (d.pending ? ['판정 보류'] : d.flags.length ? d.flags : ['실효'])
export const period = (s: Survey) =>
  s.start.slice(0, 10).replaceAll('-', '.') + ' – ' + s.end.slice(5, 10).replace('-', '.')
export function csv(name: string, rows: (string | number)[][]) {
  const lines = rows.map((row) =>
    row
      .map((col) => {
        const v = String(col)
        return '"' + (/^[=+@\-\t\r]/.test(v) ? "'" : '') + v.replaceAll('"', '""') + '"'
      })
      .join(','),
  )
  download(name + '.csv', '\uFEFF' + lines.join('\r\n'), 'text/csv;charset=utf-8')
}
export function download(name: string, content: string, type = 'text/plain;charset=utf-8') {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([content], { type }))
  link.download = name
  link.click()
  window.dispatchEvent(new CustomEvent('air-download', { detail: name }))
  setTimeout(() => URL.revokeObjectURL(link.href), 2000)
}
export function exportDevices(s: Period, list: DeviceRow[], prev?: Survey) {
  csv('유성구_측정기_점검표_' + s.end.slice(0, 10), [
    [
      '시작(KST)',
      '종료(KST)',
      '행정동',
      '기기 ID',
      '판정',
      '이전 점검 대비',
      '보고율',
      '갱신 횟수',
      '유효 구간 수',
      '최장 무갱신(분)',
      '0 비율',
      '마지막 측정시각',
      '상태 코드',
      '회차 ID',
      '판정 규칙',
      '보류 사유',
      '양수 관측(회)',
      '0 관측(회)',
      '근거 버전',
      '원본 회차 버전',
      '갱신 재관측',
      '회차 내 갱신 재개',
      '현장 복구 확인',
      '출처',
    ],
    ...list.map((d) => [
      s.start,
      s.end,
      d.dong,
      d.id,
      labels(d).map(formatFlag).join(' · '),
      change(d, prev),
      rate(d, s),
      d.updates,
      d.valid,
      d.silence,
      pct(d.zero, d.positive),
      d.last,
      d.status,
      s.uid,
      s.rule,
      d.hold ?? '',
      d.positive,
      d.zero,
      s.revision,
      s.inputRevision,
      d.resumed ?? '',
      d.resumedWithin?.join(' · ') ?? '',
      d.field ?? '확인 기록 없음',
      '대전 스마트시티 데이터허브',
    ]),
  ])
}
export function nearestAvailable(f: Facility, s: Survey) {
  const link = s.observed[f.id]
  const last = link && s.hourly[link.name]?.at(-1)
  return link && last ? { ...link, last } : undefined
}
export function exportFacilities(
  s: Period,
  list: (Facility & { alt?: { name: string; km: number; last: [string, number] } })[],
) {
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
      '회차 ID',
      '판정 규칙',
      '시설 ID',
      '기존 배정',
      '좌표 대조',
      '확인 상태',
      '자료 기준',
      '주소',
      '운영 기록',
      '확인 항목',
      '근거 버전',
      '원본 회차 버전',
      '운영 여부',
    ],
    ...list.map((f) => [
      s.start,
      s.end,
      f.dong,
      f.type,
      f.name,
      f.station,
      kmText(f.km),
      f.alt?.name || '',
      f.alt?.km.toFixed(2) || '',
      f.alt?.last[0] || '',
      f.alt?.last[1] ?? '',
      '유성구 · 한국교육시설안전원 · 한국환경공단 에어코리아 (공공누리 제3유형)',
      s.uid,
      s.rule,
      f.id,
      f.originalDong,
      f.match,
      f.allocation,
      f.asOf,
      f.address,
      f.status,
      f.issues.join(' · '),
      s.revision,
      s.inputRevision,
      '현재 운영 미확인',
    ]),
  ])
}
export const identity = (s: Survey) => ({ round: s.round, uid: s.uid, revision: s.revision })
export async function api<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const r = await fetch(
    '/api/' + path,
    body
      ? {
          method: 'POST',
          signal,
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        }
      : {},
  )
  if (!r.ok || !r.headers.get('Content-Type')?.includes('application/json')) {
    const error = await r.json().catch(() => ({}))
    throw new Error(error?.message || '서버 연결을 확인해 주세요.')
  }
  return r.json()
}
