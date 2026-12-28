"""HOST tests. D8 generates the small independent Java fixtures locally."""
from pathlib import Path
import subprocess
import tempfile
import unittest
import zipfile

from . import compare


class CompareTest(unittest.TestCase):
    def test_scope(self):
        pwm = compare.PREFIX + "policy/PhoneWindowManager"
        delta = {pwm + ";->press()V", pwm + "$1;"}
        self.assertEqual(compare.scope("button", delta), ([], []))
        self.assertTrue(compare.scope("baseline", delta)[0])
        self.assertTrue(compare.scope("button", delta | {pwm + "Extra;"})[0])
        self.assertTrue(compare.scope("watchdog", {compare.PREFIX + "wm/PrimerWatchdog;"})[1])
        self.assertTrue(compare.scope("button", set())[1])

    def test_resource_reassignment(self):
        old = {"0x01020060": "id/ALT", "0x01010000": "attr/theme PUBLIC"}
        new = dict(old, **{"0x01020060": "id/CAPS_LOCK"})
        self.assertEqual(compare.changes(old, new), {"0x01020060": ["id/ALT", "id/CAPS_LOCK"]})

    def test_unexpected_jar(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "missing.jar"
            with zipfile.ZipFile(path, "w") as jar:
                jar.writestr("META-INF/MANIFEST.MF", "fixture")
            with self.assertRaisesRegex(ValueError, "unexpected DEX set"):
                compare.entries(path)

    def test_compiled_changes(self):
        def build(folder, n, access):
            root = Path(folder)
            pwm = root / "PhoneWindowManager.java"
            atm = root / "ActivityTaskManagerService.java"
            pwm.write_text("package com.android.server.policy; class PhoneWindowManager {"
                           f"{access} int click() {{return {n};}} }}")
            atm.write_text("package com.android.server.wm; class ActivityTaskManagerService {}")
            subprocess.run(["javac", "--release", "8", "-d", root, pwm, atm], check=True)
            jar = root / f"test{n}.jar"
            subprocess.run([compare.SDK / "build-tools/35.0.0/d8", "--min-api", "30",
                            "--output", jar, *root.rglob("*.class")], check=True)
            return compare.inventory(jar, ["classes.dex"])

        with tempfile.TemporaryDirectory() as folder:
            base = build(folder, 1, "private")
            changed = build(folder, 2, "private")
            exposed = build(folder, 2, "public")
            cls = compare.PREFIX + "policy/PhoneWindowManager;"
            self.assertEqual(set(compare.changes(base, changed)), {cls + "->click()I"})
            self.assertEqual(set(compare.changes(changed, exposed)), {cls, cls + "->click()I"})
