import { mkdirSync, readFileSync, writeFileSync, renameSync, statSync } from 'node:fs'
import { randomUUID } from 'node:crypto'
import { join } from 'node:path'
import { archive, hash, manifest, members, verifyPack } from './pack.ts'
import { normalize } from './media.ts'
import { ProviderError, prompts, themes, type Theme, type Provider } from './provider.ts'

export function save(file: string, data: unknown) {
  const temp = file + '.' + randomUUID()
  writeFileSync(temp, JSON.stringify(data), { flag: 'wx', mode: 0o600, flush: true })
  renameSync(temp, file)
}
export function read(file: string, limit = 65536) {
  const stat = statSync(file)
  if (!stat.isFile() || stat.size > limit) throw Error('File size')
  return readFileSync(file)
}
export function collection(root: string, theme: string) {
  if (!Object.hasOwn(themes, theme)) throw Error('Theme')
  return join(root, theme)
}

export async function generate(
  root: string,
  theme: Theme,
  count: number,
  provider: Provider,
  model: string,
  budget: number,
  approvedPrice: number,
) {
  if (
    !Object.hasOwn(themes, theme) ||
    !Number.isInteger(count) ||
    count < 1 ||
    count > 10 ||
    !Number.isSafeInteger(budget) ||
    budget < 0
  )
    throw Error('Batch')
  const price = await provider.quote()
  if (
    !Number.isSafeInteger(price) ||
    price < 0 ||
    price !== approvedPrice ||
    price * count > budget
  )
    throw Error('Budget or changed price')
  const dir = collection(root, theme)
  mkdirSync(root, { recursive: true, mode: 0o700 })
  const stat = statSync(root)
  if (stat.uid !== process.getuid?.() || (stat.mode & 0o077) !== 0)
    throw Error('Private studio directory required')
  mkdirSync(dir, { mode: 0o700 }) // No retry or overwrite of a previous job.
  const ledger = join(dir, 'ledger.json')
  const entries: object[] = []
  const job = { model, theme, count, price, budget, id: randomUUID(), entries }
  const seen = new Set<string>()
  let reserved = 0
  for (const [i, prompt] of prompts(theme, count).entries()) {
    if (reserved + price > budget) throw Error('Budget exhausted')
    reserved += price
    entries.push({ status: 'uncertain', index: i })
    save(ledger, job)
    let result: Awaited<ReturnType<Provider['generate']>>
    try {
      result = await provider.generate(prompt, i)
    } catch (error) {
      if (error instanceof ProviderError && !error.uncertain) {
        entries[i] = { status: 'failed', index: i, error: error.message }
        save(ledger, job)
      }
      throw Error('Generation stopped. Check ledger before any new request.')
    }
    const { cost, usage, provider: route, requestId, media, mime } = result
    const item = { index: i, cost, usage, route, requestId, status: 'received' }
    entries[i] = item
    save(ledger, job)
    if (cost !== null) reserved += Math.max(0, Math.ceil(cost * 1_000_000) - price)
    const jpeg = await normalize(media, mime)
    const digest = hash(jpeg)
    if (seen.has(digest)) throw Error('Duplicate output')
    seen.add(digest)
    writeFileSync(join(dir, i + '.source'), media, { flag: 'wx', mode: 0o600 })
    writeFileSync(join(dir, i + '.jpg'), jpeg, { flag: 'wx', mode: 0o600 })
    entries[i] = { ...item, status: 'completed', digest }
    save(ledger, job)
  }
}

export function pages(dir: string) {
  const job = JSON.parse(read(join(dir, 'ledger.json')).toString())
  if (
    !Number.isInteger(job.count) ||
    job.count < 1 ||
    job.count > 10 ||
    job.entries.length !== job.count ||
    job.entries.some((entry: { status: string }) => entry.status !== 'completed')
  )
    throw Error('Incomplete job')
  return job.entries.map((entry: { digest: string }, index: number) => {
    const image = read(join(dir, index + '.jpg'), 524288)
    const digest = hash(image)
    if (digest !== entry.digest) throw Error('Asset changed')
    return { index, image, digest }
  }) as { index: number; image: Buffer; digest: string }[]
}

export async function publish(dir: string, out: string) {
  const selected = pages(dir).filter(({ digest }) => decision(dir, digest) === 'approve')
  if (!selected.length) throw Error('No approved images')
  const job = JSON.parse(read(join(dir, 'ledger.json')).toString())
  const images = selected.map((p) => p.image)
  const bytes = archive(members(images, manifest(images, job.id, job.theme)))
  await verifyPack(bytes)
  if (selected.some(({ digest }) => decision(dir, digest) !== 'approve'))
    throw Error('Approval changed')
  writeFileSync(out, bytes, { mode: 0o600, flag: 'wx', flush: true })
}

export function decision(dir: string, digest: string) {
  try {
    const doc = JSON.parse(read(join(dir, digest + '.decision')).toString())
    if (doc.digest === digest && ['approve', 'reject'].includes(doc.action)) return doc.action
    throw Error('Invalid decision')
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === 'ENOENT') return 'pending'
    throw error
  }
}
