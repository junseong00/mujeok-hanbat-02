export const flags = ['무보고', '0 고착', '간헐', '저보고', '이상값']
export const flagColors = ['#4a70f4', '#ff8c67', '#9b81f7', '#f6c44d', '#8c9aaf']
export const rules = [
  '유효한 수집 구간 동안 측정시각이 한 번도 바뀌지 않았습니다.',
  'PM10이 양수인 고유 측정시각 중 PM2.5가 0인 비율이 95% 이상입니다.',
  '보고율이 50% 이상이지만 측정시각이 30분 이상 연속으로 갱신되지 않았습니다.',
  '보고율이 0% 초과, 50% 미만입니다.',
  '측정시각이 수집시각보다 60초 넘게 앞서거나 PM10 또는 PM2.5가 500 µg/m³를 초과했습니다.',
]
export type Device = {
  id: string
  dong: string
  flags: string[]
  updates: number
  silence: number
  positive: number
  zero: number
  last: string
  status: number
  codes: string
  obs: [string, number, number, number][]
}
export type District = {
  dong: string
  reg: number
  eff: number
  nr: number
  zero: number
  school: number
  welfare: number
  rep: number
  old: number
}
export type Station = { name: string; lat: number; lon: number; gu: string }
export type Facility = {
  name: string
  lat: number
  lon: number
  type: string
  dong: string
  station: string
  km: number
  outside: string
}
export type Survey = {
  start: string
  end: string
  snaps: number
  valid: number
  gaps: number
  stalled: number
  times: string[]
  devices: Device[]
  districts: District[]
  hourly: Record<string, [string, number][]>
}
export type Data = { surveys: Survey[]; facilities: Facility[]; stations: Station[]; commit: string }
export type RecordItem = {
  trashed: boolean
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
export const formatFlag = (f: string) => (f === '간헐' ? '간헐 보고' : f)
export function change(d: Device, prev?: Survey) {
  const before = prev?.devices.find((v) => v.id === d.id)
  if (!before) return '—'
  return d.flags.length ? (before.flags.length ? '지속' : '신규') : before.flags.length ? '해제' : '—'
}
export const risk = (d: District) => d.eff <= 1
export function districtChange(d: District, prev?: Survey) {
  const before = prev?.districts.find((v) => v.dong === d.dong)
  if (!before) return risk(d) ? '점검 필요' : '—'
  return risk(d) ? (risk(before) ? '지속' : '신규') : risk(before) ? '해제' : '—'
}
export const pct = (n: number, total: number) => (total ? ((100 * n) / total).toFixed(1) + '%' : '—')
export const rate = (d: Device, s: Survey) => pct(d.updates, s.valid)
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
export function exportDevices(s: Survey, list: Device[], prev?: Survey) {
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
      '출처',
    ],
    ...list.map((d) => [
      s.start,
      s.end,
      d.dong,
      d.id,
      d.flags.map(formatFlag).join(' · ') || '실효',
      change(d, prev),
      rate(d, s),
      d.updates,
      s.valid,
      d.silence,
      pct(d.zero, d.positive),
      d.last,
      d.status,
      '대전 스마트시티 데이터허브',
    ]),
  ])
}
export function nearestAvailable(f: Facility, s: Survey, stations: Station[]) {
  const rad = Math.PI / 180
  const distance = (p: Station) =>
    12742.0176 *
    Math.asin(
      Math.sqrt(
        Math.sin(((p.lat - f.lat) * rad) / 2) ** 2 +
          Math.cos(f.lat * rad) * Math.cos(p.lat * rad) * Math.sin(((p.lon - f.lon) * rad) / 2) ** 2,
      ),
    )
  return stations
    .filter((p) => s.hourly[p.name])
    .map((p) => ({ name: p.name, km: distance(p), last: s.hourly[p.name].at(-1)! }))
    .sort((a, b) => a.km - b.km)[0]
}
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
  if (!r.ok || !r.headers.get('Content-Type')?.includes('application/json'))
    throw new Error('서버 연결을 확인해 주세요.')
  return r.json()
}
