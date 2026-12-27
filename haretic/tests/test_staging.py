from pathlib import Path
import tempfile
import unittest
from haretic.linux import stage_kernel


class StageTest(unittest.TestCase):
    def test_no_override_or_unknown_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            image = root / 'Image.gz'
            image.write_bytes(b'unknown')
            with self.assertRaisesRegex(ValueError, 'already exists'):
                stage_kernel.stage(root, image)
            dest = root / 'out'
            with self.assertRaisesRegex(ValueError, 'unrecognized Image'):
                stage_kernel.stage(root, dest)
            self.assertFalse(dest.exists())
            self.assertEqual(image.read_bytes(), b'unknown')

    def test_reject_unverified_soc(self):
        for data in (b'', b'CONFIG_BATTERY_MT6357_R1_SOC=y\n', b'CONFIG_BATTERY_MT6357_R1_SOC=n\n'):
            with self.assertRaises(ValueError):
                stage_kernel.health(data)
