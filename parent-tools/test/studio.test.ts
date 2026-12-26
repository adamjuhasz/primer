import { test } from 'node:test'
import assert from 'node:assert/strict'
import { mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import sharp from 'sharp'
import { verifyPack } from '../src/pack.ts'
import { normalize } from '../src/media.ts'
import { mock, openRouter } from '../src/provider.ts'
import { generate, pages, publish } from '../src/studio.ts'
import { review } from '../src/review.ts'

test('Cross-language TEST vectors', async (t) => {
  const dir = '../contracts/vectors'
  const files = readdirSync(dir).filter((f) => f.endsWith('.primer'))
  assert.ok(files.length >= 26)
  assert.ok(files.includes('scan-padding.primer') && files.includes('scan-extra.primer'))
  for (const f of files)
    await t.test(f, async () => {
      const result = verifyPack(readFileSync(join(dir, f)))
      if (f === 'positive.primer') assert.equal((await result).pages.length, 1)
      else if (f === 'scan-padding.primer') await assert.rejects(result, /JPEG scan padding/)
      else if (f === 'scan-extra.primer') await assert.rejects(result, /Extra JPEG scan bytes/)
      else await assert.rejects(result)
    })
  assert.equal((await verifyPack(readFileSync('../fixtures/packs/demo.primer'))).pages.length, 100)
})

test('Orientation, bounds, normalization and metadata stripping', async () => {
  const source = await sharp({
    create: { width: 640, height: 480, channels: 3, background: 'red' },
  })
    .withMetadata({ orientation: 6 })
    .jpeg()
    .toBuffer()
  const meta = await sharp(await normalize(source, 'image/jpeg')).metadata()
  assert.equal(meta.width, 480)
  assert.equal(meta.height, 640)
  assert.equal(meta.exif, undefined)
  await assert.rejects(normalize(source, 'image/png'))
  await assert.rejects(normalize(Buffer.alloc(8 * 1024 * 1024 + 1), 'image/jpeg'))
  await assert.rejects(normalize(source.subarray(0, 128), 'image/jpeg'))
})

test('Mock review, CSRF, individual decisions, publish and tampering', async (t) => {
  const root = mkdtempSync(join(tmpdir(), 'primer-'))
  t.after(() => rmSync(root, { recursive: true }))
  await generate(root, 'forest', 4, mock('forest'), 'mock', 0, 0)
  const dir = join(root, 'forest')
  const out = join(root, 'out.primer')
  await assert.rejects(publish(dir, out))
  const { server, token } = review(dir)
  t.after(() => server.close())
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve))
  const origin = 'http://127.0.0.1:' + (server.address() as { port: number }).port
  assert.equal((await fetch(origin)).status, 403)
  const auth = await fetch(origin + '/start/' + token, { redirect: 'manual' })
  const cookie = auth.headers.get('set-cookie')!.split(';')[0]
  assert.equal(auth.headers.get('referrer-policy'), 'no-referrer')
  const page = await fetch(origin, { headers: { cookie } })
  assert.equal(page.headers.get('referrer-policy'), 'same-origin')
  const list = pages(dir)
  const vote = (i: number, action: string, site = origin) =>
    fetch(origin + '/' + list[i].digest, {
      method: 'POST',
      redirect: 'manual',
      headers: { cookie, origin: site },
      body: new URLSearchParams({ action }),
    })
  assert.equal((await vote(0, 'approve', 'https://example.org')).status, 403)
  assert.equal((await vote(0, 'approve', 'null')).status, 403)
  assert.equal((await vote(1, 'reject')).status, 303)
  assert.equal((await vote(2, 'approve')).status, 303)
  assert.equal((await vote(0, 'approve')).status, 303)
  const preview = await (await fetch(origin + '/preview', { headers: { cookie } })).text()
  assert.ok(preview.includes('The end'))
  assert.ok(!preview.includes(list[1].digest))
  await publish(dir, out)
  const metadata = await verifyPack(readFileSync(out))
  assert.deepEqual(
    metadata.pages.map((p) => p.sha256),
    [list[0].digest, list[2].digest],
  )
  writeFileSync(join(dir, '0.jpg'), list[1].image)
  await assert.rejects(publish(dir, out + '2'))
})

test('Provider safety and budget with injected transport', async (t) => {
  const root = mkdtempSync(join(tmpdir(), 'primer-'))
  t.after(() => rmSync(root, { recursive: true }))
  const old = process.env.OPENROUTER_API_KEY
  process.env.OPENROUTER_API_KEY = 'test-only'
  t.after(() => {
    if (old === undefined) delete process.env.OPENROUTER_API_KEY
    else process.env.OPENROUTER_API_KEY = old
  })
  const result = Buffer.from(readFileSync('../fixtures/art/rabbit.jpg')).toString('base64')
  const success = () =>
    Response.json({ data: [{ b64_json: result, media_type: 'image/jpeg' }], usage: { cost: 0.01 } })
  for (const [name, reply] of Object.entries({
    unauthorized: () => new Response(null, { status: 401 }),
    limited: () => new Response(null, { status: 429 }),
    server: () => new Response(null, { status: 500 }),
    timeout: () => {
      throw new DOMException('Timeout', 'TimeoutError')
    },
    malformed: () => Response.json({ data: [] }),
    oversized: () => Response.json({ data: [{ b64_json: 'a'.repeat(11_200_000) }] }),
    remote: () => Response.json({ data: [{ url: 'http://127.0.0.1/' }] }),
    duplicate: success,
    budget: success,
    unknown: success,
    changed: success,
    overrun: () => Response.json({ data: [{ b64_json: result }], usage: { cost: 0.03 } }),
  }))
    await t.test(name, async () => {
      let calls = 0
      const provider = openRouter('mock/image', 'mock', async (url, init) => {
        if (String(url).endsWith('/models')) return Response.json({ data: [{ id: 'mock/image' }] })
        if (String(url).endsWith('/endpoints'))
          return Response.json({
            endpoints: [
              {
                provider_tag: 'mock',
                pricing: [
                  {
                    billable: 'output_image',
                    unit: 'image',
                    cost_usd: name === 'unknown' ? null : 0.01,
                  },
                ],
              },
            ],
          })
        assert.equal(init?.method, 'POST')
        calls++
        return reply()
      })
      const target = join(root, name)
      const run = () =>
        generate(
          target,
          'forest',
          2,
          provider,
          'mock/image',
          name === 'budget' ? 1 : 20000,
          name === 'changed' ? 1 : 10000,
        )
      await assert.rejects(run())
      await assert.rejects(run())
      assert.equal(
        calls,
        ['budget', 'unknown', 'changed'].includes(name) ? 0 : name === 'duplicate' ? 2 : 1,
      )
      if (name === 'timeout')
        assert.equal(
          JSON.parse(readFileSync(join(target, 'forest', 'ledger.json'), 'utf8')).entries[0].status,
          'uncertain',
        )
    })
})
