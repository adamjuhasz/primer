import { createHash, sign, createPublicKey, verify } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { zipSync } from 'fflate'
import { Ajv } from 'ajv'
import { checkJpeg } from './media.ts'

export const hash = (data: Buffer) => createHash('sha256').update(data).digest('hex')
export const manifest = (images: Buffer[], packId: string, title: string, revision = 1) => ({
  schemaVersion: 1,
  packId,
  revision,
  keyId: 'test-v1',
  title,
  pages: images.map((image, index) => {
    const id = 'page-' + String(index + 1).padStart(3, '0')
    return {
      id,
      path: 'pages/' + id + '.jpg',
      sha256: hash(image),
      bytes: image.length,
      width: 480,
      height: 640,
      mime: 'image/jpeg',
    }
  }),
})
export function archive(entries: Record<string, Buffer>) {
  return Buffer.from(zipSync(entries, { level: 0, mtime: new Date(1980, 0, 1) }))
}
export function signTest(bytes: Buffer) {
  return sign(
    'sha256',
    bytes,
    readFileSync(new URL('../test/TEST-private.fixture', import.meta.url)),
  )
}
export function members(images: Buffer[], metadata: ReturnType<typeof manifest>) {
  const bytes = Buffer.from(JSON.stringify(metadata))
  return {
    'manifest.json': bytes,
    'manifest.sig': signTest(bytes),
    ...Object.fromEntries(metadata.pages.map((page, i) => [page.path, images[i]])),
  }
}

const schema = JSON.parse(
  readFileSync(new URL('../../../contracts/manifest-v1.schema.json', import.meta.url), 'utf8'),
)
const valid = new Ajv().compile<ReturnType<typeof manifest>>(schema)
const key = createPublicKey({
  format: 'der',
  type: 'spki',
  key: readFileSync(new URL('../../../contracts/TEST.der', import.meta.url)),
})

// Bound local records before any decoding. Rebuilding with fflate checks the
// central directory, CRCs, header fields and exact end of archive together.
function localEntries(data: Buffer) {
  if (data.length > 60 * 1024 * 1024) throw Error('Archive size')
  const entries: Record<string, Buffer> = Object.create(null)
  let offset = 0
  while (data.readUInt32LE(offset) === 0x04034b50) {
    const count = Object.keys(entries).length
    const size = data.readUInt32LE(offset + 18)
    const n = data.readUInt16LE(offset + 26)
    const start = offset + 30 + n
    if (
      count >= 102 ||
      n > 32 ||
      size < 1 ||
      size > (count === 0 ? 262144 : count === 1 ? 72 : 524288) ||
      start + size > data.length ||
      data.readUInt16LE(offset + 8) !== 0
    )
      throw Error('Archive bounds')
    const name = data.toString('latin1', offset + 30, start)
    const expected =
      count === 0
        ? 'manifest.json'
        : count === 1
          ? 'manifest.sig'
          : 'pages/page-' + String(count - 1).padStart(3, '0') + '.jpg'
    if (name !== expected) throw Error('Member name')
    entries[name] = data.subarray(start, start + size)
    offset = start + size
  }
  if (!archive(entries).equals(data)) throw Error('ZIP integrity')
  return entries
}

export async function verifyPack(data: Buffer) {
  const entries = localEntries(data)
  const bytes = entries['manifest.json']
  const sig = entries['manifest.sig']
  if (!bytes || !sig || !verify('sha256', bytes, key, sig)) throw Error('Signature')
  const metadata: unknown = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes))
  if (!valid(metadata)) throw Error('Manifest')
  const images = metadata.pages.map((p) => entries[p.path])
  if (images.some((i) => !i) || Object.keys(entries).length !== images.length + 2)
    throw Error('Members')
  // Byte equality also rejects duplicate JSON keys, escape aliases and field reordering.
  const expected = manifest(images, metadata.packId, metadata.title, metadata.revision)
  if (!Buffer.from(JSON.stringify(expected)).equals(bytes)) throw Error('Manifest binding')
  for (const image of images) await checkJpeg(image)
  return metadata
}
