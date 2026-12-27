"""Synthetic fixtures for the private vendor importer."""
from pathlib import Path
import os
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from haretic import preflight
from haretic.linux import import_vendor as importer


def arm_elf(companion=False):
    table = (b'\0/vendor/lib/r1-c2\0libr1_codec2_shim.so\0'
             b'_ZN7r1compt5FenceC1Ei\0_ZNK7r1compt5Fence13getSignalTimeEv\0'
             b'_ZN7r1compt5Fence4waitEi\0r1gbnew\0')
    dynamic = struct.pack('<10I', 5, 156, 10, len(table), 29, 1, 1, table.index(importer.SHIM), 0, 0)
    if companion:
        table = b'\0libmpvr.so\0libc.so\0'
        dynamic = struct.pack('<10I', 5, 156, 10, len(table), 14, 1, 1, table.index(b'libc.so'), 0, 0)
    header = struct.pack('<16sHHIIIIIHHHHHH', b'\x7fELF\x01\x01\x01', 3, 40, 1,
                         0, 52, 0, 0, 52, 32, 2, 0, 0, 0)
    size = 156 + len(table)
    return (header + struct.pack('<8I', 1, 0, 0, 0, size, size, 5, 4096)
            + struct.pack('<8I', 2, 116, 116, 0, 40, 40, 4, 4) + dynamic + table)


class VendorImport(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name).resolve() / 'vendor'
        self.android = self.source.parent / 'android'
        self.android.mkdir()
        for name in importer.FILES:
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(arm_elf(name == "lib/libmpvr.so") if name.endswith('.so') or name.startswith('bin/')
                             else b'fixture')

    def run_import(self):
        return importer.import_vendor(self.source, self.android)

    def test_companion_contract(self):
        with self.assertRaises(ValueError):
            importer.check_elf('lib/libmpvr.so', arm_elf())
        with self.assertRaises(ValueError):
            importer.check_elf('lib/libmpvr.so', arm_elf(True).replace(b'libc.so', b'liby.so'))
        with self.assertRaises(ValueError):
            importer.check_elf('lib/libbwc.so', arm_elf(True))

    def test_exact_copy(self):
        (self.source / 'extra.so').write_bytes(b'extra')
        result = self.run_import()
        expected = {name for name in preflight.REQUIRED_INPUTS
                    if name.startswith(('vendor/rabbit/r1-media/', 'vendor/rabbit/r1-consys/'))
                    or name.endswith('/aw87390_acf.bin')}
        self.assertEqual(set(result), expected)
        self.assertEqual({str(p.relative_to(self.android)) for p in self.android.rglob('*')
                          if p.is_file()}, expected)
        for source, dest in importer.FILES.items():
            self.assertEqual((self.source / source).read_bytes(), (self.android / dest).read_bytes())
        with self.assertRaises(FileExistsError):
            self.run_import()

    def test_invalid_inputs_leave_no_files(self):
        path = self.source / importer.AUDIO
        path.unlink()
        with self.assertRaises(FileNotFoundError):
            self.run_import()
        path.touch()
        with self.assertRaises(ValueError):
            self.run_import()
        path.unlink()
        os.mkfifo(path)
        with self.assertRaises(ValueError):
            self.run_import()
        self.assertFalse(list(self.android.iterdir()))

    def test_bounds(self):
        for key in ('MAX_TOTAL', 'MAX_FILE'):
            with patch.object(importer, key, 80), self.assertRaises(ValueError):
                self.run_import()
        self.assertFalse(list(self.android.iterdir()))

    def test_invalid_elf(self):
        path = self.source / 'lib/libbwc.so'
        for offset, value in [(4, 2), (5, 2), (18, 183), (28, 255), (68, 255)]:
            data = bytearray(arm_elf())
            data[offset] = value
            path.write_bytes(data)
            with self.assertRaises(ValueError):
                self.run_import()
        path.write_bytes(arm_elf()[:52])
        with self.assertRaises(ValueError):
            self.run_import()

    def test_reject_unpatched_media(self):
        name = 'lib/r1-c2/libcodec2_vndk.so'
        for marker in (b'/vendor/lib/r1-c2', b'libr1_codec2_shim.so', b'r1gbnew', b'7r1compt'):
            with self.subTest(marker=marker), self.assertRaises(ValueError):
                importer.check_elf(name, arm_elf().replace(marker, b'x' * len(marker)))
        with self.assertRaises(ValueError):
            importer.check_elf(name, arm_elf().replace(struct.pack('<II', 29, 1),
                                                       struct.pack('<II', 29, 999)))

    def test_symlinks_and_traversal(self):
        path = self.source / importer.AUDIO
        path.unlink()
        path.symlink_to(self.source / 'firmware/WMT_SOC.cfg')
        with self.assertRaises(OSError):
            self.run_import()
        path.unlink()
        path.write_bytes(b'fixture')
        (self.android / 'device').symlink_to(self.source)
        with self.assertRaises(OSError):
            self.run_import()
        self.assertFalse(any(p.is_file() for p in self.android.rglob('*')))
        with self.assertRaises(ValueError):
            importer.import_vendor(self.source / '..' / 'vendor', self.android)

    def test_existing_destination_rolls_back(self):
        path = self.android / importer.FILES[importer.AUDIO]
        path.parent.mkdir(parents=True)
        path.write_bytes(b'original')
        with self.assertRaises(FileExistsError):
            self.run_import()
        self.assertEqual(path.read_bytes(), b'original')
        self.assertEqual([p for p in self.android.rglob('*') if p.is_file()], [path])


if __name__ == '__main__':
    unittest.main()
