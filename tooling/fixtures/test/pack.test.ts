import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { verifyPack } from '../src/pack.ts'

test('Cross-language TEST vectors', async (t) => {
  const dir = '../../contracts/vectors'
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
  assert.equal((await verifyPack(readFileSync('../../fixtures/packs/demo.primer'))).pages.length, 100)
})
