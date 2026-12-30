"""Host tests for the optional stage 5 reader button policy."""
import hashlib
import json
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

    def test_policy_broadcasts_match_primerlink_contract(self):
        contract = json.loads((HERE.parent / "contracts/primerlink-v2.json").read_text())
        timing = contract["timingMs"]
        # Capture actual Intent fields in the temporary receiver, independently of
        # RawTest's colon-separated trace. No contract values enter the firmware.
        broadcasts = self.run_policy("""
            RawTest t = new RawTest();
            t.first();
            t.mHandler.advance(1000);
            t.press(2000);
            t.up(2100);
            t.press(2200);
            t.mHandler.advance(4000);
            t.invalidatePrimerSide();
            t.mHandler.advance(13000);
            check(t.shutdowns == 0);
            t.press(14000);
            t.mHandler.advance(14000 + %d - 1);
            check(t.shutdowns == 0);
            t.mHandler.advance(14000 + %d);
            check(t.shutdowns == 1);
        """ % (timing["shutdown"], timing["shutdown"]), capture=True)
        flags = {"FLAG_RECEIVER_REGISTERED_ONLY": 1, "FLAG_RECEIVER_FOREGROUND": 2}
        events = []
        for message in broadcasts:
            target, action, mask, *extras = message.split()
            self.assertEqual(target, contract["package"])
            self.assertEqual(action, contract["action"])
            self.assertNotIn(action, contract["legacy"])
            self.assertEqual(int(mask), sum(flags[name] for name in contract["flags"]))
            fields = [item.split(":") for item in extras]
            self.assertEqual({name: kind for name, kind, value in fields}, contract["extras"])
            data = {name: value if kind == "String" else int(value) for name, kind, value in fields}
            events.append(data)
        self.assertCountEqual({event["phase"] for event in events}, contract["phases"])

        missing = contract["absent"]
        def event(phase, down, at, previous=missing, deadline=missing):
            return dict(phase=phase, down=down, at=at, previousDown=previous, continueUntil=deadline)

        deadline = 450 + timing["click"]
        first = timing["firstSample"]
        interval = timing["sample"]
        self.assertEqual(events, [
            event("down", 100, 100),
            event("up", 100, 450, deadline=deadline),
            event("confirm", 100, deadline + timing["confirmGuard"]),
            event("down", 2000, 2000),
            event("up", 2000, 2100, deadline=2100 + timing["click"]),
            event("down", 2200, 2200, 2000),
            event("held", 2200, 2200 + first, 2000),
            event("held", 2200, 2200 + first + interval, 2000),
            event("cancel", 2200, 4000, 2000),
            event("down", 14000, 14000),
            *(event("held", 14000, 14000 + delay)
              for delay in range(first, timing["shutdown"], interval)),
        ])

    def test_wake_release_never_links_the_next_genuine_click(self):
        self.run_policy("""
            for (boolean screenOff : new boolean[]{false, true}) {
                RawTest t = new RawTest();
                // Either power signal alone is enough to make this a wake-only press.
                t.interactive = screenOff;
                t.fullyOn = !screenOff;
                t.press(100);
                t.interactive = t.fullyOn = true;
                t.event.repeats = 1;
                check(t.edge(0, 100, 150));
                t.event.repeats = 0;
                t.up(200);
                t.expect();
                check(t.wakes == 1 && t.mPrimerClick.get() == null);

                // Inside the usual continuation window, but this is a fresh click.
                t.press(201);
                t.up(251);
                t.mHandler.advance(650);
                t.expect("down:201:201:-1:-1", "up:201:251:-1:601");
                t.mHandler.advance(11000);
                t.expect("down:201:201:-1:-1", "up:201:251:-1:601", "confirm:201:651:-1:-1");
                check(t.wakes == 1 && t.shutdowns == 0);
            }
        """)

    def test_wake_revokes_pending_confirmation_and_cannot_exempt_next_hold(self):
        self.run_policy("""
            RawTest t = new RawTest();
            t.first();
            t.interactive = false;
            t.press(500);
            t.up(600);
            t.interactive = true;
            t.press(700);
            t.mHandler.advance(1150);
            t.expect("down:100:100:-1:-1", "up:100:450:-1:800", "cancel:100:500:-1:-1",
                    "down:700:700:-1:-1", "held:700:1150:-1:-1");
            t.mHandler.advance(10699);
            check(t.wakes == 1 && t.shutdowns == 0);
            t.mHandler.advance(10700);
            check(t.shutdowns == 1);
        """)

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
                    boolean linked = duration <= 350 && gap <= 350;
                    long deadline = duration <= 350 ? 450 + duration : -1;
                    long previous = linked ? 100 : -1;
                    t.expect("down:100:100:-1:-1", "up:100:" + (100 + duration) + ":-1:" + deadline,
                            "down:" + second + ":" + second + ":" + previous + ":-1");
                    t.mHandler.advance(second + 9999);
                    check(t.shutdowns == 0);
                    t.mHandler.advance(second + 10000);
                    check(t.shutdowns == (linked ? 0 : 1));
                    for (long sample = second + 450; sample < second + 10000; sample += 1000) {
                        String held = "held:" + second + ":" + sample + ":" + previous + ":-1";
                        check(t.events.contains(held));
                    }
                    check(t.events.size() == 13);
                }
            }
        """)

    def test_immediate_predecessor_and_fresh_press_after_long_release(self):
        self.run_policy("""
            RawTest t = new RawTest();
            t.pair();
            t.up(900);
            t.press(1250);
            t.up(1350);
            t.mHandler.advance(1749);
            check(t.events.size() == 6);
            t.mHandler.advance(1750);
            t.expect("down:100:100:-1:-1", "up:100:450:-1:800",
                    "down:800:800:100:-1", "up:800:900:100:1250",
                    "down:1250:1250:800:-1", "up:1250:1350:800:1700",
                    "confirm:1250:1750:800:-1");

            t = new RawTest();
            t.press(100);
            t.up(551);
            t.press(552);
            t.up(602);
            t.expect("down:100:100:-1:-1", "held:100:550:-1:-1", "up:100:551:-1:-1",
                    "down:552:552:-1:-1", "up:552:602:-1:952");
        """)

    def test_confirmation_requires_an_uninterrupted_eligible_session(self):
        self.run_policy("""
            RawTest t = new RawTest();
            t.first();
            t.mHandler.advance(849);
            t.invalidatePrimerSide();
            t.mHandler.advance(12000);
            t.expect("down:100:100:-1:-1", "up:100:450:-1:800", "cancel:100:849:-1:-1");

            t = new RawTest();
            t.first();
            SystemClock.now = 900;
            t.mHandler.advance(900);
            t.expect("down:100:100:-1:-1", "up:100:450:-1:800", "confirm:100:900:-1:-1");

            for (long now : new long[]{1100, 1101}) {
                t = new RawTest();
                t.first();
                SystemClock.now = now;
                t.mHandler.advance(now);
                t.expect("down:100:100:-1:-1", "up:100:450:-1:800",
                        now == 1100 ? "confirm:100:1100:-1:-1" : "cancel:100:1101:-1:-1");
            }

            t = new RawTest();
            t.first();
            t.activity.mode = 2;
            t.mHandler.advance(850);
            t.expect("down:100:100:-1:-1", "up:100:450:-1:800", "cancel:100:850:-1:-1");
        """)

    def test_physical_down_precedes_dispatch_and_invalid_up_revokes_click(self):
        self.run_policy("""
            RawTest t = new RawTest();
            t.first();
            t.physical.down = true;
            t.mHandler.advance(850);
            t.expect("down:100:100:-1:-1", "up:100:450:-1:800");
            // The press at the very end of the window reaches policy late.
            SystemClock.now = 900;
            t.event.action = 0;
            t.event.down = t.event.up = 800;
            check(t.route(t.event) == 0);
            t.mHandler.advance(1250);
            t.expect("down:100:100:-1:-1", "up:100:450:-1:800", "down:800:800:100:-1",
                    "held:800:1250:100:-1");
            t.mHandler.advance(10800);
            check(t.shutdowns == 0);

            for (boolean unavailable : new boolean[]{false, true}) {
                t = new RawTest();
                t.first();
                if (unavailable) ServiceManager.service = null;
                else t.physical.down = true;
                t.mHandler.advance(850);
                t.physical.down = false;
                t.mHandler.advance(1500);
                t.expect("down:100:100:-1:-1", "up:100:450:-1:800", "cancel:100:1100:-1:-1");
                check(t.mPrimerClick.get() == null && t.mPrimerDelivered == null);
            }

            t = new RawTest();
            t.first();
            t.up(475);
            t.press(500);
            t.up(550);
            t.mHandler.advance(950);
            t.expect("down:100:100:-1:-1", "up:100:450:-1:800", "cancel:100:475:-1:-1",
                    "down:500:500:-1:-1", "up:500:550:-1:900", "confirm:500:950:-1:-1");
            check(t.mPrimerClick.get() == null && t.mPrimerDelivered == null);
        """)

    def test_down_claims_link_during_confirmation_scan(self):
        self.run_policy("""
            RawTest t = new RawTest();
            t.first();
            // Race the final click decision with a queued input edge even
            // though the hardware query is returning an earlier KEY_STATE_UP.
            t.physical.afterScan = () -> {
                t.physical.down = true;
                t.event.action = 0;
                t.event.down = t.event.up = 800;
                check(t.route(t.event) == 0);
            };
            t.mHandler.advance(1250);
            t.up(1300);
            t.mHandler.advance(11000);
            t.expect("down:100:100:-1:-1", "up:100:450:-1:800", "down:800:800:100:-1",
                    "held:800:1250:100:-1", "up:800:1300:100:-1");
            check(t.shutdowns == 0 && t.mPrimerClick.get() == null && t.mPrimerDelivered == null);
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
            t.expect("down:100:100:-1:-1", "cancel:100:100:-1:-1");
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
            t.expect("down:300:300:-1:-1", "up:300:350:-1:700");
            t.mHandler.advance(11000);
            check(t.shutdowns == 0);
        """)

    def test_changed_generation_and_other_device_do_not_complete_the_press(self):
        self.run_policy("""
            RawTest t = new RawTest();
            t.pair();
            InputDevice.current.generation++;
            t.up(1000);
            t.expect("down:100:100:-1:-1", "up:100:450:-1:800", "down:800:800:100:-1", "cancel:800:1000:100:-1");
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
            t.expect("down:100:100:-1:-1", "up:100:450:-1:800", "cancel:100:600:-1:-1",
                    "down:600:600:-1:-1", "held:600:1050:-1:-1", "held:600:2050:-1:-1", "held:600:3050:-1:-1",
                    "held:600:4050:-1:-1", "held:600:5050:-1:-1", "held:600:6050:-1:-1", "held:600:7050:-1:-1",
                    "held:600:8050:-1:-1", "held:600:9050:-1:-1", "held:600:10050:-1:-1");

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
            t.expect("down:100:100:-1:-1", "up:100:200:-1:550");

            t = new RawTest();
            t.press(100);
            check(t.edge(1, 75, 200));
            t.expect("down:100:100:-1:-1", "cancel:100:200:-1:-1");
            t.mHandler.advance(11000);
            check(t.shutdowns == 0);
        """)

    def test_stalled_handler_and_release_before_queued_sample(self):
        self.run_policy("""
            RawTest t = new RawTest();
            t.press(100);
            SystemClock.now = 451;
            t.event.action = 1;
            t.event.up = 200;
            t.physical.down = false;
            check(t.route(t.event) == 0);
            t.mHandler.advance(451);
            t.press(550);
            t.up(600);
            t.expect("down:100:100:-1:-1", "cancel:100:451:-1:-1",
                    "down:550:550:100:-1", "up:550:600:100:950");

            t = new RawTest();
            t.pair();
            SystemClock.now = 1700; // Later than the app's first-sample window.
            t.mHandler.advance(1700);
            t.up(1800);
            t.expect("down:100:100:-1:-1", "up:100:450:-1:800", "down:800:800:100:-1",
                    "held:800:1700:100:-1", "up:800:1800:100:-1");
            t.mHandler.advance(12000);
            check(t.shutdowns == 0);

            t = new RawTest();
            t.pair();
            SystemClock.now = 1300;
            t.event.action = 1;
            t.event.up = 1270;
            check(t.route(t.event) == 0);
            t.mHandler.advance(1300);
            t.expect("down:100:100:-1:-1", "up:100:450:-1:800", "down:800:800:100:-1", "up:800:1270:100:-1");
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
            t.mHandler.advance(12000);
            t.expect("down:100:100:-1:-1", "up:100:450:-1:800", "cancel:100:1500:-1:-1");
            check(t.shutdowns == 0);
        """)

    def run_policy(self, extra="", *, capture=False):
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
        if capture:
            body = body.replace("var data = event.extras;", """
                var data = event.extras;
                var line = new StringBuilder(event.target + " " + event.action + " " + event.flags);
                data.forEach((name, value) -> line.append(" " + name + ":" +
                        value.getClass().getSimpleName() + ":" + value));
                System.out.println(line);
            """)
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
