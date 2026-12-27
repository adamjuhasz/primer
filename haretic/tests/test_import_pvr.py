"""Exercise the PowerVR import without proprietary or firmware inputs."""
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

from haretic.linux import import_pvr as pvr


def arm64_elf():
    header = struct.pack('<16sHHIQQQIHHHHHH', b'\x7fELF\x02\x01\x01', 3, 183, 1,
                         0, 64, 0, 0, 64, 56, 1, 0, 0, 0)
    return header + struct.pack('<II6Q', 1, 5, 0, 0, 0, 120, 120, 4096)


INIT = b"""service vendor.gralloc-4-0 /vendor/bin/hw/android.hardware.graphics.allocator@4.0-service-mediatek
    interface android.hardware.graphics.allocator@4.0::IAllocator default
    class hal animation
    interface android.hardware.graphics.allocator@4.0::IAllocator default
    user system
    group graphics drmrpc
    capabilities SYS_NICE
    onrestart restart surfaceflinger
"""


class PvrImport(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.source = root / 'vendor'
        self.android = root / 'android'
        self.android.mkdir()
        self.output = self.android / pvr.DEST
        for name in pvr.FILES:
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'fixture' if name.startswith('firmware/') else arm64_elf())
        (self.source / pvr.INIT).write_bytes(INIT)
        (self.source / 'build.prop').write_text('ro.hardware.egl=mtk\nro.hardware.vulkan=mt6765\n')
        self.manifest = self.source / 'etc/vintf/manifest.xml'
        self.manifest.parent.mkdir()
        self.manifest.write_bytes(pvr.MANIFEST.replace(
            b'</manifest>', b'<hal><name>unrelated</name></hal></manifest>'))

    def run_import(self):
        return pvr.import_pvr(self.source, self.android)

    def test_product_and_board(self):
        (self.source / 'lib64/unrelated.so').write_bytes(b'extra')
        result = self.run_import()
        self.assertEqual(len(result), len(pvr.FILES) + 3)
        product = (self.output / 'r1-pvr.mk').read_text()
        for name in pvr.FILES:
            self.assertEqual((self.output / 'proprietary' / name).read_bytes(),
                             (self.source / name).read_bytes())
            self.assertIn(f':$(TARGET_COPY_OUT_VENDOR)/{name}\n', product)
        self.assertNotIn('unrelated', product)
        self.assertNotIn('/libladder.so', product)
        self.assertIn('PRODUCT_PACKAGES += libladder:64', product)
        self.assertNotIn('/lib/', product)
        self.assertIn('ro.hardware.egl=mtk', product)
        self.assertIn('ro.hardware.vulkan=mt6765', product)
        self.assertIn('android.hardware.graphics.allocator@4.0.vendor:64', product)
        self.assertIn('manifest-pvr.xml', (self.output / 'BoardConfigPvr.mk').read_text())
        manifest = ET.parse(self.output / 'manifest-pvr.xml').getroot()
        self.assertEqual(manifest.get('target-level'), '7')
        self.assertEqual(len(manifest.findall('hal')), 2)
        self.assertEqual(manifest.find('hal[2]/transport').get('arch'), '32+64')
        with self.assertRaises(FileExistsError):
            self.run_import()

    def test_invalid_metadata(self):
        for name, data in [
            ('build.prop', b'ro.hardware.egl=other'),
            ('etc/vintf/manifest.xml', pvr.MANIFEST.replace(b'32+64', b'64')),
            (pvr.INIT, INIT + b'\n    onrestart start adbd\n'),
        ]:
            path = self.source / name
            original = path.read_bytes()
            path.write_bytes(data)
            with self.assertRaises(ValueError):
                self.run_import()
            path.write_bytes(original)
        self.assertFalse(self.output.exists())

    def test_wrong_elf_and_missing_files(self):
        path = self.source / 'lib64/hw/gralloc.rogue.so'
        for offset in (4, 5, 18, 32, 54, 96):
            data = bytearray(arm64_elf())
            data[offset] = 255
            path.write_bytes(data)
            with self.assertRaises(ValueError):
                self.run_import()
        path.unlink()
        with self.assertRaises(FileNotFoundError):
            self.run_import()
        self.assertFalse(self.output.exists())

    def test_symlinks_and_size_limit(self):
        with patch.object(pvr.vendor, 'MAX_TOTAL', 100), self.assertRaises(ValueError):
            self.run_import()
        path = self.source / 'firmware/rgx.fw'
        path.unlink()
        path.symlink_to('rgx.sh')
        with self.assertRaises(OSError):
            self.run_import()
        self.assertFalse(self.output.exists())

    def test_rollback_on_collision(self):
        path = self.output / 'proprietary/firmware/rgx.sh'
        path.parent.mkdir(parents=True)
        path.write_bytes(b'original')
        with self.assertRaises(FileExistsError):
            self.run_import()
        self.assertEqual(path.read_bytes(), b'original')
        self.assertEqual([p for p in self.output.rglob('*') if p.is_file()], [path])


if __name__ == '__main__':
    unittest.main()
