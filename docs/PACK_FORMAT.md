# Offline TEST book format v1

This format feeds the [offline importer](IMPORT.md). The [connected reader](R1_BOOK.md#generation-and-storage) stores generated content separately.

The development fixtures use the public TEST key. Anyone with this repository can sign them. Keep that key out of release trust and use synthetic art only.

## Container

A `.primer` file is a single-disk ZIP32 archive limited to 60 MiB. Use STORE only, with identical compressed and uncompressed sizes. Use version 20 for both version fields, DOS date 0x21 and time zero. Flags, attributes, extra lengths, comments and disk numbers are zero. Each local header and central directory entry must agree on names, sizes and CRC-32. The directory records must point to contiguous local records in the same order. The end record must close the file exactly. No descriptors, ZIP64, directories, links, duplicate entries or extra bytes.

The ordered entries are `manifest.json` (at most 256 KiB), `manifest.sig` (8–72 bytes), then exactly 1–100 pages beginning with `pages/page-001.jpg`. Names are ASCII and sequential, ending at most at `pages/page-100.jpg`. Each page is at most 512 KiB.

## Signed manifest

Use the schema in [contracts](../contracts/manifest-v1.schema.json) and the exact wire order below. Encode compact UTF-8 restricted to printable ASCII. No BOM, trailing newline, repeated keys or whitespace outside strings. Escape only literal quotes and backslashes. Numbers are unsigned decimal integers without leading zeros. Use a lowercase hyphenated UUID, revision 1–2147483647 and a 1–80 character title without surrounding spaces. The example shows field order with illustrative values.

```json
{"schemaVersion":1,"packId":"09294dff-289c-4deb-b367-d97bac33da32","revision":1,"keyId":"test-v1","title":"The little rabbit and the moon","pages":[{"id":"page-001","path":"pages/page-001.jpg","sha256":"0000000000000000000000000000000000000000000000000000000000000000","bytes":12345,"width":480,"height":640,"mime":"image/jpeg"}]}
```

Sign the exact manifest bytes with ECDSA P-256 using SHA-256. The signature is a DER sequence of two minimally encoded positive integers. The only fixture key ID is `test-v1`, pinned to [TEST.der](../contracts/TEST.der), an X.509 SubjectPublicKeyInfo. The importer selects a trusted key by bounded ID before parsing the authenticated manifest. Verify every page against its signed size and lowercase SHA-256 digest.

Pages use baseline 8-bit JPEG, 480 × 640, 4:2:0, single scan. The marker order is SOI, DQT 0 and 1, SOF0, DHT DC0, AC0, DC1, AC1, SOS and EOI. No APP or comment segments. Require a complete decode. Both verifiers consume exactly 1,200 units of six Huffman-coded blocks each. The last byte must use one bits for any padding and the EOI marker must immediately follow. Node also uses Sharp with decoder warnings treated as errors.

## Test data

Run `make fixtures` to rebuild the synthetic pages and test vectors. The art is deterministic. ECDSA signatures and archive hashes can vary. The [one-page initial fixture](../fixtures/packs/initial.primer) and [100-page demo](../fixtures/packs/demo.primer) share revision 1 for independent tests. The [positive vector](../contracts/vectors/positive.primer) is revision 2. All 45 other vector archives must fail. Their names identify the fault. Use `npm --prefix tooling/fixtures test` to exercise the Node verifier against every vector.
