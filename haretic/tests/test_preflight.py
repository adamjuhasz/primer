"""Exercise input checks with synthetic files, without an Android checkout."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from haretic import preflight


class PreflightTest(unittest.TestCase):
    def test_private_input_pins(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            inventory = root/'hashes'
            files = [root/f'vendor/rabbit/test/{n}' for n in range(113)]
            files[0].parent.mkdir(parents=True)
            for f in files:
                f.write_bytes(b'content')
            digest = hashlib.sha256(b'content').hexdigest()
            entries = [f'{digest}  {f.relative_to(root)}\n' for f in files]
            inventory.write_text(''.join(entries))
            self.assertEqual(list(preflight.inspect_release(root, inventory)), [])
            files[0].write_bytes(b'changed')
            files[1].unlink()
            files[1].symlink_to(files[2])
            self.assertEqual(list(preflight.inspect_release(root, inventory)), [
                'Unexpected release input vendor/rabbit/test/0',
                'Invalid release input vendor/rabbit/test/1',
            ])
            inventory.write_text(entries[2]*2)
            self.assertEqual(list(preflight.inspect_release(root, inventory)),
                             ['Invalid release input inventory'])
            inventory.write_text('')
            self.assertEqual(list(preflight.inspect_release(root, inventory)),
                             ['Incomplete release input inventory'])

    def test_required_inputs(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for name in preflight.REQUIRED_INPUTS:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b'fixture')
            source = root / 'hardware/mediatek/Android.bp'
            source.parent.mkdir(parents=True)
            self.assertEqual(len(list(preflight.inspect_inputs(root))), 1)
            source.write_bytes(b'fixture')
            self.assertEqual(list(preflight.inspect_inputs(root)), [])

            for name in (
                'device/rabbit/r1/prebuilt/crc8.ko',
                'device/rabbit/r1/prebuilt/wlan_drv_gen4m.ko',
                'device/rabbit/r1/prebuilt/btmtk_wmt.ko',
                'device/rabbit/r1/prebuilt/snd-soc-aw88395-lib.ko',
                'device/rabbit/r1/prebuilt/firmware/aw87390_acf.bin',
                'vendor/rabbit/r1-consys/proprietary/firmware/WMT_SOC.cfg',
                'vendor/rabbit/r1-media/proprietary/lib/r1-c2/libcodec2_vndk.so',
                'prebuilts/vndk/v31/arm/arch-arm-armv7-a-neon/shared/vndk-core/libstagefright_foundation.so',
                'device/rabbit/r1/camera/hi846.yaml',
            ):
                with self.subTest(path=name):
                    path = root / name
                    path.unlink()
                    self.assertEqual(list(preflight.inspect_inputs(root)), [f'Missing device input {name}'])
                    path.touch()
                    self.assertEqual(list(preflight.inspect_inputs(root)), [f'Missing device input {name}'])
                    path.write_bytes(b'fixture')


if __name__ == '__main__':
    unittest.main()
