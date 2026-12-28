"""Exercise the connected-only launcher delta without the private build checkout."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from haretic.linux import launcher


def digest(data):
    return hashlib.sha256(data.encode()).hexdigest()


class LauncherTest(unittest.TestCase):
    def test_pinned_profile(self):
        baseline = {
            launcher.PRODUCT: 'PRODUCT_PACKAGES += com.android.adbd Shell\n',
            launcher.READER: 'overrides: ["Launcher3", "Launcher3QuickStep", "Trebuchet"],\n',
            launcher.LAUNCHER: '<intent-filter>HOME</intent-filter><intent-filter>OTHER</intent-filter>',
        }
        expected = {
            launcher.PRODUCT: 'PRODUCT_PACKAGES += com.android.adbd Shell Launcher3QuickStep LauncherR1\n',
            launcher.READER: 'overrides: ["Launcher3", "Trebuchet"],\n',
            launcher.LAUNCHER: '<intent-filter android:priority="-10">HOME</intent-filter>'
                               '<intent-filter>OTHER</intent-filter>',
        }
        hashes = {k: (digest(v), digest(expected[k])) for k, v in baseline.items()}
        self.assertEqual(hashes.keys(), launcher.FILES.keys())
        with tempfile.TemporaryDirectory() as tmp, patch.object(launcher, 'FILES', hashes), \
                patch.object(launcher.os, 'getuid', return_value=1001):
            root = Path(tmp).resolve() / 'android'
            (root.parent / 'integrated').touch()
            for name, data in baseline.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(data)
            launcher.stage(root, False)
            self.assertEqual({k: (root / k).read_text() for k in baseline}, baseline)
            (root / launcher.LAUNCHER).write_text('different manifest')
            with self.assertRaises(ValueError):
                launcher.stage(root, True)
            self.assertEqual((root / launcher.PRODUCT).read_text(), baseline[launcher.PRODUCT])
            (root / launcher.LAUNCHER).write_text(baseline[launcher.LAUNCHER])
            launcher.stage(root, True)
            launcher.stage(root, True)
            self.assertEqual({k: (root / k).read_text() for k in expected}, expected)
