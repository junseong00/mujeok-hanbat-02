import { useEffect, useState } from 'react'
import {
  Sparkles,
  Save,
  CheckCircle2,
  AlertCircle,
  Download,
  FileText,
  ChevronRight,
  ClipboardCheck,
  LoaderCircle,
} from 'lucide-react'
import { type Props, Evidence } from './Inspection'
import { Select, SearchBox, Modal, Badge, Empty } from './ui'
import {
  api,
  type Device,
  type RecordItem,
  formatFlag,
  rate,
  download,
  nearestAvailable,
  exportDevices,
} from './domain'

const kinds = ['원인 확인·복구 요청', '대체 정보 안내', 'CCTV 기둥 점검', '기타 조치']
const recipients = [
  '대전광역시 미세먼지 측정망 담당 부서',
  '관내 초등학교 및 복지시설 담당자',
  '유성구 방범 CCTV 담당 부서',
  '유성구 환경 담당 부서',
]
const requests = [
  '해당 측정기의 전원과 통신 상태를 확인하고, 이상이 확인되면 복구 계획과 조치 결과를 회신해 주시기 바랍니다.',
  '안내 전 국가측정소의 최신 관측시각과 공표값을 확인해 주시기 바랍니다. 해당 관측값은 시설 자체의 측정값과 다를 수 있습니다.',
  '방범 CCTV 기둥 현장 점검 시 측정기 전원과 통신 표시등을 확인하고 결과를 공유해 주시기 바랍니다.',
  '관련 자료를 검토하신 후 조치 내용을 회신해 주시기 바랍니다.',
]
function useRecords() {
  const [items, load] = useState<RecordItem[]>([])
  const [error, setError] = useState(false)
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    api<RecordItem[]>('actions')
      .then(load)
      .catch(() => setError(true))
      .finally(() => setLoading(false))
  }, [])
  return { items, error, loading }
}
function verify(doc: string, lines: string[], ids: string[], dong: string, facility?: string) {
  const names: string[] = doc.match(/A2AAAA[A-Z0-9]{10}/gi) ?? []
  const numbers = (v: string) => v.replace(/A2AAAA[A-Z0-9]{10}/gi, '').match(/[0-9]+(?:\.[0-9]+)?/g) ?? []
  const rest = lines
    .reduce((str, line) => str.replace(line, ''), doc)
    .replaceAll(dong, '')
    .replaceAll(facility || '', '')
  const unknown = numbers(rest)
  const title = doc.split('\n').find((line) => line.startsWith('제목')) || ''
  const parts = doc
    .split('\n')
    .map((s) => s.trim())
    .filter(Boolean)
  return [
    {
      label: '수신·제목·본문·붙임 형식',
      ok:
        ['수신', '제목', '붙임'].every((k) =>
          parts.some((v) => v.startsWith(k) && v.slice(k.length).trim().length > 0),
        ) && parts.length >= 5,
    },
    {
      label: '대상 행정동과 기기 ID',
      ok:
        title.includes(dong) &&
        names.length === ids.length &&
        names.every((id) => ids.includes(id)) &&
        ids.every((id) => names.includes(id)),
    },
    { label: '판정 근거와 인용 수치', ok: lines.every((v) => doc.includes(v)) && !unknown.length },
  ]
}
export function Notices({ data, index, s, prev, q, go }: Props) {
  const firstDong = s.districts.find((d) => q.get('dong') === d.dong)?.dong ?? s.districts[0].dong
  const pick = (name: string) => s.devices.filter((d) => d.dong === name && d.flags.length).map((d) => d.id)
  const [dong, setDong] = useState(firstDong)
  const [ids, setIds] = useState(q.get('id') ? [q.get('id')!] : pick(dong))
  const [kind, setKind] = useState(kinds[q.get('facility') ? 1 : 0])
  const [facility, setFacility] = useState(q.get('facility') || '동 전체')
  const [memo, note] = useState('')
  const [doc, edit] = useState('')
  const [reviewed, review] = useState(false)
  const [method, mark] = useState('기본 양식')
  const [busy, wait] = useState('')
  const [error, report] = useState('')
  const [selected, open] = useState<Device>()
  const [available, setAvailable] = useState(false)
  const { items } = useRecords()
  const records = items.filter((v) => v.dong === dong && v.round === index + 1)
  useEffect(() => {
    api<{ available: boolean }>('model')
      .then((r) => setAvailable(r.available))
      .catch(() => setAvailable(false))
  }, [])
  const devices = s.devices.filter((v) => v.dong === dong)
  const facilities = data.facilities.filter((f) => f.dong === dong)
  const target = facilities.find((f) => f.name === facility)
  const station = target && nearestAvailable(target, s, data.stations)
  const chosen = devices.filter((v) => ids.includes(v.id))
  const suspect = chosen.filter((v) => v.flags.length)
  const area = s.districts.find((v) => v.dong === dong)!
  const kindIdx = kinds.indexOf(kind)
  const base = {
    round: index + 1,
    dong,
    ids: chosen.map((v) => v.id),
    kind,
    memo: memo.trim(),
    facility: kindIdx === 1 ? (target?.name ?? '') : '',
  }
  const lines = [
    `${s.start} ~ ${s.end} 점검 결과, 유성구 ${dong}의 등록 측정기 ${area.reg}대 중 실효 기기는 ${area.eff}대입니다.`,
    suspect.length
      ? `점검 대상 ${chosen.length}대 중 ${suspect.length}대에서 이상 징후가 확인되었습니다.`
      : chosen.length
        ? '선택한 기기는 실효 판정 기준을 충족했습니다.'
        : '시설 안내를 위한 점검 결과입니다.',
    ...chosen.map(
      (d) =>
        `· ${d.id}　${d.flags.map(formatFlag).join(' · ') || '실효'}　보고율 ${rate(d, s)}` +
        (d.flags.includes('0 고착')
          ? `　PM10 양수 관측 ${d.positive}회 중 PM2.5가 0인 관측 ${d.zero}회`
          : d.flags.length
            ? `　최장 무갱신 ${d.silence}분`
            : ''),
    ),
  ]
  if (kindIdx === 1 && target) {
    lines.push(
      `안내 대상은 ${target.name}이며 가장 가까운 국가측정소는 ${target.station}입니다. 직선거리는 ${target.km.toFixed(2)} km입니다.`,
    )
    if (station)
      lines.push(
        `관측 자료가 있는 ${station.name} 측정소에서 ${station.last[0]}에 관측한 PM2.5 농도는 ${station.last[1]} µg/m³입니다. (한국환경공단 에어코리아)`,
      )
    else lines.push('해당 점검 기간의 국가측정소 관측값은 확보되지 않았습니다.')
  }
  const checks = verify(doc, lines, base.ids, dong, base.facility)
  const valid = checks.every((c) => c.ok)
  const ready = !!chosen.length || (kindIdx === 1 && !!target)
  function reset() {
    review(false)
    report('')
    if (doc) edit('')
  }
  async function create(ai: boolean) {
    wait(ai ? 'ai' : 'form')
    report('')
    review(false)
    try {
      const paragraph = ai ? (await api<{ text: string }>('draft', base)).text : requests[kindIdx]
      mark(ai ? 'AI 초안' : '기본 양식')
      const recipient = kindIdx === 1 && target ? target.name + ' 담당자' : recipients[kindIdx]
      edit(
        [
          '수신　' + recipient,
          '제목　유성구 ' + dong + ' 미세먼지 측정망 ' + kind,
          '',
          lines[0],
          lines[1],
          ...lines.slice(2),
          '',
          paragraph,
          ...(!ai && memo.trim() ? ['담당자 요청 사항　' + memo.trim()] : []),
          '',
          chosen.length ? '붙임　' + dong + ' 측정기 점검표.  끝.' : '붙임　없음.  끝.',
        ].join('\n'),
      )
    } catch {
      report('AI 문단을 작성하지 못했습니다. 기본 양식으로 작성하거나 조치만 기록할 수 있습니다.')
    } finally {
      wait('')
    }
  }
  async function save(withDoc: boolean) {
    wait('save')
    report('')
    try {
      const result = await api<{ id: number }>('actions', {
        ...base,
        document: withDoc ? doc : '',
        method: withDoc ? method : '직접 기록',
        reviewed,
      })
      go('history', { saved: String(result.id), dong, round: String(index + 1) })
    } catch {
      report('이력을 저장하지 못했습니다. 서버 연결과 입력 내용을 확인한 뒤 다시 시도하세요.')
    } finally {
      wait('')
    }
  }
  return (
    <div className="case-layout">
      <section className="card case-panel">
        <div className="card-title">
          <h2>점검 대상과 근거</h2>
          <button className="text-btn right" onClick={() => go('history', { dong })}>
            이력 {records.length}건
          </button>
        </div>
        <fieldset disabled={!!busy}>
          <div className="field-grid">
            <div>
              <h3>행정동</h3>
              <Select
                label="행정동"
                options={s.districts.map((d) => d.dong)}
                value={dong}
                onChange={(v) => {
                  setDong(v)
                  setIds(pick(v))
                  setFacility('동 전체')
                  note('')
                  reset()
                }}
              />
            </div>
            <div>
              <h3>조치 유형</h3>
              <Select
                label="조치 유형"
                options={kinds}
                value={kind}
                onChange={(v) => {
                  setKind(v)
                  reset()
                }}
              />
            </div>
          </div>
          {kindIdx === 1 && (
            <>
              <h3>안내 시설</h3>
              <Select
                label="안내 시설"
                value={facility}
                options={['동 전체', ...new Set(facilities.map((f) => f.name))]}
                onChange={(v) => {
                  setFacility(v)
                  reset()
                }}
              />
              {target && (
                <p>
                  최근접 {target.station} · {target.km.toFixed(2)} km ·{' '}
                  {station ? station.name + ' ' + station.last[0] + ' 관측' : '기간 내 관측값 없음'}
                </p>
              )}
            </>
          )}
          <div className="row between space">
            <h3>
              대상 측정기 <span className="count">{chosen.length}대</span>
            </h3>
            <button
              className="text-btn"
              onClick={() => {
                setIds(chosen.length ? [] : pick(dong))
                reset()
              }}
            >
              {chosen.length ? '선택 해제' : '이상 의심 선택'}
            </button>
          </div>
          <div className="pick-list">
            {devices.map((d) => (
              <div key={d.id} className="row">
                <label>
                  <input
                    type="checkbox"
                    checked={ids.includes(d.id)}
                    onChange={(e) => {
                      setIds(e.target.checked ? [...ids, d.id] : ids.filter((x) => x !== d.id))
                      reset()
                    }}
                  />
                  <span className="mono">{d.id}</span>
                </label>
                <div className="tags right">
                  {(d.flags.length ? d.flags : ['실효']).map((f) => (
                    <Badge key={f}>{formatFlag(f)}</Badge>
                  ))}
                </div>
                <button
                  className="icon small"
                  title="판정 근거"
                  aria-label={d.id + ' 근거'}
                  onClick={() => open(d)}
                >
                  <ChevronRight />
                </button>
              </div>
            ))}
          </div>
          {!ready && <p>기기를 선택하거나 안내할 시설을 지정하세요.</p>}
          <h3>담당자 메모</h3>
          <textarea
            aria-label="담당자 메모"
            maxLength={1000}
            rows={3}
            placeholder="예) 기둥 전원과 통신 상태 확인 후 복구 일정 회신 요청"
            value={memo}
            onChange={(e) => {
              note(e.target.value)
              reset()
            }}
          />
          <div className="actions">
            <button className="btn" disabled={!ready} onClick={() => create(false)}>
              <FileText />
              기본 양식
            </button>
            <button className="btn primary" disabled={!available || !ready} onClick={() => create(true)}>
              {busy === 'ai' ? <LoaderCircle className="spin" /> : <Sparkles />}
              {busy === 'ai' ? '작성 중…' : 'AI 초안 작성'}
            </button>
          </div>
          {available && (
            <p>AI는 서버 내에서 요청 문단을 작성합니다. 판정과 수치는 점검 결과에서 가져옵니다.</p>
          )}
          {!available && <p>로컬 모델 연결 전에는 기본 양식을 사용할 수 있습니다.</p>}
          {doc && <p>대상 또는 메모를 바꾸면 현재 초안이 초기화됩니다.</p>}
          <button className="text-btn direct" disabled={!memo.trim()} onClick={() => save(false)}>
            <ClipboardCheck size={17} />
            통보문 없이 메모만 조치 이력에 저장
          </button>
        </fieldset>
      </section>
      <section className="card case-panel review">
        <div className="card-title">
          <h2>통보문 검토</h2>
          {doc && <span className="count">{method}</span>}
        </div>
        {error && (
          <div className="message warn" role="alert">
            {error}
          </div>
        )}
        {busy === 'ai' ? (
          <Empty>
            <LoaderCircle className="spin" />
            기기 판정과 메모를 바탕으로 요청 문단을 작성하고 있습니다.
          </Empty>
        ) : doc ? (
          <>
            <textarea
              className="doc"
              aria-label="통보문 초안"
              value={doc}
              maxLength={16000}
              onChange={(e) => {
                edit(e.target.value)
                review(false)
              }}
            />
            <div className="row between">
              <h3>근거 대조</h3>
              <button
                className="text-btn"
                onClick={() => exportDevices(s, chosen, prev)}
                disabled={!chosen.length}
              >
                <Download size={15} />
                붙임 점검표
              </button>
            </div>
            {checks.map((c) => (
              <div className={'verify ' + (!c.ok ? 'failed' : '')} key={c.label}>
                {c.ok ? <CheckCircle2 /> : <AlertCircle />}
                {c.label}
                <b>{c.ok ? '일치' : '확인 필요'}</b>
              </div>
            ))}
            {!valid && (
              <p>
                대상·근거 문장과 수치를 원본과 대조하거나 초안을 다시 작성하세요. 추가한 수치는 자동 검증할
                수 없습니다.
              </p>
            )}
            <label className="consent">
              <input type="checkbox" checked={reviewed} onChange={(e) => review(e.target.checked)} />
              수신처, 요청 내용, 인용 수치를 원자료와 대조했습니다.
            </label>
            <div className="actions">
              <button className="btn" onClick={() => download(dong + '_통보문.txt', doc)}>
                <Download />
                문안 저장
              </button>
              <button
                className="btn primary"
                disabled={!reviewed || !valid || !!busy}
                onClick={() => save(true)}
              >
                <Save />
                확정 및 이력 저장
              </button>
            </div>
            <p>확정한 문서는 점검 이력에만 저장되며 외부로 발송되지 않습니다.</p>
          </>
        ) : (
          <div className="start-writing">
            <div>
              <FileText size={35} />
            </div>
            <h3>검토할 초안을 작성하세요</h3>
            <p>
              선택한 측정기와 담당자 메모를 바탕으로
              <br />
              수신, 제목, 본문, 붙임이 있는 문서를 준비합니다.
            </p>
            <div className="summary">
              <span>
                {dong} 실효
                <b>
                  {area.eff} / {area.reg}대
                </b>
              </span>
              <span>
                이상 의심 선택<b>{suspect.length}대</b>
              </span>
            </div>
          </div>
        )}
      </section>
      {selected && (
        <Modal title="기기별 판정 근거" close={() => open(undefined)}>
          <Evidence d={selected} s={s} prev={prev} />
        </Modal>
      )}
    </div>
  )
}

export function Records({ data, s, q, go }: Props) {
  const { items, error, loading } = useRecords()
  const [filter, setFilter] = useState(q.get('dong') || '전체 행정동')
  const [round, choose] = useState(q.get('dong') ? q.get('round') + '차 점검' : '전체 기간')
  const [term, search] = useState('')
  const [item, open] = useState<RecordItem>()
  const list = items.filter(
    (i) =>
      (filter === '전체 행정동' || i.dong === filter) &&
      (round === '전체 기간' || round === i.round + '차 점검') &&
      [i.kind, ...i.ids, i.memo, i.document].join(' ').toLowerCase().includes(term.trim().toLowerCase()),
  )
  return (
    <>
      {items.some((i) => String(i.id) === q.get('saved')) && (
        <div className="message success" role="status">
          <CheckCircle2 />
          조치 이력을 저장했습니다.
        </div>
      )}
      <section className="card table-card">
        <div className="card-title">
          <h2>점검 및 조치 기록</h2>
          <span className="count">{list.length}건</span>
          <button
            className="btn primary right"
            onClick={() => go('notice', filter === '전체 행정동' ? {} : { dong: filter })}
          >
            조치 기록하기
          </button>
        </div>
        <div className="controls filters">
          <Select
            label="점검 회차"
            value={round}
            onChange={choose}
            options={['전체 기간', '1차 점검', '2차 점검']}
          />
          <Select
            label="행정동"
            value={filter}
            onChange={setFilter}
            options={['전체 행정동', ...s.districts.map((d) => d.dong)]}
          />
          <SearchBox value={term} onChange={search} placeholder="ID, 메모, 문안 검색" />
        </div>
        {list.length ? (
          <div className="scroll">
            <table className="history-table">
              <thead>
                <tr>
                  <th>저장 일시</th>
                  <th>점검 회차</th>
                  <th>행정동</th>
                  <th>조치 유형</th>
                  <th>기기</th>
                  <th>기록 구분</th>
                  <th>상세</th>
                </tr>
              </thead>
              <tbody>
                {list.map((i) => (
                  <tr key={i.id} onClick={() => open(i)}>
                    <td>{i.created}</td>
                    <td>{i.round}차</td>
                    <td>
                      <strong>{i.dong}</strong>
                    </td>
                    <td>{i.kind}</td>
                    <td>{i.ids.length}대</td>
                    <td>{i.document ? '통보문 확정' : '담당자 메모'}</td>
                    <td>
                      <button className="icon" aria-label="조치 상세">
                        <ChevronRight />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty>
            {loading
              ? '조치 기록을 불러오고 있습니다.'
              : error
                ? '기록 서버에 연결할 수 없습니다.'
                : items.length
                  ? '조건에 맞는 조치 이력이 없습니다.'
                  : '저장한 조치 이력이 없습니다.'}
          </Empty>
        )}
      </section>
      {item && (
        <Modal title={item.dong + ' · ' + item.kind} close={() => open(undefined)}>
          <p>
            {item.created} 저장 · {item.round}차 점검 · {item.method}
          </p>
          {item.facility && <p>안내 시설　{item.facility}</p>}
          {item.memo && (
            <>
              <h3>담당자 메모</h3>
              <p className="memo">{item.memo}</p>
            </>
          )}
          {item.document ? <pre>{item.document}</pre> : <p className="memo">{item.ids.join(', ')}</p>}
          <div className="actions">
            {item.document && (
              <button className="btn" onClick={() => download(item.dong + '_통보문.txt', item.document)}>
                <Download />
                통보문
              </button>
            )}
            {!!item.ids.length && (
              <button
                className="btn"
                onClick={() => {
                  const v = data.surveys[item.round - 1]
                  exportDevices(
                    v,
                    v.devices.filter((d) => item.ids.includes(d.id)),
                    data.surveys[item.round - 2],
                  )
                }}
              >
                <Download />
                점검표
              </button>
            )}
            <button
              className="btn primary"
              onClick={() => go('devices', { round: String(item.round), dong: item.dong })}
            >
              기기 근거 보기
            </button>
          </div>
        </Modal>
      )}
    </>
  )
}
