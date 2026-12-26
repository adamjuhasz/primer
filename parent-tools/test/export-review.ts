// Mock integration exercise. Decisions here are synthetic TEST data only.
import assert from 'node:assert/strict'
import { mkdtempSync, readFileSync, renameSync, rmSync } from 'node:fs'
import { once } from 'node:events'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { hash, verifyPack } from '../src/pack.ts'
import { mock } from '../src/provider.ts'
import { review } from '../src/review.ts'
import { decision, generate, pages, publish } from '../src/studio.ts'

const local = fileURLToPath(new URL('../../.local/', import.meta.url))
const root = mkdtempSync(join(local, 'review-test-'))
const dir = join(root, 'forest')
const output = join(local, 'reviewed-test.primer')
const actions = ['approve', 'reject', 'approve', 'approve']
try {
  await generate(root, 'forest', actions.length, mock('forest'), 'mock', 0, 0)
  const candidates = pages(dir)
  const { server, token } = review(dir)
  try {
    server.listen(0, '127.0.0.1')
    await once(server, 'listening')
    const address = server.address()
    assert.ok(address && typeof address !== 'string')
    const origin = 'http://127.0.0.1:' + address.port
    const options = { redirect: 'manual', signal: AbortSignal.timeout(10000) } as const
    const auth = await fetch(origin + '/start/' + token, options)
    assert.equal(auth.status, 303)
    const cookie = auth.headers.get('set-cookie')!.split(';')[0]
    for (const { digest, index } of candidates) {
      const url = origin + '/' + digest
      const image = await fetch(url, { ...options, headers: { cookie } })
      assert.equal(image.status, 200)
      assert.equal(hash(Buffer.from(await image.arrayBuffer())), digest)
      const action = actions[index]
      const response = await fetch(url, {
        ...options,
        method: 'POST',
        headers: { cookie, origin },
        body: new URLSearchParams({ action }),
      })
      assert.equal(response.status, 303)
      assert.equal(decision(dir, digest), action)
    }
  } finally {
    server.close()
  }
  const staged = join(root, 'export.primer')
  await publish(dir, staged)
  const data = readFileSync(staged)
  const manifest = await verifyPack(data)
  const approved = candidates.filter((p) => actions[p.index] === 'approve').map((p) => p.digest)
  assert.deepEqual(
    manifest.pages.map((p) => p.sha256),
    approved,
  )
  renameSync(staged, output)
  console.log(
    JSON.stringify(
      {
        fixture: 'mock TEST only',
        packId: manifest.packId,
        revision: manifest.revision,
        count: approved.length,
        approved,
        rejected: candidates[1].digest,
        sha256: hash(data),
        output,
      },
      null,
      2,
    ),
  )
} finally {
  rmSync(root, { recursive: true })
}
