// Optional integration with existing Puppeteer and Chrome on a development Mac.
// Run from the repository root. Only synthetic candidates in a fresh private profile.
import { createRequire } from 'node:module'
import { once } from 'node:events'
import { mkdirSync, mkdtempSync, rmSync } from 'node:fs'
import assert from 'node:assert/strict'
import { generate, collection, pages, decision } from '../src/studio.ts'
import { mock } from '../src/provider.ts'
import { review } from '../src/review.ts'

const puppeteer = createRequire(import.meta.url)('puppeteer')
mkdirSync('.local/evidence', { recursive: true })
const root = mkdtempSync('.local/browser-mock-')
let browser, server
try {
  await generate(root, 'forest', 4, mock('forest'), 'mock', 0, 0)
  const dir = collection(root, 'forest')
  const session = review(dir)
  server = session.server
  server.listen(0, '127.0.0.1')
  await once(server, 'listening')
  const origin = 'http://127.0.0.1:' + server.address().port
  browser = await puppeteer.launch({
    executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    headless: true,
    args: ['--disable-background-networking', '--no-first-run', '--disable-sync', '--disable-extensions'],
  })
  const page = await browser.newPage()
  await page.setRequestInterception(true)
  page.on('request', req => req.url().startsWith(origin + '/') ? req.continue() : req.abort())
  await page.setViewport({ width: 1220, height: 1020 })
  await page.goto(origin + '/start/' + session.token, { waitUntil: 'networkidle0' })
  const sizes = await page.$$eval('article img', imgs =>
    imgs.map(img => [img.naturalWidth, img.naturalHeight, img.clientWidth]))
  assert.deepEqual(sizes, Array(4).fill([480, 640, 480]))
  await page.screenshot({ path: '.local/evidence/studio.png' })
  for (const [i, action] of [[0, 'approve'], [1, 'reject']]) {
    await Promise.all([
      page.waitForNavigation({ waitUntil: 'networkidle0' }),
      page.click('article:nth-of-type(' + (i + 1) + ') button[value=' + action + ']'),
    ])
    assert.equal(decision(dir, pages(dir)[i].digest), action)
  }
  await page.goto(origin + '/preview', { waitUntil: 'networkidle0' })
  assert.equal(await page.$$eval('article img', imgs => imgs.length), 1)
  await page.screenshot({ path: '.local/evidence/preview.png' })
  await page.setViewport({ width: 360, height: 800, isMobile: true })
  await page.goto(origin + '/', { waitUntil: 'networkidle0' })
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth))
  console.log('PASS synthetic browser decisions, preview and narrow viewport')
} catch (err) {
  console.error(err.name, err.message.replace(/[a-f0-9]{64}/gi,'[redacted]'))
  process.exitCode = 1
} finally {
  await browser?.close()
  server?.close()
  rmSync(root, { recursive: true })
}
