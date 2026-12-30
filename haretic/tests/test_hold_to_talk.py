"""Host replay for stage 6. Use the stage 5 harness and keep its rollback tests intact."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from haretic.tests import test_raw_button as raw

HOLD = raw.VOICE / "hold-to-talk.patch"
ROOT = raw.HERE.parent
TRACE = ROOT / "android/app/src/testConnectedLab/resources/side-button-v3.events"


def apply(root, delta, *options):
    subprocess.run(["git", "apply", "--whitespace=error", *options, delta], cwd=root, check=True)


class HoldToTalkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        target = cls.root / raw.POLICY
        target.parent.mkdir(parents=True)
        methods, hook = raw.code()
        # Keep policy replay available on hosts without cached Android sources.
        # Separate observer registration, settings refresh and dump from the policy hunks.
        header, _observer, *changes, settings, dump = HOLD.read_text().split("\n@@ ")
        policy_patch = cls.root / "policy.patch"
        policy_patch.write_text("\n@@ ".join([header, *changes]) + "\n")
        target.write_text(methods)
        apply(cls.root, policy_patch)
        cls.policy = (target.read_text(), hook)
        cls.refresh = "\n".join(line[1:] for line in settings.splitlines() if line.startswith("+"))
        cls.dump = "\n".join(line[1:] for line in dump.splitlines() if line.startswith("+"))
        receiver = (raw.VOICE / "RawTest.java.in").read_text()
        receiver = receiver.replace("SIDE_KEY_V2", "SIDE_KEY_V3").replace(
            "data.size() == 5", 'data.size() == 6 && data.get("layout") instanceof String'
        ).replace("events.add(", 'layouts.add((String) data.get("layout")); events.add(')
        receiver = receiver.replace("@METHOD@", """
            final java.util.List<String> layouts = new java.util.ArrayList<>();
            static class Settings {
                static class Global {
                    static String getString(String value, String key) {
                        check(key.equals("primer_side_button_layout"));
                        return value;
                    }
                }
            }
            void configure(String resolver) {
                @REFRESH@
            }
            void dump(String prefix, java.io.PrintWriter pw, String[] args) {
                @DUMP@
            }
            @METHOD@
        """.replace("@REFRESH@", cls.refresh).replace("@DUMP@", cls.dump))
        (cls.root / "RawTest.java.in").write_text(receiver)
        (cls.root / "VoiceTest.java.in").write_bytes((raw.VOICE / "VoiceTest.java.in").read_bytes())

    def run_policy(self, scenario, *, capture=False):
        # Substitute only the policy fragments and receiver fixture for the V2 compiler.
        with patch.object(raw, "code", return_value=self.policy), patch.object(raw, "VOICE", self.root):
            return raw.RawButtonTest.run_policy(self, scenario, capture=capture)

    def test_pinned_stage_six_applies_and_rolls_back_exactly(self):
        source = raw.CACHE / "PhoneWindowManager.java"
        if not source.exists():
            self.skipTest("Pinned PhoneWindowManager is unavailable offline")
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), raw.FILES[source.name][1])
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / raw.POLICY
            target.parent.mkdir(parents=True)
            target.write_bytes(source.read_bytes())
            for delta in (raw.PATCH, raw.DELTA, raw.RAW):
                apply(tmp, delta)
            baseline = target.read_bytes()
            apply(tmp, HOLD)
            result = target.read_text()
            for fragment in self.policy:
                self.assertIn(fragment, result)
            observer = result[result.index("class SettingsObserver extends"):result.index("    // Raw R1")]
            self.assertIn("resolver.registerContentObserver(Settings.Global.getUriFor(\n"
                          "                    PRIMER_SIDE_LAYOUT), false, this, UserHandle.USER_ALL);", observer)
            self.assertIn("public void onChange(boolean selfChange) {\n            updateSettings();", observer)
            self.assertIn(self.refresh, result.split("void updateSettings() {")[1].split("\n    }")[0])
            self.assertIn("public void dump(String prefix, PrintWriter pw, String[] args) {\n" + self.dump, result)
            self.assertEqual(result.count("mPrimerSideButtonLayout="), 1)
            self.assertNotIn("Settings.Global", self.policy[0])
            self.assertNotIn("SIDE_KEY_V2", result)
            self.assertEqual(result.count("SIDE_KEY_V3"), 1)
            apply(tmp, HOLD, "--reverse")
            self.assertEqual(target.read_bytes(), baseline)

    def test_policy_dump_reports_cached_layout_even_during_a_frozen_sequence(self):
        lines = self.run_policy("""
            RawTest t = new RawTest();
            t.press(100);
            java.io.PrintWriter out = new java.io.PrintWriter(System.out, true);
            for (String setting : new String[]{null, "click_hold_to_talk", "unknown", "hold_to_talk"}) {
                t.configure(setting);
                t.dump("    ", out, new String[0]);
            }
            t.up(200);
            t.expect("down:100:100:-1:-1", "up:100:200:-1:550");
        """)
        self.assertEqual(lines, ["    mPrimerSideButtonLayout=" + layout for layout in
                                 ("hold_to_talk", "click_hold_to_talk", "hold_to_talk", "hold_to_talk")])

    def test_long_fresh_hold_then_confirmed_tap_matches_android_reader(self):
        events = self.run_policy("""
            RawTest t = new RawTest();
            t.press(100);
            t.up(12200);
            t.press(15000);
            t.up(15100);
            t.mHandler.advance(26000);
            check(t.shutdowns == 0);
            t.events.forEach(System.out::println);
        """)
        self.assertEqual(events, TRACE.read_text().splitlines())

    def test_system_double_click_claim_then_genuine_triple_and_single_match_reader(self):
        events = self.run_policy("""
            RawTest t = new RawTest();
            t.press(100);
            t.up(200);
            t.press(300);
            PrimerPress second = t.mPrimerPressed;
            t.up(400);
            t.mHandler.advance(420);
            second.claimForSystem(); // Simulated OS binding, after the app saw both releases.
            t.press(500);
            t.up(600);
            t.mHandler.advance(1020);
            t.expect("down:100:100:-1:-1", "up:100:200:-1:550", "down:300:300:100:-1",
                    "up:300:400:100:750", "cancel:300:420:100:-1");

            // A delayed binding must claim the live sequence, never a saved
            // press. Here the app has already received the linked third DOWN.
            t.press(1050);
            t.up(1150);
            t.press(1250);
            second = t.mPrimerPressed;
            t.up(1350);
            t.press(1450);
            t.mHandler.advance(1470);
            PrimerPress live = t.mPrimerDelivered;
            check(live.previousDown == second.down && live.session == second.session
                    && live.focus == second.focus && live.sameDevice(second.input));
            live.claimForSystem();
            t.up(1550);
            t.mHandler.advance(1960);
            check(t.mPrimerDelivered == null);

            for (long down : new long[]{2000, 2200, 2400, 5000}) {
                t.press(down);
                t.up(down + 100);
            }
            t.mHandler.advance(16000);
            check(t.shutdowns == 0 && t.layouts.stream().allMatch("hold_to_talk"::equals));
            t.events.forEach(System.out::println);
        """)
        self.assertEqual(events, TRACE.with_name("side-button-v3-claim.events").read_text().splitlines())

    def test_only_second_hold_at_physical_click_and_gap_boundaries_powers_off(self):
        self.run_policy("""
            for (long duration : new long[]{349, 350, 351}) {
                for (long gap : new long[]{0, 1, 349, 350, 351}) {
                    RawTest t = new RawTest();
                    t.press(100);
                    t.up(100 + duration);
                    long second = 100 + duration + gap;
                    t.press(second);
                    boolean linked = duration <= 350 && gap >= 1 && gap <= 350;
                    long previous = linked ? 100 : -1;
                    check(t.events.get(2).equals("down:" + second + ":" + second + ":" + previous + ":-1"));
                    t.mHandler.advance(second + 9999);
                    check(t.shutdowns == 0);
                    t.mHandler.advance(second + 10000);
                    check(t.shutdowns == (linked ? 1 : 0));
                    t.mHandler.advance(second + 65000);
                    check(t.shutdowns == (linked ? 1 : 0));
                }
            }
        """)

    def test_triple_and_later_links_never_arm_power(self):
        self.run_policy("""
            for (int taps = 2; taps <= 5; taps++) {
                for (String layout : new String[]{"hold_to_talk", "click_hold_to_talk"}) {
                    RawTest t = new RawTest();
                    t.configure(layout);
                    for (int i = 0; i < taps; i++) {
                        t.press(100 + i * 200);
                        t.up(200 + i * 200);
                    }
                    long hold = 100 + taps * 200;
                    t.press(hold);
                    check(t.events.get(taps * 2).equals("down:" + hold + ":" + hold + ":" + (hold - 200) + ":-1"));
                    t.mHandler.advance(hold + 12000);
                    check(t.shutdowns == 0);
                }
            }
            RawTest t = new RawTest();
            t.pair();
            t.up(900);
            t.press(1000);
            t.up(1100);
            t.mHandler.advance(12000);
            t.expect("down:100:100:-1:-1", "up:100:450:-1:800", "down:800:800:100:-1",
                    "up:800:900:100:1250", "down:1000:1000:800:-1", "up:1000:1100:800:1450",
                    "confirm:1000:1500:800:-1");
            check(t.shutdowns == 0);
        """)

    def test_wake_only_and_non_reader_power_routes(self):
        self.run_policy("""
            RawTest t = new RawTest();
            t.interactive = false;
            t.press(100);
            t.interactive = true;
            t.up(200);
            t.press(201);
            t.up(251);
            t.mHandler.advance(11000);
            t.expect("down:201:201:-1:-1", "up:201:251:-1:601", "confirm:201:651:-1:-1");
            check(t.wakes == 1 && t.shutdowns == 0);

            for (int i = 0; i < 6; i++) {
                t = new RawTest();
                if (i >= 3) t.configure("click_hold_to_talk");
                if (i % 3 == 0) t.interactive = false;
                if (i % 3 == 1) t.fullyOn = false;
                if (i % 3 == 2) t.mDefaultDisplayFocus.owner = "com.android.launcher3";
                check(t.edge(0, 100, 100) == (i % 3 != 2));
                t.interactive = t.fullyOn = true;
                t.mHandler.advance(10099);
                check(t.shutdowns == 0 && t.wakes == (i % 3 == 2 ? 0 : 1));
                t.mHandler.advance(10100);
                check(t.shutdowns == 1);
                t.expect();
            }
        """)

    def test_no_fresh_primer_hold_becomes_power_when_focus_or_lock_changes(self):
        self.run_policy("""
            for (int i = 0; i < 6; i++) {
                RawTest t = new RawTest();
                switch (i) {
                    case 0 -> t.mDefaultDisplayFocus = null;
                    case 1 -> t.mDefaultDisplayFocus.owner = "";
                    case 2 -> t.activity.mode = 2;
                    case 3 -> t.mDeviceGoingToSleep = true;
                    case 4 -> t.showing = true;
                }
                t.edge(0, 100, 100);
                t.mHandler.advance(650);
                t.invalidatePrimerSide();
                t.mDefaultDisplayFocus = new WindowState();
                t.mDefaultDisplayFocus.owner = "com.android.launcher3";
                t.mHandler.advance(65000);
                check(t.shutdowns == 0);
                if (i == 5) t.expect("down:100:100:-1:-1", "held:100:550:-1:-1", "cancel:100:650:-1:-1");
                else t.expect();
            }
        """)

    def test_power_requires_same_live_press_and_reader_visit(self):
        self.run_policy("""
            for (int i = 0; i < 11; i++) {
                RawTest t = new RawTest();
                if (i == 0) t.activity.mode = 2; // First press outside dedicated lock.
                t.first();
                t.activity.mode = ActivityManager.LOCK_TASK_MODE_LOCKED;
                if (i == 1) InputDevice.current.generation++;
                if (i == 2) t.invalidatePrimerSide();
                t.press(800);
                t.mHandler.advance(10799);
                switch (i) {
                    case 3 -> t.up(10799);
                    case 4 -> t.physical.down = false;
                    case 5 -> t.invalidatePrimerSide();
                    case 6 -> t.activity.mode = 2;
                    case 7 -> ServiceManager.service = null;
                    case 8 -> InputDevice.current.generation++;
                    case 9 -> t.physical.afterScan = t::invalidatePrimerSide;
                    case 10 -> t.mDeviceGoingToSleep = true;
                }
                t.mHandler.advance(12000);
                check(t.shutdowns == 0);
            }
        """)

    def test_late_broadcast_cannot_delay_power_or_override_physical_release(self):
        self.run_policy("""
            for (boolean released : new boolean[]{false, true}) {
                RawTest t = new RawTest();
                t.first();
                SystemClock.now = 800;
                t.event.action = 0;
                t.event.down = t.event.up = 800;
                t.physical.down = true;
                check(t.route(t.event) == 0);
                SystemClock.now = 1500; // Too late to deliver the second down.
                t.mHandler.advance(10799);
                t.expect("down:100:100:-1:-1", "up:100:450:-1:800", "cancel:100:1500:-1:-1");
                check(t.shutdowns == 0);
                if (released) {
                    // Simulate stale physical scan state with release already at input.
                    SystemClock.now = 10801;
                    t.event.action = 1;
                    t.event.up = 10799;
                    check(t.route(t.event) == 0);
                }
                t.mHandler.advance(released ? 10801 : 10800);
                check(t.shutdowns == (released ? 0 : 1));
            }
        """)

    def test_v3_broadcast_contract_and_sample_times(self):
        contract = json.loads((ROOT / "contracts/primerlink-v3.json").read_text())
        self.assertEqual((contract["version"], contract["stage"]), (3, 6))
        self.assertEqual(contract["setting"], "primer_side_button_layout")
        self.assertEqual(contract["defaultLayout"], "hold_to_talk")
        self.assertEqual(contract["layouts"], {
            "hold_to_talk": {"speech": 0, "shutdown": 1},
            "click_hold_to_talk": {"speech": 1, "shutdown": 0},
        })
        self.assertEqual(contract["timingMs"]["shutdown"], 10000)
        payloads = self.run_policy("""
            RawTest t = new RawTest();
            t.first();
            t.mHandler.advance(1000);
            t.press(2000);
            t.mHandler.advance(3500);
            t.invalidatePrimerSide();
            t.mHandler.advance(3600);
        """, capture=True)
        flags = {"FLAG_RECEIVER_REGISTERED_ONLY": 1, "FLAG_RECEIVER_FOREGROUND": 2}
        events = []
        for line in payloads:
            target, action, mask, *extras = line.split()
            self.assertEqual((target, action), (contract["package"], contract["action"]))
            self.assertNotIn(action, contract["legacy"])
            self.assertEqual(int(mask), sum(flags[key] for key in contract["flags"]))
            fields = [item.split(":") for item in extras]
            self.assertEqual({name: kind for name, kind, _ in fields}, contract["extras"])
            events.append({name: value if kind == "String" else int(value) for name, kind, value in fields})

        self.assertCountEqual({item["phase"] for item in events}, contract["phases"])
        absent = contract["absent"]
        timing = contract["timingMs"]
        deadline = 450 + timing["click"]
        sample = 2000 + timing["firstSample"]

        def event(phase, down, at, until=absent):
            return dict(layout=contract["defaultLayout"], phase=phase, down=down, at=at,
                        previousDown=absent, continueUntil=until)

        self.assertEqual(events, [
            event("down", 100, 100),
            event("up", 100, 450, deadline),
            event("confirm", 100, deadline + timing["confirmGuard"]),
            event("down", 2000, 2000),
            event("held", 2000, sample),
            event("held", 2000, sample + timing["sample"]),
            event("cancel", 2000, 3500),
        ])

    def test_layout_is_frozen_before_dispatch_across_links_and_through_release(self):
        self.run_policy("""
            for (String configured : new String[]{null, "", "unknown", "click_hold_to_talk ",
                    "hold_to_talk", "click_hold_to_talk"}) {
                boolean alternate = "click_hold_to_talk".equals(configured);
                String original = alternate ? "click_hold_to_talk" : "hold_to_talk";
                String changed = alternate ? "hold_to_talk" : "click_hold_to_talk";
                for (boolean linked : new boolean[]{false, true}) {
                    RawTest t = new RawTest();
                    t.configure("click_hold_to_talk");
                    t.configure(configured);
                    t.expect();
                    // Change the setting after physical DOWN, before the first handler dispatch.
                    SystemClock.now = 100;
                    t.physical.down = true;
                    t.event.down = t.event.up = 100;
                    check(t.route(t.event) == 0);
                    t.configure(changed);
                    t.mHandler.advance(100);
                    if (linked) {
                        t.up(450);
                        t.press(800);
                    }
                    long down = linked ? 800 : 100;
                    boolean power = alternate != linked;
                    t.mHandler.advance(down + 449);
                    check(t.events.size() == (linked ? 3 : 1));
                    t.mHandler.advance(down + 450);
                    String suffix = ":" + down + ":" + (down + 450) + ":" + (linked ? 100 : -1) + ":-1";
                    check(t.events.get(t.events.size() - 1).equals((power ? "cancel" : "held") + suffix));
                    int claimed = t.events.size();
                    t.mHandler.advance(down + 9999);
                    check(t.shutdowns == 0);
                    t.mHandler.advance(down + 10000);
                    check(t.shutdowns == (power ? 1 : 0));
                    t.up(down + 10100);
                    if (power) check(t.events.size() == claimed);
                    else check(t.events.get(t.events.size() - 1).startsWith("up:"));
                    check(t.layouts.stream().allMatch(original::equals));
                    t.press(13000);
                    t.up(13100);
                    t.configure(original);
                    t.mHandler.advance(14000);
                    check(t.events.get(t.events.size() - 1).equals("confirm:13000:13500:-1:-1"));
                    check(t.layouts.subList(t.layouts.size() - 3, t.layouts.size())
                            .equals(java.util.List.of(changed, changed, changed)));
                }
            }
        """)

    def test_system_claim_revokes_app_triple_even_before_second_down_delivery(self):
        # Simulate a system double-click action. No such action is bound in the firmware.
        self.run_policy("""
            for (int stage = 0; stage < 3; stage++) {
                RawTest t = new RawTest();
                t.first();
                SystemClock.now = 600;
                t.event.action = 0;
                t.event.down = t.event.up = 600;
                t.physical.down = true;
                check(t.route(t.event) == 0);
                if (stage > 0) t.mHandler.advance(600);
                PrimerPress second = t.mPrimerPressed;
                if (stage == 2) t.up(700); // Confirmation already scheduled.
                second.claimForSystem();
                second.claimForSystem();
                if (stage < 2) t.up(700);
                t.press(800);
                t.up(900);
                t.mHandler.advance(12000);
                if (stage == 0) {
                    t.expect("down:100:100:-1:-1", "up:100:450:-1:800", "cancel:100:600:-1:-1");
                } else if (stage == 1) {
                    t.expect("down:100:100:-1:-1", "up:100:450:-1:800",
                            "down:600:600:100:-1", "cancel:600:600:100:-1");
                } else {
                    t.expect("down:100:100:-1:-1", "up:100:450:-1:800", "down:600:600:100:-1",
                            "up:600:700:100:1050", "cancel:600:700:100:-1");
                }
                check(t.shutdowns == 0 && t.mPrimerDelivered == null);
                t.press(13000);
                second.claimForSystem(); // A stale claim cannot cancel an unrelated click.
                t.up(13100);
                t.mHandler.advance(14000);
                check(t.events.get(t.events.size() - 1).equals("confirm:13000:13500:-1:-1"));
            }
        """)

    def test_claim_preserves_only_the_authorized_timer_and_release_still_disarms_it(self):
        self.run_policy("""
            for (boolean linked : new boolean[]{false, true}) {
                for (int i = 0; i < 4; i++) {
                    RawTest t = new RawTest();
                    if (linked) t.pair();
                    else {
                        t.configure("click_hold_to_talk");
                        t.press(800);
                    }
                    t.mHandler.advance(1250);
                    check(t.mPrimerDelivered == null && t.mPrimerPressed.claimed);
                    check(t.events.size() == (linked ? 4 : 2));
                    int count = t.events.size();
                    t.configure(linked ? "click_hold_to_talk" : "hold_to_talk");
                    t.mHandler.advance(10799);
                    check(t.shutdowns == 0);
                    switch (i) {
                        case 0 -> t.up(10799);
                        case 1 -> t.invalidatePrimerSide();
                        case 2 -> t.physical.down = false;
                    }
                    t.mHandler.advance(12000);
                    check(t.shutdowns == (i == 3 ? 1 : 0));
                    check(t.events.size() == count);
                }
            }
        """)
