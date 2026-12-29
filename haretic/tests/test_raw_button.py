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
        self.run_policy()

    def test_shutdown_exemption_matches_reader_click_and_gap_boundaries(self):
        # Companion to the Kotlin tap-duration and inter-tap boundary tests.
        # Android must decide independently even if the reader cannot answer.
        self.run_policy("""
            for (long duration : new long[]{349, 350, 351}) {
                for (long gap : new long[]{1, 349, 350, 351}) {
                    RawTest t = new RawTest();
                    t.press(100);
                    t.up(100 + duration);
                    long second = 100 + duration + gap;
                    t.press(second);
                    t.mHandler.advance(second + 9999);
                    check(t.shutdowns == 0);
                    t.mHandler.advance(second + 10000);
                    check(t.shutdowns == (duration <= 350 && gap <= 350 ? 0 : 1));
                }
            }
        """)

    def test_long_speech_then_click_matches_android_reader_fixture(self):
        trace = Path(__file__).resolve().parents[2] / "android/app/src/testConnectedLab/resources/side-button.events"
        events = self.run_policy("""
            RawTest t = new RawTest();
            t.pair();
            t.up(12200);
            t.press(15000);
            t.up(15100);
            t.mHandler.advance(26000);
            check(t.shutdowns == 0);
            t.events.forEach(System.out::println);
        """)
        self.assertEqual(events, trace.read_text().splitlines())

    def test_focus_change_preserves_the_route_chosen_on_down(self):
        self.run_policy("""
            RawTest t = new RawTest();
            t.press(100);
            t.invalidatePrimerSide();
            t.mDefaultDisplayFocus = new WindowState();
            t.mDefaultDisplayFocus.owner = "com.android.systemui";
            t.up(200);
            t.mHandler.advance(11000);
            t.expect("down:100:100", "cancel:100:100");
            check(t.shutdowns == 0);

            t = new RawTest();
            t.mDefaultDisplayFocus.owner = "com.android.systemui";
            check(!t.edge(0, 100, 100));
            t.invalidatePrimerSide();
            t.mDefaultDisplayFocus = new WindowState();
            check(!t.edge(1, 100, 200));
            t.expect();
            t.press(300);
            t.up(350);
            t.expect("down:300:300", "up:300:350");
            t.mHandler.advance(11000);
            check(t.shutdowns == 0);
        """)

    def test_changed_generation_and_other_device_do_not_complete_the_press(self):
        self.run_policy("""
            RawTest t = new RawTest();
            t.pair();
            InputDevice.current.generation++;
            t.up(1000);
            t.expect("down:100:100", "up:100:450", "down:800:800", "cancel:800:1000");
            t.mHandler.advance(12000);
            check(t.shutdowns == 0);

            t = new RawTest();
            t.first();
            InputDevice.current = new InputDevice();
            InputDevice.current.id = 1;
            InputDevice.current.name = "mtk-pmic-keys";
            t.press(600);
            t.mHandler.advance(10600);
            check(t.shutdowns == 1); // Not a continuation across devices.
            t.expect("down:100:100", "up:100:450", "cancel:100:600",
                    "down:600:600", "held:600:1050", "held:600:2050", "held:600:3050",
                    "held:600:4050", "held:600:5050", "held:600:6050", "held:600:7050",
                    "held:600:8050", "held:600:9050", "held:600:10050");

            t = new RawTest();
            t.press(100);
            InputDevice original = InputDevice.current;
            InputDevice.current = new InputDevice();
            InputDevice.current.id = 1;
            InputDevice.current.name = "mtk-pmic-keys";
            check(!t.edge(0, 150, 150));
            check(!t.edge(1, 150, 175));
            InputDevice.current = original;
            check(t.edge(1, 100, 200));
            t.expect("down:100:100", "up:100:200");

            t = new RawTest();
            t.press(100);
            check(t.edge(1, 75, 200));
            t.expect("down:100:100", "cancel:100:200");
            t.mHandler.advance(11000);
            check(t.shutdowns == 0);
        """)

    def test_stalled_handler_and_release_before_queued_sample(self):
        self.run_policy("""
            RawTest t = new RawTest();
            t.pair();
            SystemClock.now = 1700; // Later than the app's first-sample window.
            t.mHandler.advance(1700);
            t.up(1800);
            t.expect("down:100:100", "up:100:450", "down:800:800",
                    "held:800:1700", "up:800:1800");
            t.mHandler.advance(12000);
            check(t.shutdowns == 0);

            t = new RawTest();
            t.pair();
            SystemClock.now = 1300;
            t.event.action = 1;
            t.event.up = 1270;
            check(t.route(t.event) == 0);
            t.mHandler.advance(1300);
            t.expect("down:100:100", "up:100:450", "down:800:800", "up:800:1270");
            t.mHandler.advance(12000);
            check(t.shutdowns == 0);

            t = new RawTest();
            t.first();
            SystemClock.now = 800;
            t.event.action = 0;
            t.event.down = t.event.up = 800;
            t.physical.down = true;
            check(t.route(t.event) == 0);
            SystemClock.now = 1500; // Beyond the provisional single-click timer.
            t.mHandler.advance(1500);
            t.expect("down:100:100", "up:100:450", "cancel:100:1500");
            t.mHandler.advance(12000);
            check(t.shutdowns == 0);
        """)

    def run_policy(self, extra=""):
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
        if extra:
            # Keep the shared harness and policy source untouched. Replace only
            # the temporary main method so failures identify the scenario.
            body = body[:body.index("    public static void main(String[] args) {")] + (
                "    public static void main(String[] args) {\n" + extra + "\n    }\n}\n")
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "RawTest.java").write_text(stubs + "}\n" + inputs + clock + body)
            home = os.environ.get("PRIMER_JDK") or os.environ.get("JAVA_HOME")
            brew = Path("/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home/bin")
            java = Path(home) / "bin" if home else brew if brew.is_dir() else Path()
            subprocess.run([java / "javac", "RawTest.java"], cwd=tmp, check=True, timeout=30)
            return subprocess.run([java / "java", "RawTest"], cwd=tmp, check=True, timeout=30,
                                  text=True, stdout=subprocess.PIPE).stdout.splitlines()
