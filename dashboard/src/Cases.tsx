import { useEffect, useState, useRef } from 'react'
import {
  Trash2,
  Undo2,
  X,
  ArchiveRestore,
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
import { useRows } from './motion'
import { Segments, Select, SearchBox, Modal, Badge, Empty } from './ui'
import {
  api,
  type Device,
  type RecordItem,
  formatFlag,
  download,
  nearestAvailable,
  exportDevices,
} from './domain'

const kinds = ['원인 확인·복구 요청', '대체 정보 안내', 'CCTV 기둥 점검', '기타 조치']
type Check = { label: string; ok: boolean; reason: string }
type Draft = {
  document: string
  method: '기본 양식' | 'AI 초안'
  checks: Check[]
  message: string
  model: string
}
function useRecords(includeTrash = false) {
  const [items, load] = useState<RecordItem[]>([])
  const [error, setError] = useState(false)
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    api<RecordItem[]>(includeTrash ? 'actions?include=trash' : 'actions')
      .then(load)
      .catch(() => setError(true))
      .finally(() => setLoading(false))
  }, [includeTrash])
  return { items, error, loading, load }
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
  const [model, setModel] = useState<{ available: boolean; name?: string }>({ available: false })
  const [draft, setDraft] = useState<Draft>()
  const [checks, setChecks] = useState<Check[]>([])
  const [checking, setChecking] = useState(false)
  const verifyTimer = useRef<number | undefined>(undefined)
  const revision = useRef(0)
  function cancelCheck() {
    clearTimeout(verifyTimer.current)
    revision.current++
  }
  const request = useRef<AbortController>(undefined)
  useEffect(
    () => () => {
      cancelCheck()
      request.current?.abort()
    },
    [],
  )
  const { items } = useRecords()
  const records = items.filter((v) => v.dong === dong && v.round === index + 1)
  useEffect(() => {
    api<{ available: boolean; name?: string }>('model')
      .then(setModel)
      .catch(() => setModel({ available: false }))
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
  const valid = !checking && checks.length > 0 && checks.every((c) => c.ok)
  const ready = !!chosen.length || (kindIdx === 1 && !!target)
  function reset() {
    cancelCheck()
    setChecking(false)
    review(false)
    report('')
    edit('')
    setDraft(undefined)
    setChecks([])
  }
  function showDraft(value: Draft) {
    cancelCheck()
    setChecking(false)
    review(false)
    report('')
    edit(value.document)
    mark(value.method)
    setChecks(value.checks)
    setDraft(value)
  }
  function updateDocument(text: string) {
    cancelCheck()
    const current = revision.current
    edit(text)
    review(false)
    report('')
    if (text === draft?.document) {
      setChecks(draft.checks)
      setChecking(false)
      return
    }
    setChecks([])
    setChecking(true)
    verifyTimer.current = window.setTimeout(async () => {
      try {
        const results = await api<Check[]>('verify', { ...base, document: text })
        if (current === revision.current) setChecks(results)
      } catch {
        if (current === revision.current)
          report('근거를 대조할 수 없습니다. 연결을 확인하고 문안을 다시 수정해 주세요.')
      } finally {
        if (current === revision.current) setChecking(false)
      }
    }, 180)
  }
  async function create(ai: boolean) {
    wait(ai ? 'ai' : 'form')
    report('')
    review(false)
    const controller = new AbortController()
    request.current = controller
    try {
      const result = await api<Draft>('draft', { ...base, ai }, controller.signal)
      if (!controller.signal.aborted) showDraft(result)
    } catch {
      if (!controller.signal.aborted)
        report('초안을 불러오지 못했습니다. 서버 연결과 선택한 점검 대상을 확인하세요.')
    } finally {
      if (request.current === controller) {
        request.current = undefined
        wait('')
      }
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
            <button
              className="btn primary"
              disabled={!model.available || !ready}
              onClick={() => create(true)}
            >
              {busy === 'ai' ? <LoaderCircle className="spin" /> : <Sparkles />}
              {busy === 'ai' ? '작성 중…' : 'AI 초안 작성'}
            </button>
          </div>
          {model.available ? (
            <p>{model.name} · 요청 문단은 서버 안에서 작성하고 판정과 수치는 점검 기록에서 가져옵니다.</p>
          ) : (
            <p>로컬 모델 연결 전에는 기본 양식을 사용할 수 있습니다.</p>
          )}
          {draft && <p>대상 또는 메모를 바꾸면 현재 초안이 초기화됩니다.</p>}
          <button className="text-btn direct" disabled={!memo.trim()} onClick={() => save(false)}>
            <ClipboardCheck size={17} />
            통보문 없이 메모만 조치 이력에 저장
          </button>
        </fieldset>
      </section>
      <section className="card case-panel review">
        <div className="card-title">
          <h2>통보문 검토</h2>
          {draft && <span className="count">{method}</span>}
          {draft && doc !== draft.document && (
            <button className="text-btn right" disabled={!!busy} onClick={() => showDraft(draft)}>
              초안 복원
            </button>
          )}
        </div>
        {error && (
          <div className="message warn" role="alert">
            {error}
          </div>
        )}
        {busy === 'ai' || busy === 'form' ? (
          <Empty>
            <LoaderCircle className="spin" />
            {busy === 'ai'
              ? '담당자 메모를 바탕으로 요청 문단을 작성하고 검증하고 있습니다.'
              : '점검 근거를 불러오고 있습니다.'}
            {busy === 'ai' && (
              <button className="btn" onClick={() => request.current?.abort()}>
                <X /> 작성 취소
              </button>
            )}
          </Empty>
        ) : draft ? (
          <>
            {draft.message && (
              <div role="status" className={'message ' + (method === '기본 양식' ? 'warn' : '')}>
                {draft.message}
              </div>
            )}
            <textarea
              className="doc"
              aria-label="통보문 초안"
              value={doc}
              maxLength={16000}
              disabled={!!busy}
              onChange={(e) => updateDocument(e.target.value)}
            />
            <div className="row between">
              <h3>근거 대조</h3>
              {checking && (
                <span className="muted" aria-live="polite">
                  확인 중…
                </span>
              )}
              <button
                className="text-btn"
                onClick={() => exportDevices(s, chosen, prev)}
                disabled={!chosen.length}
              >
                <Download size={15} />
                붙임 점검표
              </button>
            </div>
            <div aria-live="polite">
              {checks.map((c) => (
                <div key={c.label}>
                  <div className={'verify ' + (!c.ok ? 'failed' : '')}>
                    {c.ok ? <CheckCircle2 /> : <AlertCircle />}
                    {c.label}
                    <b>{c.ok ? (c.label === '요청 문단' ? '규칙 통과' : '일치') : '확인 필요'}</b>
                  </div>
                  {!c.ok && <p className="check-detail">{c.reason}</p>}
                </div>
              ))}
            </div>
            <label className="consent">
              <input
                type="checkbox"
                disabled={!!busy}
                checked={reviewed}
                onChange={(e) => review(e.target.checked)}
              />
              수신처, 요청 내용, 인용 수치를 원자료와 대조했습니다.
            </label>
            <div className="actions">
              <button
                className="btn"
                disabled={!valid || !!busy}
                onClick={() => download(dong + '_통보문.txt', doc)}
              >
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
  const { items, error, loading, load } = useRecords(true)
  const [view, setView] = useState('조치 이력')
  const trash = view === '휴지통'
  const rows = useRows(0, view)
  const [undo, setUndo] = useState<RecordItem>()
  const [saving, save] = useState(false)
  const [issue, warn] = useState('')
  async function move(item: RecordItem, trashed: boolean) {
    if (saving) return
    save(true)
    warn('')
    try {
      await api('actions/trash', { id: item.id, trashed })
      load((prev) => prev.map((r) => (r.id === item.id ? { ...r, trashed } : r)))
      setUndo(trashed ? item : undefined)
      open(undefined)
    } catch {
      warn('이력 변경을 저장하지 못했습니다. 서버 연결을 확인해 주세요.')
    } finally {
      save(false)
    }
  }
  const [filter, setFilter] = useState(q.get('dong') || '전체 행정동')
  const [round, choose] = useState(q.get('dong') ? q.get('round') + '차 점검' : '전체 기간')
  const [term, search] = useState('')
  const [item, open] = useState<RecordItem>()
  const list = items.filter(
    (i) =>
      i.trashed === trash &&
      (filter === '전체 행정동' || i.dong === filter) &&
      (round === '전체 기간' || round === i.round + '차 점검') &&
      [i.kind, ...i.ids, i.memo, i.document].join(' ').toLowerCase().includes(term.trim().toLowerCase()),
  )
  return (
    <>
      {!trash && items.some((i) => !i.trashed && String(i.id) === q.get('saved')) && (
        <div className="message success" role="status">
          <CheckCircle2 />
          조치 이력을 저장했습니다.
        </div>
      )}
      {issue && !item && (
        <div className="message warn" role="alert">
          {issue}
        </div>
      )}
      {undo && (
        <div className="toast undo-toast" role="status">
          <Trash2 size={18} />
          <span>{undo.dong} 기록을 휴지통으로 옮겼습니다.</span>
          <button disabled={saving} onClick={() => move(undo, false)}>
            <Undo2 size={16} />
            되돌리기
          </button>
          <button aria-label="알림 닫기" onClick={() => setUndo(undefined)}>
            <X size={16} />
          </button>
        </div>
      )}
      <section className="card table-card">
        <div className="card-title">
          <h2>{trash ? '휴지통' : '점검 및 조치 기록'}</h2>
          <span className="count">{list.length}건</span>
          <button
            className="btn primary right"
            onClick={() => go('notice', filter === '전체 행정동' ? {} : { dong: filter })}
          >
            조치 기록하기
          </button>
        </div>
        <div className="controls filters">
          <Segments
            label="기록 보관함"
            options={['조치 이력', '휴지통']}
            value={view}
            onChange={(v) => {
              setView(v)
              setUndo(undefined)
              warn('')
            }}
          />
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
              <tbody ref={rows}>
                {list.map((i) => (
                  <tr
                    key={i.id}
                    data-row={i.id}
                    onClick={() => {
                      warn('')
                      open(i)
                    }}
                  >
                    <td>{i.created}</td>
                    <td>{i.round}차</td>
                    <td>
                      <strong>{i.dong}</strong>
                    </td>
                    <td>{i.kind}</td>
                    <td>{i.ids.length}대</td>
                    <td>{i.document ? '통보문 확정' : '담당자 메모'}</td>
                    <td>
                      {trash && (
                        <button
                          className="text-btn"
                          aria-label={i.dong + ' 이력 복원'}
                          disabled={saving}
                          onClick={(e) => {
                            e.stopPropagation()
                            move(i, false)
                          }}
                        >
                          <ArchiveRestore size={16} />
                          복원
                        </button>
                      )}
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
                : trash
                  ? '조건에 맞는 삭제 기록이 없습니다.'
                  : items.some((i) => !i.trashed)
                    ? '조건에 맞는 조치 이력이 없습니다.'
                    : '저장한 조치 이력이 없습니다.'}
          </Empty>
        )}
      </section>
      {item && (
        <Modal title={item.dong + ' · ' + item.kind} close={() => open(undefined)}>
          <p>
            {item.created} 저장 · {item.round}차 점검 · {item.method}
            {item.model && ' · ' + item.model}
          </p>
          {item.facility && <p>안내 시설　{item.facility}</p>}
          {item.memo && (
            <>
              <h3>담당자 메모</h3>
              <p className="memo">{item.memo}</p>
            </>
          )}
          {item.document ? <pre>{item.document}</pre> : <p className="memo">{item.ids.join(', ')}</p>}
          {issue && (
            <div className="message warn" role="alert">
              {issue}
            </div>
          )}
          <div className="actions">
            <button
              className={'btn record-move' + (trash ? '' : ' to-trash')}
              disabled={saving}
              onClick={() => move(item, !trash)}
            >
              {trash ? (
                <>
                  <ArchiveRestore />
                  이력 복원
                </>
              ) : (
                <>
                  <Trash2 />
                  이력 삭제
                </>
              )}
            </button>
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
