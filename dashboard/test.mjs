import { chromium } from 'playwright-core'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { readFile } from 'node:fs/promises'
import assert from 'node:assert/strict'

const data = JSON.parse(await readFile('dist/data.json', 'utf8'))
const metrics = data.surveys
  .slice(0, 2)
  .map((s) => [
    s.snaps,
    s.valid,
    s.devices.length,
    s.devices.filter((d) => !d.flags.length && !d.pending).length,
    s.devices.flatMap((d) => d.legacy_flags).length,
    s.devices.flatMap((d) => d.flags).length,
    s.districts.filter((d) => d.eff <= 1).length,
  ])
assert.deepEqual(metrics, [
  [287, 281, 122, 70, 53, 52, 2],
  [282, 278, 122, 58, 66, 65, 3],
])
assert.equal(data.facilities.length, 130)
const port = process.env.TEST_PORT ?? '18173'
const server = spawn('.venv/bin/python', ['-B', 'server.py'], {
  env: {
    ...process.env,
    AIR_PORT: port,
    AIR_DB: process.env.TEST_COMPARE
      ? 'var/eval-' + Date.now() + '-' + process.pid + '.sqlite3'
      : 'var/ui-tests.sqlite3',
  },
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
    const url = new URL('http://localhost/' + path)
    if (!url.searchParams.has('round')) url.searchParams.set('round', 2)
    await page.goto(base + '#' + url.pathname.slice(1) + url.search)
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
  await page.locator('.message.success').waitFor()
  await page.reload()
  await page.locator('.message.success').waitFor()
  await page.locator('tbody tr').first().click()
  assert((await page.locator('dialog pre').textContent()).includes('구즉동'))
  await btn('닫기').click()
  await go('notice')
  await page.getByLabel('담당자 메모').fill('현장 확인 준비')
  await btn('통보문 없이 메모만 조치 이력에 저장').click()
  await page.locator('.message.success').waitFor()
  await go('facilities')
  const fac = await captured('안내표 내보내기')
  assert.equal(
    data.facilities.filter((f) => ['관평동', '구즉동', '상대동'].includes(f.originalDong)).length,
    17,
  )
  assert.equal(fac.length, 22)
  assert.equal(fac.filter((row) => row.includes('"상대동","초등학교"')).length, 4)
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
  if (!process.env.TEST_COMPARE) {
    const parseCsv = (lines) =>
      lines
        .slice(1)
        .map((line) =>
          [...line.matchAll(/"((?:[^"]|"")*)"(?:,|$)/g)].map((cell) => cell[1].replaceAll('""', '"')),
        )
    for (const s of data.surveys.slice(0, 2)) {
      await go('dashboard?round=' + s.uid)
      await page.locator('.insights').waitFor()
      const source = JSON.parse(await readFile('../var/history/rounds/' + s.uid + '.json', 'utf8'))
      assert.equal(source.revision, s.inputRevision)
      const districts = parseCsv(await captured('진단표 CSV 저장'))
      assert.deepEqual(
        districts.find((r) => r[2] === '노은2동').slice(-2),
        s.round === 2 ? ['6', '7'] : ['', ''],
      )
      const records = parseCsv(await captured('점검표 내보내기'))
      assert.equal(records.length, source.registered)
      for (const v of source.devices) {
        const row = records.find((r) => r[3] === v.id)
        const current = s.devices.find((d) => d.id === v.id)
        const flags = current.flags.map((f) => (f === '간헐' ? '간헐 보고' : f)).join(' · ') || '실효'
        assert.deepEqual(
          [row[0], row[1], row[2], row[4], row[5], row[6]],
          [s.start, s.end, v.dong, flags, current.change, ((100 * v.updates) / v.valid).toFixed(1) + '%'],
        )
        assert.deepEqual(
          [row[7], row[8], row[9], row[11], row[12]],
          [String(v.updates), String(v.valid), String(v.silence), v.last, String(v.status)],
        )
        assert.deepEqual(
          [row[13], row[14], row[15], row[18], row[19]],
          [s.uid, s.rule, current.hold, s.revision, source.revision],
        )
      }
      await go('facilities?dong=전체+행정동&round=' + s.uid)
      const places = parseCsv(await captured('안내표 내보내기'))
      assert.equal(places.length, 130)
      for (const f of data.facilities) {
        const row = places.find((r) => r[14] === f.id)
        const station = s.observed[f.id]
        const last = station && s.hourly[station.name].at(-1)
        assert.deepEqual(row.slice(0, 7), [
          s.start,
          s.end,
          f.dong,
          f.type,
          f.name,
          f.station,
          f.km.toFixed(2),
        ])
        assert.deepEqual(
          row.slice(7, 11),
          station ? [station.name, station.km.toFixed(2), last[0], String(last[1])] : ['', '', '', ''],
        )
        assert.deepEqual(row.slice(12, 18), [s.uid, s.rule, f.id, f.originalDong, f.match, f.allocation])
        assert(row.includes(s.revision) && row.includes(s.inputRevision))
      }
    }
    await page.getByLabel('배정 대조').selectOption('불일치')
    assert.equal((await captured('안내표 내보내기')).length, 12)
    await btn('시설·국가측정소 지도 열기').click()
    assert.equal(await page.locator('.map-pin.school').count(), 7)
    assert.equal(await page.locator('.map-pin.welfare').count(), 4)
    assert.equal(await page.locator('.map-pin.station').count(), 21)
    const f = data.facilities.find((f) => f.name === '대전상대초등학교')
    await page.getByLabel('지도 지점 선택').selectOption(f.id)
    await btn('이 시설 안내 작성').click()
    await btn('기본 양식').click()
    const doc = await draft.inputValue()
    assert(
      doc.includes(f.id) &&
        doc.includes('현재 운영 미확인') &&
        doc.includes('좌표 기준 상대동') &&
        !doc.includes('µg/m³'),
    )
    await go()
    for (const [title, n] of [
      ['무보고 전환', 7],
      ['신규 무보고', 6],
      ['현재 무보고', 11],
    ]) {
      await page.locator('.subtitle .ask-launch').click()
      await page.locator('.answer-list').waitFor()
      await btn('노은2동 무보고 전환').click()
      await page
        .locator('.answer-list')
        .getByText(title + ' ' + n + '대', { exact: true })
        .click()
      await page.locator('.device-table').waitFor()
      const rows = parseCsv(await captured('점검표 내보내기'))
      assert.equal(rows.length, n)
      assert(rows.every((r) => r[2] === '노은2동' && r[4] === '무보고'))
      assert.equal(
        rows.some((r) => r[3].endsWith('014F')),
        n !== 6,
      )
      await go()
    }
    await page.locator('.heat summary').click()
    assert.equal(await page.locator('.heat-row button').count(), 312)
    assert.equal((await page.locator('.heat-row button:not(:disabled)').count()) > 0, true)
    const first = page.locator('.heat-row button:not(:disabled)').first()
    const count = await first.textContent()
    await first.click()
    await page.locator('.device-table').waitFor()
    assert.equal(await page.locator('.table-card .count').textContent(), count + '대')
    await go()
    await page.locator('.evidence-link').filter({ hasText: '29초' }).click()
    assert.equal((await captured('점검표 내보내기')).length, 6)
    await go()
    await page.locator('.subtitle .ask-launch').click()
    await page.locator('.answer-list').waitFor()
    await btn('0110 판정').click()
    await page.locator('.answer-list button').filter({ hasText: '0110' }).click()
    await page.locator('dialog .message.warn').waitFor()
    assert((await page.locator('dialog').textContent()).includes('최소 20회'))
    await btn('닫기').click()
    await go('dashboard?round=1')
    await page.locator('.subtitle .ask-launch').click()
    await page.locator('.answer-list button').filter({ hasText: '시설 배정 확인' }).click()
    assert.equal((await captured('안내표 내보내기')).length, 12)
    await go('history')
    await page.locator('tbody tr').first().click()
    for (const state of ['접수', '처리 중', '완료']) {
      await page.getByLabel('검토·조치 내용').fill('시험 ' + state)
      await btn(state + ' 기록').click()
      await page.getByText('조치 경과 · ' + state, { exact: true }).waitFor()
    }
    await btn('닫기').click()
    await page.reload()
    await page.locator('tbody tr').first().click()
    await page.getByText('조치 경과 · 완료', { exact: true }).waitFor()
    await btn('닫기').click()
    await page.route('**/api/collection', (route) =>
      route.fulfill({
        json: {
          available: true,
          start: '2026-12-30T00:00:00+09:00',
          status: 'failed',
          total: { scheduled: 2, saved: 1, missing: 1, longest_missing_min: 5 },
          daily: {},
        },
      }),
    )
    await go()
    await page.getByText(/수집 이상/).waitFor()
    assert((await page.locator('.collector').textContent()).includes('50.0%'))
    await page.unroute('**/api/collection')
    console.log(
      'Passed v4: 244 device rows, 260 facility rows, map, hold, summary links, heatmap, group, workflow and simulated collection alert.',
    )
  }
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
  // Predefined request concepts, independent of the model validator. A conflicting
  // premise in case 4 must become a request to check the reading, never a diagnosis.
  const requirements = [
    [/전원|전력/, /기둥/, /통신/, /확인|점검/],
    [/보고\s*주기/, /수신/, /조치\s*결과/, /회신|알려|통보/],
    [/미갱신|무갱신|갱신되지|갱신이.*않/, /통신/, /일정|계획/, /회신|알려|통보/],
    [/무보고|보고.*않/, /영점|측정.*기록/, /확인|점검/],
    [/방문\s*전|방문.*앞서/, /담당\s*부서/, /연락|통화/],
    [/전원/, /표시등|상태등/, /통신/, /결과/, /공유|통보|알려/],
    [/기둥/, /전원/, /연결|통신/],
    [/측정소\s*명|측정소.*이름/, /관측\s*시각|관측\s*시간/, /최신/, /확인/],
    [],
    [/측정소/, /시설/, /다를\s*수|차이|상이할\s*수/],
  ]
  const samples = []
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
    const picked = await page.locator('.pick-list .row:has(input:checked)').allTextContents()
    assert.equal(picked.length, selected.length)
    for (const v of selected)
      assert(picked.some((row) => row.includes(v.id) && v.flags.every((flag) => row.includes(flag))))
    if (facility) {
      const f = data.facilities.find((f) => f.name === facility && f.dong === dong)
      const panel = await page.locator('.case-panel').first().textContent()
      assert(panel.includes(f.id) && panel.includes(f.km.toFixed(2) + ' km'))
      assert(panel.includes(round === 1 ? '26 µg/m³' : '기간 내 관측값 없음'))
    }
    const start = performance.now()
    const [response] = await Promise.all([
      page.waitForResponse((r) => r.url() === base + 'api/draft', { timeout: 260000 }),
      btn(useAI ? 'AI 초안 작성' : '기본 양식').click(),
    ])
    const result = await response.json()
    await draft.waitFor()
    const ms = Math.round(performance.now() - start)
    const doc = await draft.inputValue()
    assert.equal(doc, result.document)
    assert(doc.includes(s.uid) && doc.includes(s.rule))
    const attachment = await captured(facility ? '시설 안내표' : '붙임 점검표')
    assert.equal(attachment.length, 1 + (facility ? 1 : selected.length))
    assert(
      attachment
        .slice(1)
        .every(
          (row) =>
            row.includes(s.uid) &&
            row.includes(s.rule) &&
            row.includes(s.revision) &&
            row.includes(s.inputRevision) &&
            row.includes(s.start) &&
            row.includes(s.end),
        ),
    )
    assert.equal((await captured('문안 저장')).join('\r\n'), doc)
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
      const csvRow = attachment.find((t) => t.includes(d.id))
      assert(
        csvRow?.includes(d.rateLabel) && csvRow.includes(d.dong) && d.flags.every((f) => csvRow.includes(f)),
      )
      if (d.hold) assert(row.includes(d.hold) && csvRow.includes(d.hold))
      if (d.id.endsWith('0110')) assert(!result.text.includes('고착') && row.includes('0 고착 보류'))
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
      const csvRow = attachment[1]
      assert(
        doc.includes(f.id) &&
          csvRow.includes(f.id) &&
          csvRow.includes(f.name) &&
          csvRow.includes(f.km.toFixed(2)),
      )
      assert(
        round === 1
          ? csvRow.includes('2026-11-01 04:00') && csvRow.includes('"26"')
          : csvRow.includes('","","","",""'),
      )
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
    const sample = {
      case: n + 1,
      round,
      dong,
      ms,
      model: result.model,
      method: result.method,
      attempts: result.attempts,
      failures: result.failures,
      text: result.text,
      revision: s.revision,
      memoMatch: memo ? requirements[n].every((x) => x.test(result.text)) : null,
      extraReply: !!memo && !memo.includes('회신') && result.text.includes('회신'),
      unsupported:
        /고장|확정|때문|로 인한|복구.*완료|작동하지|동시에 나타난|발생했|발생하였|정상입니다|수리되/.test(
          result.text,
        ),
    }
    if (sample.extraReply) assert(result.message.includes('회신'))
    n++
    if (useAI && process.env.AIR_OLLAMA_MODEL) assert.equal(result.model, process.env.AIR_OLLAMA_MODEL)
    if (result.method !== (useAI ? 'AI 초안' : '기본 양식')) fallback++
    assert.deepEqual(failed, [])
    assert(eligible)
    if (!process.env.TEST_COMPARE) {
      await rejectEdit(
        doc.replace('등록 측정기 ' + loc.length + '대', '등록 측정기 ' + (loc.length + 1) + '대'),
      )
      assert.equal(await draft.inputValue(), doc)
      await page.locator('.consent input').check()
    }
    await btn('확정 및 이력 저장').click()
    await page.locator('.message.success').waitFor()
    await page.locator('tbody tr').first().click()
    assert.equal(await page.locator('dialog pre').textContent(), doc)
    const saved = (await (await page.request.get(base + 'api/actions')).json())[0]
    assert.equal(saved.document, doc)
    assert.equal(saved.original, doc)
    assert.equal(saved.method, result.method)
    assert.equal(saved.model, result.model)
    assert.equal(saved.attempts, result.attempts)
    assert.equal(saved.memo, memo)
    assert.equal(saved.revision, s.revision)
    assert.equal(saved.inputRevision, s.inputRevision)
    sample.edited = saved.edited
    assert.equal(sample.edited, false)
    assert.equal(saved.uid, s.uid)
    assert.deepEqual(
      saved.ids,
      selected.map((d) => d.id),
    )
    assert.deepEqual(
      saved.events.map((e) => e.state),
      ['작성', '자체 검토', '요청'],
    )
    assert.deepEqual(await captured(facility ? '시설 안내표' : '점검표'), attachment)
    assert.equal((await captured('통보문')).join('\r\n'), doc)
    samples.push(sample)
    console.log('CASE', JSON.stringify(sample))
    await btn('닫기').click()
    await page.locator('dialog').waitFor({ state: 'detached' })
  }
  console.log(
    'METRICS',
    JSON.stringify({
      arm: process.env.TEST_NOTICES === '1' ? process.env.AIR_OLLAMA_MODEL : '기본 양식',
      n: samples.length,
      ai: samples.filter((v) => v.method === 'AI 초안').length,
      fallback,
      retry: samples.filter((v) => v.attempts > 1).length,
      meanMs: samples.reduce((n, v) => n + v.ms, 0) / samples.length,
      maxMs: Math.max(...samples.map((v) => v.ms)),
      match: samples.filter((v) => v.memoMatch).length,
      memos: samples.filter((v) => v.memoMatch !== null).length,
      unsupported: samples.filter((v) => v.unsupported).length,
      extraReply: samples.filter((v) => v.extraReply).map((v) => v.case),
      aiMemoMatched: samples.filter((v) => v.method === 'AI 초안' && v.memoMatch).length,
      aiMemos: samples.filter((v) => v.method === 'AI 초안' && v.memoMatch !== null).length,
      changedFromDraft: samples.filter((v) => v.edited).length,
      staffEdits: null,
    }),
  )
  if (!process.env.TEST_COMPARE)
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
  if (process.env.TEST_LAYOUTS === '1') {
    await page.unroute('**/api/draft')
    await page.unroute('**/api/model')
    await page.emulateMedia({ reducedMotion: 'reduce' })
    const overflowCases = []
    let layouts = 0
    for (const theme of ['day', 'night']) {
      await page.setViewportSize({ width: 1440, height: 900 })
      await go()
      if (theme === 'night') await btn('다크 모드').click()
      for (const width of [320, 375, 390, 640, 768, 880, 1024, 1280, 1600]) {
        await page.setViewportSize({ width, height: 860 })
        for (const p of [
          'dashboard?round=history-2',
          'devices?open=A2AAAA0000000110',
          'facilities?dong=전체+행정동',
          'notice?dong=관평동&id=A2AAAA0000000110',
          'history',
        ]) {
          await go(p)
          if (p.startsWith('dashboard')) {
            await page.locator('.heat summary').click()
            await page.locator('.subtitle .ask-launch').click()
            await page.locator('.answer-list').waitFor()
          }
          if (p.startsWith('facilities')) await btn('시설·국가측정소 지도 열기').click()
          if (p.startsWith('notice')) {
            await btn('기본 양식').click()
            await page.locator('.doc').waitFor()
          }
          if (p === 'history') {
            await page.locator('tbody tr').first().click()
            await page.locator('.timeline').waitFor()
          }
          const overflow = await page.evaluate(() =>
            Math.max(
              document.documentElement.scrollWidth - innerWidth,
              ...[
                ...document.querySelectorAll(
                  'dialog, .modal-body, .insights, .pin-detail, .case-panel, .step-form, .title-row, .readings, .credit',
                ),
              ].map((el) => el.scrollWidth - el.clientWidth),
            ),
          )
          layouts++
          if (overflow > 1) overflowCases.push({ p, width, theme, overflow })
          if (await page.locator('dialog').count()) await page.keyboard.press('Escape')
        }
      }
    }
    assert.deepEqual(overflowCases, [])
    console.log('Both themes, expanded layouts passed:', layouts)
  }
  assert.deepEqual(err, [])
  console.log(
    'Passed: both periods, exports, drill-down, evidence, review, records, filters, search, theme, navigation, map modes, swipe, 45 responsive layouts, 10 notices, saved documents and invalid edits.',
  )
} finally {
  await browser.close()
  server.kill()
  if (server.exitCode === null && !server.signalCode) await once(server, 'exit')
}
