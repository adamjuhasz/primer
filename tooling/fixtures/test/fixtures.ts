import sharp from 'sharp'
import { writeFileSync } from 'node:fs'
import { art } from '../src/art.ts'
import { archive, members, manifest } from '../src/pack.ts'
const images: Buffer[] = []
for (let i = 0; i < 100; i++) {
  images.push(await sharp(art(i)).jpeg({ quality: 85 }).toBuffer())
}
const id = '09294dff-289c-4deb-b367-d97bac33da32'
const title = 'The little rabbit and the moon'
writeFileSync('../../fixtures/art/rabbit.jpg', images[0])
writeFileSync(
  '../../fixtures/packs/demo.primer',
  archive(members(images, manifest(images, id, title))),
)
const one = images.slice(0, 1)
writeFileSync('../../fixtures/packs/initial.primer', archive(members(one, manifest(one, id, title))))
writeFileSync(
  '../../contracts/vectors/positive.primer',
  archive(members(one, manifest(one, id, title, 2))),
)

import { zipSync } from 'fflate'
import { hash, signTest, verifyPack } from '../src/pack.ts'
const base = manifest(one, id, title, 2)
const good = members(one, base)
const path = base.pages[0].path
const bad: Record<string, Buffer> = {}
function signed(name: string, json: string, media = one[0]) {
  const bytes = Buffer.from(json)
  bad[name] = archive({
    ...good,
    'manifest.json': bytes,
    'manifest.sig': signTest(bytes),
    [path]: media,
  })
}
for (const [name, value] of Object.entries({
  version: { schemaVersion: 2 },
  key: { keyId: 'unknown' },
  revision: { revision: 0 },
  overflow: { revision: 2147483648 },
  uuid: { packId: 'invalid' },
  title: { title: ' ' },
  field: { extra: 1 },
  empty: { pages: [] },
  many: { pages: Array(101).fill(base.pages[0]) },
}))
  signed(name, JSON.stringify({ ...base, ...value }))
for (const [name, value] of Object.entries({
  width: { width: 481 },
  height: { height: 641 },
  mime: { mime: 'image/png' },
  size: { bytes: 0 },
  hash: { sha256: 'a'.repeat(64) },
  id: { id: 'page-002' },
  path: { path: '../a.jpg' },
  extra: { hidden: true },
  uppercase: { sha256: base.pages[0].sha256.toUpperCase() },
}))
  signed(name, JSON.stringify({ ...base, pages: [{ ...base.pages[0], ...value }] }))
signed('duplicate-key', JSON.stringify(base).replace('"revision":2', '"revision":2,"revision":2'))
signed(
  'duplicate-id',
  JSON.stringify({
    ...base,
    pages: [base.pages[0], { ...base.pages[0], path: 'pages/page-002.jpg' }],
  }),
)
signed('whitespace', JSON.stringify(base) + ' ')
for (const [name, media] of Object.entries({
  oversized: Buffer.alloc(524289),
  invalid: Buffer.from('not a JPEG'),
  jpeg: one[0].subarray(0, 100),
  entropy: Buffer.concat([one[0].subarray(0, 1024), Buffer.from('ffd9', 'hex')]),
  exif: await sharp(one[0]).withMetadata().jpeg().toBuffer(),
  dimensions: await sharp(one[0]).resize(20, 20).jpeg().toBuffer(),
  progressive: await sharp(one[0]).jpeg({ progressive: true }).toBuffer(),
}))
  signed(
    name,
    JSON.stringify({
      ...base,
      pages: [{ ...base.pages[0], bytes: media.length, sha256: hash(media) }],
    }),
    media,
  )
const padding = Buffer.from(one[0])
padding[padding.length - 3] &= 0xfe
const extra = Buffer.concat([one[0].subarray(0, -2), Buffer.from([0]), one[0].subarray(-2)])
for (const [name, media] of Object.entries({ padding, extra })) {
  bad['scan-' + name] = archive(members([media], manifest([media], id, title, 2)))
}
const positive = archive(good)
bad.truncated = positive.subarray(0, -2)
bad.trailing = Buffer.concat([positive, Buffer.alloc(1)])
bad.signature = archive({ ...good, 'manifest.sig': Buffer.alloc(70) })
bad.tampered = archive({
  ...good,
  'manifest.json': Buffer.from(JSON.stringify({ ...base, revision: 3 })),
})
bad.changed = archive({ ...good, [path]: images[1] })
bad.missing = archive({
  'manifest.json': good['manifest.json'],
  'manifest.sig': good['manifest.sig'],
})
bad.unsigned = archive({ ...good, 'pages/page-002.jpg': images[1] })
bad.traversal = archive({ ...good, '../x.jpg': images[1] })
bad.absolute = archive({ ...good, '/x.jpg': images[1] })
bad.backslash = archive({ ...good, 'pages\\x.jpg': images[1] })
bad.duplicate = archive({ ...good, 'pages/page-002.jpg': images[1] })
bad.duplicate.write('pages/page-001.jpg', bad.duplicate.indexOf('pages/page-002.jpg'))
bad.duplicate.write('pages/page-001.jpg', bad.duplicate.lastIndexOf('pages/page-002.jpg'))
bad.bomb = Buffer.from(zipSync({ ...good, [path]: Buffer.alloc(1_000_000) }))
bad.crc = Buffer.from(positive)
bad.crc[14] ^= 1
bad.symlink = Buffer.from(positive)
bad.symlink.writeUInt32LE(0xa1ff0000, bad.symlink.indexOf('PK\x01\x02') + 38)
bad.oversizedManifest = archive({ ...good, 'manifest.json': Buffer.alloc(262145) })
await verifyPack(positive)
for (const [name, bytes] of Object.entries(bad)) {
  writeFileSync('../../contracts/vectors/' + name + '.primer', bytes)
}
console.log(Object.keys(bad).length, 'negative fixtures')
