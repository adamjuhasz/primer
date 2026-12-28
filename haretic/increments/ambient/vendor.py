"""Rebuild the pinned vendor EROFS for the supervised scalar meter only."""
import argparse
from dataclasses import replace
import os
from pathlib import Path
import shutil
import struct
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'erofs'))
from rebuild import check, digest, extract, inventory, pack

STOCK = '44d92a7e6d1dfc15565a863265b9066ab972439882073410262249ee8beadaeb'
YAML = 'c4775aeb701bdaf03546d26f19bd8cb089111b490e1bc00c21e02de1e7568032'
LIMIT = 189300736
MODULE = 'lib64/hw/camera.libcamera.so'
BACKEND = 'lib64/hw/libprimer_meter_backend.so'
LEGACY = 'lib/hw/camera.libcamera.so'
CONFIG = 'etc/libcamera/camera_hal.yaml'


def verify_module(data):
    check(data[:7] == b'\x7fELF\x02\x01\x01'
          and struct.unpack_from('<HHI', data, 16) == (3, 183, 1),
          'expected AArch64 ELF64 shared object')
    check(b'Primer Light Meter (scalar only)\0' in data
          and b'/vendor/lib64/hw/libprimer_meter_backend.so\0' in data,
          'missing scalar meter markers')
    # Check the actual dynamic symbol and SONAME, not incidental strings.
    offset = struct.unpack_from('<Q', data, 40)[0]
    size, count = struct.unpack_from('<HH', data, 58)
    check(size == 64 and 0 < count <= 4096 and offset + count * size <= len(data),
          'section table')
    sections = [struct.unpack_from('<IIQQQQIIQQ', data, offset + i * size)
                for i in range(count)]

    def section(kind, stride):
        header, = (s for s in sections if s[1] == kind)
        start, length, link = header[4:7]
        check(header[9] == stride and length % stride == 0 and start + length <= len(data)
              and link < count and sections[link][1] == 3, 'invalid dynamic section')
        base, total = sections[link][4:6]
        check(base + total <= len(data), 'invalid string table')
        strings = data[base:base+total]

        def name(index):
            end = strings.index(b'\0', index)
            return strings[index:end]

        return data[start:start+length], name

    symbols, name = section(11, 24)
    exports = [name(index) for index, info, other, shndx, value, length
               in struct.iter_unpack('<IBBHQQ', symbols)
               if info == 0x11 and other == 0 and 0 < shndx < count and length == 344]
    check(exports.count(b'HMI') == 1, 'missing exported camera_module_t HMI')
    dynamic, name = section(6, 16)
    sonames = [name(index) for tag, index in struct.iter_unpack('<QQ', dynamic) if tag == 14]
    check(sonames == [b'camera.primer.lightmeter.so'], 'incorrect module SONAME')


def build(source, output, module, sha256):
    check(os.geteuid() != 0 and not os.path.lexists(output), 'use unprivileged, fresh output')
    check(source.is_file() and not source.is_symlink() and source.stat().st_size == 190902272
          and digest(source).hex() == STOCK, 'expected pinned stage 3 vendor image')
    check(module.is_file() and not module.is_symlink() and 0 < module.stat().st_size <= 1 << 20,
          'invalid module')
    check(digest(module).hex() == sha256, 'module hash mismatch')
    verify_module(module.read_bytes())
    config = HERE / 'meter.yaml'
    check(digest(config).hex() == YAML, 'unexpected meter configuration')
    entries, epoch, fsid = inventory(source)
    check(BACKEND not in entries and all(p in entries for p in (MODULE, LEGACY, CONFIG)),
          'unexpected stock camera paths')
    with tempfile.TemporaryDirectory(dir='/tmp') as directory:
        tmp = Path(directory)
        files = extract(source, tmp / 'original', entries)
        check(all(p in files for p in (MODULE, LEGACY, CONFIG)), 'expected regular camera files')
        expected = {p: digest(f).hex() for p, f in files.items()}
        entries[BACKEND] = entries[MODULE]
        files[BACKEND] = files[MODULE]
        expected[BACKEND] = expected[MODULE]
        del entries[LEGACY], files[LEGACY], expected[LEGACY]
        for path, replacement, checksum in ((MODULE, module, sha256), (CONFIG, config, YAML)):
            check(expected[path] != checksum, 'unchanged ' + path)
            entries[path] = replace(entries[path], size=replacement.stat().st_size)
            files[path] = replacement
            expected[path] = checksum
            print('REPLACE', checksum, path)
        print('MOVE', expected[BACKEND], MODULE, 'to', BACKEND)
        print('REMOVE', LEGACY)
        image = tmp / 'vendor.erofs'
        pack(image, entries, files, epoch, fsid)
        check(0 < image.stat().st_size <= LIMIT, 'vendor EROFS exceeds size limit')
        actual, new_epoch, new_id = inventory(image)
        check((new_epoch, new_id) == (epoch, fsid), 'superblock time or UUID changed')
        check(actual.keys() == entries.keys(), 'tree changed')
        for path, entry in entries.items():
            check(actual[path] == entry, 'metadata changed ' + path)
        rebuilt = extract(image, tmp / 'check', actual)
        check(rebuilt.keys() == expected.keys(), 'regular files changed')
        for path, checksum in expected.items():
            check(digest(rebuilt[path]).hex() == checksum, 'content changed ' + path)
        checksum = digest(image)
        # Host bind mounts may be on a different device from /tmp.
        with image.open('rb') as src, output.open('xb') as dst:
            try:
                shutil.copyfileobj(src, dst)
                dst.flush()
                check(digest(output) == checksum, 'output copy mismatch')
            except BaseException:
                output.unlink()
                raise
        print('PASS_HOST', len(entries), 'entries,', len(files), 'files,',
              output.stat().st_size, 'bytes, SHA256', checksum.hex())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--module', type=Path, required=True)
    parser.add_argument('--sha256', required=True)
    args = parser.parse_args()
    build(args.source, args.output, args.module, args.sha256)
