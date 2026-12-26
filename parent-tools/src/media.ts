import sharp from 'sharp'

export async function normalize(source: Buffer, mime: string) {
  if (!source.length || source.length > 8 * 1024 * 1024) throw Error('Source size')
  const image = sharp(source, { limitInputPixels: 12_000_000, failOn: 'warning' })
  const metadata = await image.metadata()
  if (
    !['jpeg', 'png', 'webp'].includes(metadata.format) ||
    mime !== 'image/' + metadata.format ||
    (metadata.pages ?? 1) !== 1 ||
    metadata.width > 6000 ||
    metadata.height > 6000
  )
    throw Error('Source format')
  const jpeg = await image
    .rotate()
    .resize(480, 640, { fit: 'cover', position: 'centre' })
    .flatten({ background: '#fff5d6' })
    .toColourspace('srgb')
    .jpeg({ quality: 85, chromaSubsampling: '4:2:0', progressive: false })
    .toBuffer()
  await checkJpeg(jpeg)
  return jpeg
}

export async function checkJpeg(data: Buffer) {
  if (
    data.length > 524288 ||
    data.readUInt16BE(0) !== 0xffd8 ||
    data.readUInt16BE(data.length - 2) !== 0xffd9
  )
    throw Error('JPEG bounds')
  let offset = 2
  const tables: Huffman[] = []
  const markers = [0xdb, 0xdb, 0xc0, 0xc4, 0xc4, 0xc4, 0xc4, 0xda]
  for (const [index, marker] of markers.entries()) {
    if (data.readUInt16BE(offset) !== 0xff00 + marker) throw Error('JPEG marker')
    const length = data.readUInt16BE(offset + 2)
    if (length < 2 || offset + 2 + length >= data.length - 2) throw Error('JPEG segment')
    if (
      marker === 0xc0 &&
      data.subarray(offset + 2, offset + 2 + length).toString('hex') !==
        '001108028001e003012200021101031101'
    )
      throw Error('JPEG frame')
    const segment = data.subarray(offset + 4, offset + 2 + length)
    if (
      marker === 0xdb &&
      (length !== 67 || segment[0] !== index || segment.subarray(1).includes(0))
    )
      throw Error('JPEG quantization')
    if (marker === 0xc4) {
      const table = [0, 16, 1, 17][index - 3]
      if (segment[0] !== table || length < 20 || length > 275) throw Error('JPEG table')
      let available = 1
      let total = 0
      for (const count of segment.subarray(1, 17)) {
        available = available * 2 - count
        total += count
        if (available <= 0) throw Error('JPEG codes')
      }
      const symbols = segment.subarray(17)
      if (
        total !== symbols.length ||
        new Set(symbols).size !== total ||
        symbols.some((s) =>
          table < 16 ? s > 11 : s !== 0 && s !== 240 && (s % 16 === 0 || s % 16 > 10),
        )
      )
        throw Error('JPEG symbols')
      tables.push({ counts: segment.subarray(1, 17), symbols })
    }
    if (marker === 0xda && segment.toString('hex') !== '03010002110311003f00')
      throw Error('JPEG scan header')
    offset += 2 + length
  }
  checkScan(data, offset, tables)
  const raw = await sharp(data, { limitInputPixels: 307200, failOn: 'warning' }).raw().toBuffer()
  if (raw.length !== 921600) throw Error('JPEG decode')
}

type Huffman = { counts: Buffer; symbols: Buffer }

// Mirror the Kotlin reader. A tolerant pixel decoder can hide incomplete
// blocks, extra scan bytes and incorrect padding.
function checkScan(data: Buffer, offset: number, tables: Huffman[]) {
  const end = data.length - 2
  let current = 0
  let remaining = 0
  function bit() {
    if (!remaining) {
      if (offset >= end) throw Error('Truncated JPEG scan')
      current = data[offset++]
      if (current === 255 && (offset >= end || data[offset++] !== 0))
        throw Error('JPEG byte stuffing')
      remaining = 8
    }
    return (current >> --remaining) & 1
  }

  function symbol(table: Huffman) {
    let code = 0
    let index = 0
    for (const count of table.counts) {
      code = code * 2 + bit()
      if (code < count) return table.symbols[index + code]
      code -= count
      index += count
    }
    throw Error('JPEG code')
  }

  function skip(length: number) {
    for (let i = 0; i < length; i++) bit()
  }
  function block(dc: Huffman, ac: Huffman) {
    skip(symbol(dc))
    let coefficient = 1
    while (coefficient < 64) {
      const code = symbol(ac)
      if (code === 0) return
      coefficient += (code >> 4) + 1
      if (coefficient > 64) throw Error('JPEG coefficient')
      skip(code & 15)
    }
  }

  // Each 16×16 unit has four luma and two chroma blocks in 4:2:0.
  for (let unit = 0; unit < (480 / 16) * (640 / 16); unit++) {
    for (let i = 0; i < 4; i++) block(tables[0], tables[1])
    for (let i = 0; i < 2; i++) block(tables[2], tables[3])
  }
  while (remaining > 0) {
    if (!bit()) throw Error('JPEG scan padding')
  }
  if (offset !== end) throw Error('Extra JPEG scan bytes')
}
