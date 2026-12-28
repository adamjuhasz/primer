"""Offline checks for the combined click and shutdown policy on pristine Haretic."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from haretic.power.test import CACHE, FILES, POLICY

HERE = Path(__file__).resolve().parents[1]
BUTTON = HERE / "increments/button"
PATCH = BUTTON / "side-click.patch"


class ButtonIncrementTest(unittest.TestCase):
    def test_pinned_policy_routing(self):
        source = CACHE / "PhoneWindowManager.java"
        if not source.exists():
            self.skipTest("Pinned PhoneWindowManager is unavailable offline")
        original = source.read_bytes()
        self.assertEqual(hashlib.sha256(original).hexdigest(), FILES[source.name][1])
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / POLICY
            target.parent.mkdir(parents=True)
            target.write_bytes(original)
            for flags in (["--check"], []):
                subprocess.run(["git", "apply", "--whitespace=error", *flags, PATCH],
                               cwd=tmp, check=True)
            patched = target.read_text()
            route = patched[patched.index("public int interceptKeyBeforeQueueing("):]
            self.assertLess(route.index("if (!mSystemBooted)"), route.index("trackPrimerPowerHold("))
            self.assertLess(route.index("trackPrimerPowerHold("), route.index("powerKeyHeldByFocusedWindow("))
            hook = route.index("notifyPrimerSideClick(event,")
            self.assertTrue(route[:hook].rsplit("case ", 1)[-1].startswith("KeyEvent.KEYCODE_POWER:"))
            self.assertIn("interceptPowerKeyDown(event, interactiveAndAwake, isKeyGestureTriggered);",
                          route[hook:hook + 400])
            self.assertIn("interceptPowerKeyUp(event, canceled);", route[hook:hook + 400])
            self.assertEqual(original.decode().count("wakeUpFromWakeKey(event);"),
                             patched.count("wakeUpFromWakeKey(event);"))
            self.assertNotIn("postDelayed(mWheelSideButtonHeldLong", patched)
            power = patched.split("class PowerKeyRule", 1)[1].split("class BackKeyRule", 1)[0]
            self.assertNotIn("onLongPress(event);", power)
            self.assertNotIn("onVeryLongPress();", power)
            self.assertIn("onPress(startTime, displayId);", power)

    def test_compiled_relay(self):
        # Compile the new methods and both hooks against the shared Java framework doubles.
        # This still runs on a clean checkout without any Android source snapshots.
        header, *hunks = PATCH.read_text().split("\n@@ ")
        self.assertEqual(header, f"--- a/{POLICY}\n+++ b/{POLICY}")
        self.assertEqual(len(hunks), 5)
        body = []
        for hunk in (hunks[1], hunks[3], hunks[4]):
            lines = hunk.splitlines()[1:]
            self.assertFalse(any(line.startswith("-") for line in lines))
            body.append("\n".join(line[1:] for line in lines if line.startswith("+")))
        stubs = (HERE / "power/SideClick.java.in").read_text().split("@METHOD@")[0]
        relay = (BUTTON / "Relay.java.in").read_text()
        relay = relay.replace("@METHOD@", body[0]).replace("@HOOK@", body[1] + "\n" + body[2])
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "Relay.java").write_text(stubs + "}\n" + relay)
            home = os.environ.get("PRIMER_JDK") or os.environ.get("JAVA_HOME")
            brew = Path("/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home/bin")
            java = Path(home) / "bin" if home else brew if brew.is_dir() else Path()
            subprocess.run([java / "javac", "Relay.java"], cwd=tmp, check=True)
            subprocess.run([java / "java", "Relay"], cwd=tmp, check=True)
