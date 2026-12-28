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
  assert.equal(await page.locator('.verify.failed').count(), 1)
  await page.locator('.consent input').check()
  assert(await btn('확정 및 이력 저장').isDisabled())
  await draft.fill(original)
  assert(await btn('확정 및 이력 저장').isDisabled())
  if (process.env.TEST_AI) {
    await btn('AI 초안 작성').click()
    await draft.waitFor({ timeout: 90000 })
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
  assert((await draft.inputValue()).includes('26 µg/m³'))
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
  for (const width of [320, 375, 390, 640, 768, 880, 1024, 1280, 1600]) {
    await page.setViewportSize({ width, height: 900 })
    for (const p of ['dashboard', 'devices', 'facilities', 'notice', 'history']) {
      await go(p)
      await page.waitForTimeout(65)
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)
      assert.equal(overflow, 0, p + ' overflow at ' + width)
    }
  }
  assert.deepEqual(err, [])
  console.log(
    'Passed: both periods, exports, drill-down, evidence, review, records, filters, search, theme, navigation, map modes, swipe and 45 responsive layouts.',
  )
} finally {
  await browser.close()
  server.kill()
  if (server.exitCode === null && !server.signalCode) await once(server, 'exit')
}
