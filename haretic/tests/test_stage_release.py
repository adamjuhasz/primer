"""Small in-memory release fixtures. No real images or binaries."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from haretic.linux import stage_release as stage
from haretic.tests.test_inspect_boot import fixture


class StageReleaseTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.boot = fixture()
        self.image, _, self.table, _ = stage.inspect_boot.sections(self.boot)
        (self.root / 'boot.img').write_bytes(self.boot)
        (self.root / 'dtbo.img').write_bytes(b'dtbo')
        self.modules = self.root / 'vendor/lib/modules'
        self.modules.mkdir(parents=True)
        names = sorted(Path(path).name for path in stage.check_modules.PATHS
                       if Path(path).name != 'r1-md-probe.ko')
        manifest = bytearray()
        for name in names:
            data = name.encode()
            (self.modules / name).write_bytes(data)
            manifest.extend(f'{hashlib.sha256(data).hexdigest()}  {name}\n'.encode())
        self.pin(stage.extract_release, BOOT=self.boot, DTBO=b'dtbo', TABLE=self.table)
        self.pin(stage, IMAGE=self.image, MODULE_LIST=manifest)

    def pin(self, module, **values):
        pins = patch.multiple(module, **{key: hashlib.sha256(data).hexdigest()
                                         for key, data in values.items()})
        pins.start()
        self.addCleanup(pins.stop)

    def collect(self):
        with stage.import_vendor.root(self.root) as source:
            return stage.collect(source)

    def test_wrong_pins(self):
        for module, name in ((stage.extract_release, 'BOOT'), (stage, 'IMAGE'),
                             (stage.extract_release, 'TABLE'), (stage.extract_release, 'DTBO')):
            with self.subTest(pin=name), patch.object(module, name, '0' * 64):
                with self.assertRaisesRegex(ValueError, 'SHA256 mismatch'):
                    self.collect()

    def test_invalid_kernel(self):
        version = stage.check_kernel.VERSION
        config = b'CONFIG_INIT_STACK_ALL_ZERO=y\n'
        for info in (('wrong', 'y', config), (version, 'n', config),
                     (version, 'absent', config), (version, 'y', b'CONFIG_INIT_STACK_NONE=y\n')):
            with self.subTest(info=info), patch.object(stage.inspect_boot, 'kernel_info', return_value=info):
                with self.assertRaisesRegex(ValueError, 'kernel mismatch'):
                    self.collect()
        with patch.object(stage.inspect_boot, 'kernel_info', return_value=(version, 'y', config)):
            with self.assertRaisesRegex(ValueError, 'embedded config'):
                self.collect()

    def test_module_set(self):
        with stage.import_vendor.root(self.root / 'vendor') as vendor:
            with patch.object(stage.check_modules, 'metadata', return_value='missing'):
                with self.assertRaisesRegex(ValueError, 'missing dependency'):
                    stage.modules(vendor)
            module = self.modules / 'crc8.ko'
            module.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'wrong release module set'):
                stage.modules(vendor)
            module.unlink()
            with self.assertRaises(FileNotFoundError):
                stage.modules(vendor)
            module.symlink_to(self.root / 'boot.img')
            with self.assertRaises(OSError):
                stage.modules(vendor)

    def test_bad_module_metadata(self):
        with stage.import_vendor.root(self.root / 'vendor') as vendor:
            with self.assertRaisesRegex(ValueError, 'ARM64'):
                stage.modules(vendor)

    def test_install_collision_rolls_back(self):
        base = 'device/rabbit/r1/prebuilt/'
        output = self.root / 'android'
        existing = output / base / 'dtbo.img'
        existing.parent.mkdir(parents=True)
        existing.write_bytes(b'existing')
        with stage.import_vendor.root(output) as destination:
            with self.assertRaises(FileExistsError):
                stage.import_vendor.install(destination, {
                    base + 'Image.gz': self.image,
                    base + 'dtbo.img': b'dtbo',
                })
        self.assertFalse((output / base / 'Image.gz').exists())
        self.assertEqual(existing.read_bytes(), b'existing')


if __name__ == '__main__':
    unittest.main()
