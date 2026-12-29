import { chromium } from 'playwright-core'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { readFile } from 'node:fs/promises'
import assert from 'node:assert/strict'

const data = JSON.parse(await readFile('dist/data.json', 'utf8'))
const metrics = data.surveys.map((s) => [
  s.snaps,
  s.valid,
  s.devices.length,
  s.devices.filter((d) => !d.flags.length).length,
  s.devices.flatMap((d) => d.flags).length,
  s.districts.filter((d) => d.eff <= 1).length,
])
assert.deepEqual(metrics, [
  [287, 281, 122, 70, 53, 2],
  [282, 278, 122, 58, 66, 3],
])
assert.equal(data.facilities.length, 130)
const port = process.env.TEST_PORT ?? '18173'
const server = spawn('.venv/bin/python', ['-B', 'server.py'], {
  env: { ...process.env, AIR_PORT: port, AIR_DB: 'var/ui-tests.sqlite3' },
  stdio: ['ignore', 'pipe', 'inherit'],
})
const browser = await chromium.launch({
  executablePath: process.env.CHROME_PATH || '/usr/bin/google-chrome',
  args: ['--disable-dev-shm-usage', '--disable-gpu'],
})
try {
  const page = await browser.newPage({ viewport: { width: 1366, height: 900 } })
  const err = []
  page.on('pageerror', (e) => err.push(e.message))
  page.on('response', (r) => {
    if (r.status() >= 400) err.push(r.url())
  })
  page.setDefaultTimeout(6500)
  const base = 'http://127.0.0.1:' + port + '/'
  const btn = (name) => page.getByRole('button', { name, exact: true })
  const go = async (path = 'dashboard') => {
    await page.goto(base + '#' + path)
    await page.waitForSelector('h1')
  }
  const captured = async (name) => {
    const [file] = await Promise.all([page.waitForEvent('download'), btn(name).click()])
    return (await readFile(await file.path(), 'utf-8')).split('\r\n')
  }
  await go()
  await page.waitForSelector('.stat')
  assert.deepEqual(await page.locator('.number').allTextContents(), ['122대', '58대', '64대', '3개 동'])
  assert.equal((await captured('점검표 내보내기')).length, 123)
  assert.equal((await captured('진단표 CSV 저장')).length, 14)
  await btn('지도 크게 보기').click()
  await page.locator('dialog .map-label.alert').first().click()
  await page.getByRole('heading', { name: '구즉동 측정망 진단' }).waitFor()
  await page.locator('dialog').getByText('측정기 점검').click()
  await page.waitForSelector('.filters')
  assert.equal(await page.locator('tbody tr').count(), 9)
  await page.locator('tbody tr').first().click()
  assert.equal((await captured('측정 기록 CSV')).length, 283)
  await btn('점검 건 열기').click()
  await page.waitForSelector('.pick-list')
  assert.equal(await page.locator('.pick-list :checked').count(), 1)
  await page.getByLabel('담당자 메모').fill('전원과 기둥 통신 상태 확인 요청')
  await btn('기본 양식').click()
  const draft = page.getByLabel('통보문 초안')
  const original = await draft.inputValue()
  assert.equal(await page.locator('.verify.failed').count(), 0)
  await draft.fill(original.replace('등록 측정기 9대', '등록 측정기 99대'))
  await page.locator('.verify.failed').first().waitFor()
  assert.equal(await page.locator('.verify.failed').count(), 1)
  assert(await btn('문안 저장').isDisabled())
  await page.locator('.consent input').check()
  assert(await btn('확정 및 이력 저장').isDisabled())
  await draft.fill(original)
  assert(await btn('확정 및 이력 저장').isDisabled())
  async function rejectEdit(text) {
    await draft.fill(text)
    await page.locator('.verify.failed').first().waitFor()
    await page.locator('.consent input').check()
    assert(await btn('문안 저장').isDisabled())
    assert(await btn('확정 및 이력 저장').isDisabled())
    await btn('초안 복원').click()
    assert.equal(await page.locator('.verify.failed').count(), 0)
  }
  await rejectEdit(original.replace(/A2AAAA[A-Z0-9]{10}/, 'A2AAAA000000FFFF'))
  await rejectEdit(original.replace(/붙임.*/, '붙임　없음.  끝.'))
  for (const paragraph of [
    '',
    '현장에서 고장이 확정되었습니다.',
    '이상 의심 유형이 없으므로 회신해 주시기 바랍니다.',
    '선택한 측정기 5대를 확인해 주시기 바랍니다.',
  ]) {
    const parts = original.split('\n\n')
    parts[2] = paragraph
    await rejectEdit(parts.join('\n\n'))
  }
  const edited = original.split('\n\n')
  edited[2] = '선택한 측정기 1대를 점검해 주시기 바랍니다.'
  await draft.fill(edited.join('\n\n'))
  await page.locator('.verify').first().waitFor()
  assert.equal(await page.locator('.verify.failed').count(), 0)
  await btn('초안 복원').click()
  if (process.env.TEST_AI) {
    await btn('AI 초안 작성').click()
    await draft.waitFor({ timeout: 260000 })
    assert.equal(await page.locator('.review .count').textContent(), 'AI 초안')
    assert.equal(await page.locator('.verify.failed').count(), 0)
    console.log('Local AI draft:', (await draft.inputValue()).split('\n').at(-3))
  }
  await page.locator('.consent input').check()
  await btn('확정 및 이력 저장').click()
  await page.getByRole('status').waitFor()
  await page.reload()
  await page.getByRole('status').waitFor()
  await page.locator('tbody tr').first().click()
  assert((await page.locator('dialog pre').textContent()).includes('구즉동'))
  await btn('닫기').click()
  await go('notice')
  await page.getByLabel('담당자 메모').fill('현장 확인 준비')
  await btn('통보문 없이 메모만 조치 이력에 저장').click()
  await page.getByRole('status').waitFor()
  await go('facilities')
  const fac = await captured('안내표 내보내기')
  assert.equal(fac.length, 18)
  assert(fac[1].includes('""'))
  await page.locator('.calendar>button').click()
  await page.locator('.popover button').first().click()
  await page.getByText('1차 점검', { exact: false }).first().waitFor()
  const first = await captured('안내표 내보내기')
  assert(first[1].includes('2026-11-01 04:00'))
  await page.locator('tbody tr button').first().click()
  await btn('기본 양식').click()
  const facilityDoc = await draft.inputValue()
  assert(facilityDoc.includes('26 µg/m³'))
  await rejectEdit(facilityDoc.replace('26 µg/m³', '62 µg/m³'))
  await rejectEdit(facilityDoc.replace(/^수신.+/, '수신　다른 시설 담당자'))
  await rejectEdit(facilityDoc.replace(/직선거리는 [0-9.]+ km/, '직선거리는 400 km'))
  assert.equal(await page.locator('.verify.failed').count(), 0)
  await go('dashboard?round=1')
  await page.waitForSelector('.stat')
  assert.deepEqual(await page.locator('.number').allTextContents(), ['122대', '70대', '52대', '2개 동'])
  await page.locator('.type-list button').first().click()
  await page.waitForSelector('.filters')
  assert.equal((await captured('점검표 내보내기')).length, 34)
  await btn('다음').click()
  await page.getByLabel('측정기 ID 검색').fill('없는기기')
  await page.locator('.empty').waitFor()
  await btn('초기화').click()
  assert.equal(await page.locator('tbody tr').count(), 12)
  assert.equal(await page.locator('.segments').count(), 0)
  await go('devices')
  await btn('신규').click()
  assert.equal(await page.locator('.table-card .count').textContent(), '12대')
  assert((await page.locator('tbody td:nth-child(4)').allTextContents()).every((x) => x === '신규'))
  await go('facilities')
  await btn('초등학교').click()
  await page.locator('tbody tr').first().waitFor()
  assert((await page.locator('tbody td:nth-child(2)').allTextContents()).every((x) => x === '초등학교'))
  await btn('다크 모드').click()
  await btn('사이드바 접기').click()
  await page.reload()
  await btn('사이드바 펼치기').waitFor()
  assert.equal(await page.locator('html').getAttribute('data-theme'), 'night')
  await btn('사이드바 펼치기').click()
  await btn('다크 모드').click()
  const id = data.surveys[1].devices[0].id
  for (let i = 0; i < 2; i++) {
    await page.keyboard.press('Control+k')
    const input = page.locator('dialog input')
    await input.fill(id.toLowerCase())
    await input.press('Enter')
    await page.locator('tbody .mono').filter({ hasText: id }).waitFor()
    assert.equal(await page.locator('html').getAttribute('data-theme'), 'day', 'Search must preserve theme')
    assert.equal(await page.locator('tbody tr').count(), 1)
    await btn('초기화').click()
  }
  await go()
  await btn('실효율').click()
  assert.match(await page.locator('.map-label').first().textContent(), /%/)
  await btn('점검 상태').click()
  await page.locator('.map-label.alert').first().click()
  await page.locator('dialog').waitFor()
  await page.keyboard.press('Escape')
  await page.locator('dialog').waitFor({ state: 'detached' })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.locator('.dock').waitFor()
  await btn('메뉴').click()
  await page.locator('.rail.opened').waitFor()
  await btn('메뉴 닫기').click()
  await btn('통합 검색 열기').click()
  const handle = page.locator('dialog .modal-head')
  await handle.hover()
  const box = await handle.boundingBox()
  await page.mouse.down()
  await page.mouse.move(box.x + box.width / 2, box.y + 130, { steps: 8 })
  await page.mouse.up()
  await page.locator('dialog').waitFor({ state: 'detached' })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.setViewportSize({ width: 1440, height: 836 })
  await go()
  await page.locator('.overview').waitFor()
  await page.evaluate(() => document.fonts.ready)
  for (const theme of ['day', 'night']) {
    assert.equal(await page.locator('html').getAttribute('data-theme'), theme)
    const layout = await page.evaluate(() => {
      const rail = document.querySelector('.rail')
      const layer = document.querySelector('.atmosphere')
      const frost = getComputedStyle(rail, '::before')
      const rect = layer.getBoundingClientRect()
      return {
        layers: document.querySelectorAll('.atmosphere').length,
        viewport: [rect.x, rect.y, rect.width, rect.height],
        pointer: getComputedStyle(layer).pointerEvents,
        rail: [
          getComputedStyle(rail).borderRightWidth,
          getComputedStyle(rail).boxShadow,
          getComputedStyle(rail).filter,
        ],
        frost: frost.backdropFilter,
        panels: [...document.querySelectorAll('.overview > .card')].map(
          (el) => getComputedStyle(el).backgroundColor,
        ),
        visible: document.querySelector('.overview').getBoundingClientRect().bottom <= innerHeight,
      }
    })
    assert.equal(layout.layers, 1)
    assert.deepEqual(layout.viewport, [0, 0, 1440, 836])
    assert.equal(layout.pointer, 'none')
    assert.deepEqual(layout.rail, ['0px', 'none', 'none'])
    assert.match(layout.frost, /blur\(16px\)/)
    assert.deepEqual(layout.panels, Array(3).fill(theme === 'day' ? 'rgb(255, 255, 255)' : 'rgb(23, 36, 58)'))
    assert.ok(layout.visible)
    await btn('다크 모드').click()
  }
  console.log('Passed v3: one shared backdrop and opaque data panels at 1440×836 in both themes.')
  for (const width of [320, 375, 390, 640, 768, 880, 1024, 1280, 1600]) {
    await page.setViewportSize({ width, height: 900 })
    for (const p of ['dashboard', 'devices', 'facilities', 'notice', 'history']) {
      await go(p)
      await page.waitForTimeout(65)
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)
      assert.equal(overflow, 0, p + ' overflow at ' + width)
    }
  }
  await page.setViewportSize({ width: 1366, height: 900 })
  let fallback = 0
  const jobs = [
    [2, '구즉동', 0, '0008', '전원과 기둥 통신 상태 확인 요청'],
    [1, '신성동', 0, '013B', '보고 주기와 수신 상태를 확인하고 조치 결과를 회신해 주세요.'],
    [2, '상대동', 0, '026E', '연속 미갱신 구간의 통신 상태 확인과 조치 일정 회신 요청'],
    [1, '관평동', 0, '0110', '무보고와 영점 고착이 동시에 나타난 원인을 확인해 주세요.'],
    [2, '구즉동', 3, '', '현장 방문 전 담당 부서에 사전 연락을 부탁드립니다.'],
    [2, '상대동', 2, '', '현장에서 전원 표시등과 통신 상태를 확인한 뒤 결과를 공유해 주세요.'],
    [1, '온천1동', 2, '0001', '기둥 전원과 측정기 연결 상태를 확인해 주세요.'],
    [
      1,
      '관평동',
      1,
      '',
      '학교에 측정소명과 관측시각을 함께 알리고 최신 자료 재확인 요청',
      '대전용산초등학교',
    ],
    [2, '관평동', 1, '', '', '대전용산초등학교'],
    [
      1,
      '구즉동',
      1,
      '',
      '인근 측정소의 관측값은 시설 자체 측정값과 다를 수 있음을 알려주세요.',
      '구즉초등학교',
    ],
  ]
  let n = 0
  for (const [round, dong, ki, suffix, memo, facility] of jobs) {
    const s = data.surveys[round - 1],
      loc = s.devices.filter((v) => v.dong === dong)
    const selected = facility ? [] : loc.filter((v) => (suffix ? v.id.endsWith(suffix) : v.flags.length))
    const kind = ['원인 확인·복구 요청', '대체 정보 안내', 'CCTV 기둥 점검', '기타 조치'][ki]
    const link =
      'notice?' +
      new URLSearchParams({
        round,
        dong,
        ...(facility ? { facility } : suffix ? { id: selected[0].id } : {}),
      })
    await go(link)
    await page.locator('.pick-list').waitFor()
    await page.getByLabel('조치 유형').selectOption({ label: kind })
    if (facility && (await page.locator('.pick-list :checked').count())) await btn('선택 해제').click()
    assert.equal(await page.locator('.pick-list :checked').count(), selected.length)
    if (memo) await page.getByLabel('담당자 메모').fill(memo)
    const useAI = process.env.TEST_NOTICES === '1'
    const start = Date.now()
    const [response] = await Promise.all([
      page.waitForResponse((r) => r.url() === base + 'api/draft', { timeout: 260000 }),
      btn(useAI ? 'AI 초안 작성' : '기본 양식').click(),
    ])
    const result = await response.json()
    await draft.waitFor()
    const ms = Date.now() - start
    const doc = await draft.inputValue()
    const rows = doc.split('\n')
    const recipient =
      facility ||
      ['대전광역시 미세먼지 측정망 담당 부서', '', '유성구 방범 CCTV 담당 부서', '유성구 환경 담당 부서'][ki]
    const defects = []
    if (
      !rows[0].includes(recipient) ||
      !rows[1].includes(dong) ||
      !rows[1].includes(kind) ||
      !rows.at(-1).startsWith('붙임') ||
      !rows.at(-3).trim()
    )
      defects.push('format')
    if (
      !doc.includes(s.start + ' ~ ' + s.end) ||
      !doc.includes(
        '등록 측정기 ' + loc.length + '대 중 실효 기기는 ' + loc.filter((d) => !d.flags.length).length + '대',
      )
    )
      defects.push('summary')
    if ((doc.match(/A2AAAA[A-Z0-9]{10}/g) || []).length !== selected.length) defects.push('number of IDs')
    for (const d of selected) {
      const row = rows.find((t) => t.includes(d.id)) || ''
      if (
        !row.includes(((100 * (d.codes.match(/r/g) || []).length) / s.valid).toFixed(1) + '%') ||
        d.flags.some((f) => !row.includes(f))
      )
        defects.push('device')
      if (
        d.flags.includes('0 고착')
          ? !row.includes(d.positive + '회') || !row.includes(d.zero + '회')
          : !row.includes(d.silence + '분')
      )
        defects.push('evidence')
    }
    if (facility) {
      const f = data.facilities.find((f) => f.name === facility && f.dong === dong)
      if (!doc.includes(f.km.toFixed(2) + ' km') || !doc.includes(f.station)) defects.push('distance')
      if (
        round === 1
          ? !doc.includes('관평동 측정소에서 2026-11-01 04:00') || !doc.includes('26 µg/m³')
          : !doc.includes('관측값은 확보되지 않았습니다') || doc.includes('µg/m³')
      )
        defects.push('observation')
    }
    const failed = await page.locator('.verify.failed').allTextContents()
    await page.locator('.consent input').check()
    const eligible = await btn('확정 및 이력 저장').isEnabled()

    assert.deepEqual(defects, [])
    if (useAI)
      console.log(
        'AI notice',
        ++n,
        JSON.stringify({
          round,
          dong,
          ms,
          method: result.method,
          attempts: result.attempts,
          failed,
          text: result.text,
        }),
      )
    if (result.method !== (useAI ? 'AI 초안' : '기본 양식')) fallback++
    assert.deepEqual(failed, [])
    assert(eligible)
    await btn('확정 및 이력 저장').click()
    await page.locator('.message.success').waitFor()
    await page.locator('tbody tr').first().click()
    assert.equal(await page.locator('dialog pre').textContent(), doc)
    await btn('닫기').click()
    await page.locator('dialog').waitFor({ state: 'detached' })
  }
  assert.equal(fallback, 0, 'AI output must pass without falling back to a template')

  // Exercise v2 with a separate test database and browser storage.
  await go('history')
  const newest = page.locator('tbody tr').first()
  await newest.waitFor()
  const savedId = await newest.getAttribute('data-row')
  const recorded = page.locator('tbody tr[data-row="' + savedId + '"]')
  await recorded.click()
  const savedDoc = await page.locator('dialog pre').textContent()
  await btn('이력 삭제').click()
  await btn('되돌리기').waitFor()
  assert.equal(await recorded.count(), 0)
  assert(
    !(await (await page.request.get(base + 'api/actions')).json()).some((row) => String(row.id) === savedId),
  )
  await btn('되돌리기').click()
  await recorded.click()
  assert.equal(await page.locator('dialog pre').textContent(), savedDoc)
  await btn('이력 삭제').click()
  await btn('되돌리기').waitFor()
  await go('history')
  await btn('휴지통').click()
  await recorded.getByText('복원').click()
  await recorded.waitFor({ state: 'detached' })
  await btn('조치 이력').click()
  await recorded.click()
  assert.equal(await page.locator('dialog pre').textContent(), savedDoc)
  await btn('닫기').click()

  await go()
  assert.equal(await page.locator('[data-counting]').count(), 0)
  await btn('내보내기 범위 선택').click()
  const [suspects] = await Promise.all([
    page.waitForEvent('download'),
    page.locator('#csv-options button').nth(1).click(),
  ])
  assert.equal((await readFile(await suspects.path(), 'utf8')).split('\r\n').length, 65)
  await btn('내보내기 범위 선택').click()
  await page.keyboard.press('Escape')
  assert(await page.locator('#csv-options').evaluate((e) => e.inert))
  await page.emulateMedia({ reducedMotion: 'no-preference' })
  await go()
  const stat = page.locator('.stat').nth(1)
  await stat.click()
  await page.locator('.stat-detail:not([inert])').waitFor()
  assert.equal(await page.locator('.rank-bars button').count(), 13)
  await stat.press('Enter')
  await page.waitForFunction(() => document.querySelector('.stat-detail').offsetHeight === 0)
  await page.locator('.stat').last().click()
  assert.equal(await page.locator('.rank-bars button').count(), 3)
  await stat.press('Escape')
  await page.waitForFunction(() => document.querySelector('.stat-detail').offsetHeight === 0)

  const ordered = () => page.locator('.priority-row strong').allTextContents()
  const initialOrder = await ordered()
  const grip = btn('구즉동 순서 변경')
  for (const cancel of [true, false]) {
    await grip.hover()
    const bottom = await page.locator('.handle').last().boundingBox()
    await page.mouse.down()
    await page.mouse.move(bottom.x + 10, bottom.y + 20, { steps: 8 })
    assert.equal(await page.locator('.yielding').count(), 2)
    if (cancel) await page.keyboard.press('Escape')
    await page.mouse.up()
    assert.deepEqual(await ordered(), cancel ? initialOrder : ['관평동', '상대동', '구즉동'])
  }
  await go()
  assert.equal((await ordered()).at(-1), '구즉동')
  await grip.press('ArrowUp')
  assert.equal((await ordered())[1], '구즉동')
  await btn('내 순서').click()
  await btn('구즉동 위로').click()
  assert.deepEqual(await ordered(), initialOrder)
  await btn('완료').click()
  await page.getByLabel('행정동 정렬').selectOption('가나다순')
  const names = await page.locator('.districts tbody td:first-child strong').allTextContents()
  assert.deepEqual(
    names,
    names.slice().sort((a, b) => a.localeCompare(b, 'ko')),
  )
  await go('devices')
  await btn('보고율').click()
  assert.equal(await page.locator('th[aria-sort=ascending]').textContent(), '보고율')
  await btn('다음').click()
  assert.equal(await page.locator('.pagination [aria-current]').textContent(), '2')
  await btn('이전').click()
  assert.equal(await page.locator('.pagination [aria-current]').textContent(), '1')
  await btn('최장 무갱신').click()
  const minutes = (await page.locator('tbody td:nth-child(6)').allTextContents()).map((x) => parseInt(x, 10))
  assert.deepEqual(
    minutes,
    minutes.slice().sort((a, b) => b - a),
  )

  // Intercept the model request so cancellation does not require a running LLM.
  await page.route('**/api/model', (route) => route.fulfill({ json: { available: true, name: 'test' } }))
  await go('notice')
  await page.getByLabel('담당자 메모').fill('통신 상태 확인 요청')
  await btn('기본 양식').click()
  const prior = await page.getByLabel('통보문 초안').inputValue()
  await page.route('**/api/draft', async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 450))
    await route.fulfill({ json: { document: 'late response' } })
  })
  await btn('AI 초안 작성').click()
  await btn('작성 취소').click()
  await page.waitForTimeout(500)
  assert.equal(await page.getByLabel('통보문 초안').inputValue(), prior)
  assert.equal(await page.getByLabel('담당자 메모').inputValue(), '통신 상태 확인 요청')
  console.log(
    'Passed v2: trash, undo, reload, reduced motion, scoped CSV, card reversal, drag, Escape, reorder, sorting, pagination and draft cancellation.',
  )
  assert.deepEqual(err, [])
  console.log(
    'Passed: both periods, exports, drill-down, evidence, review, records, filters, search, theme, navigation, map modes, swipe, 45 responsive layouts, 10 notices, saved documents and invalid edits.',
  )
} finally {
  await browser.close()
  server.kill()
  if (server.exitCode === null && !server.signalCode) await once(server, 'exit')
}
