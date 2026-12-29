"""Host tests for the optional stage 5 reader button policy."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from haretic.power.test import CACHE, FILES, POLICY
from haretic.tests.test_button_increment import HERE, PATCH
from haretic.tests.test_voice_increment import DELTA, VOICE

RAW = VOICE / "side-key.patch"


def code():
    methods, route = RAW.read_text().split("\n@@ ")[1:]

    def after(hunk):
        return "\n".join(line[1:] for line in hunk.splitlines()[1:] if line.startswith((" ", "+")))

    policy = after(methods)
    hook = after(route)
    return (policy[policy.index("    // Raw R1"):policy.index("    private void interceptPowerKeyUp")],
            hook[hook.index("        if (keyCode == KeyEvent.KEYCODE_POWER"):hook.index("        final boolean longPress")])


class RawButtonTest(unittest.TestCase):
    def test_pinned_policy(self):
        source = CACHE / "PhoneWindowManager.java"
        if not source.exists():
            self.skipTest("Pinned PhoneWindowManager is unavailable offline")
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), FILES[source.name][1])
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / POLICY
            target.parent.mkdir(parents=True)
            target.write_bytes(source.read_bytes())
            for patch in (PATCH, DELTA, RAW):
                subprocess.run(["git", "apply", "--whitespace=error", patch], cwd=tmp, check=True)
            result = target.read_text()
            for fragment in code():
                self.assertIn(fragment, result)
            self.assertNotIn("SIDE_VOICE", result)
            self.assertNotIn("SIDE_CLICK", result)
            self.assertIn("if (mDefaultDisplayFocus != newFocus) invalidatePrimerSide();", result)
            self.assertIn("mDeviceGoingToSleep = true;\n        invalidatePrimerSide();", result)
            self.assertLess(result.index("interceptPrimerSide(event,"), result.index("handleKeyGesture(event,"))

    def test_key_routing(self):
        # Reuse stage 4's input events, handler clock and window fakes.
        stubs = (HERE / "power/SideClick.java.in").read_text().split("@METHOD@")[0]
        stubs = stubs.replace("HashMap<String, Long>", "HashMap<String, Object>")
        stubs = stubs.replace("Intent putExtra(String name, long value)", "Intent putExtra(String name, Object value)")
        stubs = stubs.replace("class Policy {", "class Policy { boolean isAwake() { return fullyOn; }")
        voice = (VOICE / "VoiceTest.java.in").read_text()
        inputs = voice[:voice.index("    final java.util.List")].replace("class VoiceTest", "class RawTest")
        inputs = inputs.replace("static InputDevice current;", "static final int SOURCE_ANY = -256; static InputDevice current;")
        clock = voice[voice.index("    boolean mDeviceGoingToSleep;"):voice.index("@METHOD@")]
        methods, hook = code()
        body = (VOICE / "RawTest.java.in").read_text().replace("@METHOD@", methods).replace("@HOOK@", hook)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "RawTest.java").write_text(stubs + "}\n" + inputs + clock + body)
            home = os.environ.get("PRIMER_JDK") or os.environ.get("JAVA_HOME")
            brew = Path("/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home/bin")
            java = Path(home) / "bin" if home else brew if brew.is_dir() else Path()
            subprocess.run([java / "javac", "RawTest.java"], cwd=tmp, check=True, timeout=30)
            subprocess.run([java / "java", "RawTest"], cwd=tmp, check=True, timeout=30)
