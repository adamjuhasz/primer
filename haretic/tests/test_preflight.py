"""Exercise input checks with synthetic files, without an Android checkout."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from haretic import preflight


class PreflightTest(unittest.TestCase):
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
