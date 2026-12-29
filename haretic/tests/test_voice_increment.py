"""Exercise the lab voice relay offline against simulated Android policy events."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from haretic.power.test import CACHE, FILES, POLICY
from haretic.tests.test_button_increment import HERE, PATCH

VOICE = HERE / "increments/voice"
DELTA = VOICE / "side-voice.patch"


class VoiceIncrementTest(unittest.TestCase):
    def test_stage_three_source(self):
        source = CACHE / "PhoneWindowManager.java"
        if not source.exists():
            self.skipTest("Pinned PhoneWindowManager is unavailable offline")
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), FILES[source.name][1])
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / POLICY
            target.parent.mkdir(parents=True)
            target.write_bytes(source.read_bytes())
            for patch in (PATCH, DELTA):
                subprocess.run(["git", "apply", "--whitespace=error", patch], cwd=tmp, check=True)
            result = target.read_text()
            self.assertEqual(result.count("notifyPrimerSide(event,"), 1)
            self.assertNotIn("notifyPrimerSideClick", result)
            self.assertIn("if (mDefaultDisplayFocus != newFocus) invalidatePrimerSide();", result)
            self.assertIn("mDeviceGoingToSleep = true;\n        invalidatePrimerSide();", result)
            self.assertIn("import android.app.BroadcastOptions;", result)
            self.assertIn("import android.view.InputDevice;", result)

    def test_voice_relay(self):
        # Extract real policy methods and routing from the patches even without cached AOSP.
        button = PATCH.read_text().split("\n@@ ")[2].splitlines()[1:]
        power = "\n".join(line[1:] for line in button if line.startswith("+"))
        power = power.split("// Observe physical clicks")[0]
        policy, _, route, _, _ = DELTA.read_text().split("\n@@ ")[1:]

        def after(hunk):
            return "\n".join(line[1:] for line in hunk.splitlines()[1:] if line.startswith((" ", "+")))

        voice = after(policy).split("// Handler-owned")[1].split("private void interceptPowerKeyUp")[0]
        hook = after(route).split("final boolean longPress")[0].split("\n", 1)[1]
        stubs = (HERE / "power/SideClick.java.in").read_text().split("@METHOD@")[0]
        stubs = stubs.replace("HashMap<String, Long>", "HashMap<String, Object>")
        stubs = stubs.replace("Intent putExtra(String name, long value)", "Intent putExtra(String name, Object value)")
        stubs = stubs.replace("class Policy {", "class Policy { boolean isAwake() { return fullyOn; }")
        relay = (VOICE / "VoiceTest.java.in").read_text()
        relay = relay.replace("@METHOD@", power + "// Handler-owned" + voice).replace("@HOOK@", hook)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "VoiceTest.java").write_text(stubs + "}\n" + relay)
            home = os.environ.get("PRIMER_JDK") or os.environ.get("JAVA_HOME")
            brew = Path("/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home/bin")
            java = Path(home) / "bin" if home else brew if brew.is_dir() else Path()
            subprocess.run([java / "javac", "VoiceTest.java"], cwd=tmp, check=True)
            subprocess.run([java / "java", "VoiceTest"], cwd=tmp, check=True)
