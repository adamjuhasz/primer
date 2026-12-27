import hashlib
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from haretic.linux import extract_release as release
from haretic.tests.test_inspect_boot import fixture


def digest(data):
    return hashlib.sha256(data).digest()


def super_image(kind=0, address=64, count=1, name=b'vendor_a'):
    geometry = bytearray(struct.pack('<II32sIII', 0x616c4467, 52, bytes(32), 4096, 2, 4096))
    geometry[8:40] = digest(geometry)
    tables = (struct.pack('<36sIIII', name, 1, 0, count, 0)
              + struct.pack('<QIQI', 8, kind, address, 0)
              + struct.pack('<36sIQ', b'default', 0, 0)
              + struct.pack('<QIIQ36sI', 64, 4096, 0, 36864, b'super', 0))
    header = bytearray(struct.pack('<IHHI32sI32s', 0x414c5030, 10, 2, 256,
                                   bytes(32), len(tables), digest(tables)))
    for offset, stride in ((0, 52), (52, 24), (76, 48), (124, 64)):
        header.extend(struct.pack('<III', offset, 1, stride))
    header.extend(bytes(128))
    header[12:44] = digest(header)
    data = bytearray(36864)
    for offset in (4096, 8192):
        data[offset:offset + 52] = geometry
    for offset in (12288, 20480):
        data[offset:offset + 256 + len(tables)] = header + tables
    data[32768:] = b'v' * 4096
    return data


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.output = self.root / 'verified'
        self.super = self.root / 'super.raw'
        self.super.write_bytes(super_image())
        boot = fixture()
        (self.root / 'boot.img').write_bytes(boot)
        (self.root / 'dtbo.img').write_bytes(b'dtbo')
        self.table = release.sections(boot)[2]
        pins = patch.multiple(release, BOOT=digest(boot).hex(), DTBO=digest(b'dtbo').hex(),
                              TABLE=digest(self.table).hex(), VENDOR=digest(b'v' * 4096).hex())
        pins.start()
        self.addCleanup(pins.stop)

    def test_extract(self):
        release.extract(self.root, self.output)
        self.assertEqual((self.output / 'table.dtb').read_bytes(), self.table)
        self.assertEqual((self.output / 'vendor.img').read_bytes(), b'v' * 4096)
        with self.assertRaises(FileExistsError):
            release.extract(self.root, self.output)

    def test_bad_hash(self):
        for key in ('BOOT', 'DTBO', 'VENDOR', 'TABLE'):
            with self.subTest(key=key), patch.object(release, key, '0' * 64):
                with self.assertRaisesRegex(ValueError, 'SHA256 mismatch'):
                    release.extract(self.root, self.output)
                self.assertFalse(self.output.exists())

    def test_reject_metadata(self):
        for kwargs in ({'kind': 1}, {'address': 1}, {'address': 72}, {'count': 2}, {'name': b'vendor_b'}):
            with self.subTest(kwargs=kwargs):
                self.super.write_bytes(super_image(**kwargs))
                with self.assertRaises(ValueError):
                    release.extract(self.root, self.output)
        for offset in (4104, 8192, 12300, 12544, 20480):
            raw = super_image()
            raw[offset] ^= 1
            self.super.write_bytes(raw)
            with self.assertRaises(ValueError):
                release.extract(self.root, self.output)
        self.assertFalse(self.output.exists())


if __name__ == '__main__':
    unittest.main()
