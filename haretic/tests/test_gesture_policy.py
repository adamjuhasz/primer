"""Replay the stage 7 PhoneWindowManager code against physical input and handler fakes."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from haretic.tests import test_hold_to_talk as hold
from haretic.tests import test_raw_button as raw

DELTA = raw.VOICE / "gestures.patch"
SPEC = json.loads((hold.ROOT / "contracts/primerlink-v4.json").read_text())
TRACE = hold.TRACE.with_name("side-button-v4.events")


def wire(**overrides):
    assert set(overrides) <= set(SPEC["wireOrder"])
    value = SPEC["defaultPolicy"] | overrides
    return ",".join(str(value[key]) for key in SPEC["wireOrder"])


class GesturePolicyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Replay the actual patch chain even without an Android checkout.
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        target = cls.root / raw.POLICY
        target.parent.mkdir(parents=True)
        methods, hook = raw.code()
        target.write_text("\n" + methods)
        for change in (hold.HOLD, DELTA):
            header, observer, *policy, settings, dump = change.read_text().split("\n@@ ")
            fragment = cls.root / change.name
            fragment.write_text("\n@@ ".join([header, *policy]) + "\n")
            hold.apply(cls.root, fragment)
        cls.policy = (target.read_text().lstrip("\n"), hook)
        def additions(hunk):
            return "\n".join(line[1:] for line in hunk.splitlines() if line.startswith("+"))
        cls.refresh, cls.dump = additions(settings), additions(dump)
        receiver = (raw.VOICE / "RawTest.java.in").read_text().replace(
            "org.primer.book.SIDE_KEY_V2", SPEC["action"]
        ).replace("data.size() == 5", 'data.size() == 6 && data.get("policy") instanceof String')
        receiver = receiver.replace("events.add(", 'values.add((String) data.get("policy")); events.add(')
        receiver = receiver.replace("@METHOD@", """
            static class Settings {
                static class Global {
                    static String getString(String value, String key) {
                        check(key.equals("primer_side_button_policy"));
                        return value;
                    }
                }
            }
            static class PowerManager { static final int GO_TO_SLEEP_REASON_POWER_BUTTON = 4; }
            int sleeps;
            void goToSleep(long at, int reason, int flags) {
                check(reason == 4 && flags == 0 && at == event.up);
                sleeps++;
            }
            final java.util.List<String> values = new java.util.ArrayList<>();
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

    def replay(self, scenario):
        with patch.object(raw, "code", return_value=self.policy), patch.object(raw, "VOICE", self.root):
            return raw.RawButtonTest.run_policy(self, scenario)

    def test_pinned_policy_and_exact_rollback(self):
        source = raw.CACHE / "PhoneWindowManager.java"
        if not source.exists():
            self.skipTest("Pinned framework source unavailable")
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), raw.FILES[source.name][1])
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / raw.POLICY
            target.parent.mkdir(parents=True)
            target.write_bytes(source.read_bytes())
            for delta in (raw.PATCH, raw.DELTA, raw.RAW, hold.HOLD):
                hold.apply(tmp, delta)
            original = target.read_bytes()
            hold.apply(tmp, DELTA)
            text = target.read_text()
            for code in (*self.policy, self.refresh, self.dump):
                self.assertIn(code, text)
            self.assertNotIn("SIDE_KEY_V3", text)
            self.assertIn("registerContentObserver(Settings.Global.getUriFor(\n"
                          "                    PRIMER_SIDE_POLICY), false, this, UserHandle.USER_ALL);", text)
            hold.apply(tmp, DELTA, "-R")
            self.assertEqual(target.read_bytes(), original)

    def test_defaults_dump_bounds_and_invalid_setting_fallback(self):
        self.assertEqual(wire(), SPEC["defaultWire"])
        custom = wire(gapMs=440, powerPress=3)
        bad = ["", "1", wire() + ",", " " + wire(), "0" + wire(), wire() + " ", wire()[1:],
               wire().replace(",0,0", ",-0,0"), "9" * 101, wire().replace(",50,", ",,"),
               wire(speechPress=2), wire(powerPress=3, consumeClicks=2),
               wire(sleepClicks=1), wire(sleepClicks=2, consumeClicks=2), wire(sleepClicks=2, consumeClicks=3),
               wire(firstSampleMs=350), wire(veryLongMs=500, firstSampleMs=500),
               wire(deliveryMs=220), wire(leaseMs=1300), wire(confirmLimitMs=100, confirmGuardMs=100),
               wire(confirmExpiryMs=650)]
        for key, (low, high) in SPEC["bounds"].items():
            bad.extend(wire(**{key: number}) for number in (low - 1, high + 1))
        self.replay("""
            RawTest t = new RawTest();
            check(t.mPrimerGesturePolicy.wire.equals("@DEFAULT@"));
            for (String input : new String[]{null, @BAD@}) {
                t.configure("@CUSTOM@");
                check(t.mPrimerGesturePolicy.wire.equals("@CUSTOM@"));
                t.configure(input);
                check(t.mPrimerGesturePolicy == PrimerGesturePolicy.DEFAULT);
            }
            t.configure("@CUSTOM@");
            var out = new java.io.StringWriter();
            t.dump("  ", new java.io.PrintWriter(out), null);
            check(out.toString().equals("  mPrimerSideButtonPolicy=@CUSTOM@\\n"));
        """.replace("@DEFAULT@", wire()).replace("@CUSTOM@", custom)
            .replace("@BAD@", ",".join(json.dumps(value) for value in bad)))

    def test_real_claim_and_ordinal_holds_match_reader_trace(self):
        result = self.replay("""
            RawTest t = new RawTest();
            t.configure("@RESERVED@");
            t.press(100); t.up(200);
            t.configure(null);
            t.press(300); t.up(400);
            t.press(500); t.up(600);
            t.mHandler.advance(1600);
            check(t.events.size() == 4 && t.sleeps == 0 && t.shutdowns == 0);
            for (long d : new long[]{2000,2200,2400}) { t.press(d); t.up(d+100); }
            t.mHandler.advance(3000);
            t.configure("@THIRD@");
            t.press(4000); t.up(4100);
            t.press(4200); t.up(4300);
            t.press(4400);
            t.configure("@DIRECT@");
            t.up(5100);
            t.press(6000); t.up(7000);
            t.mHandler.advance(40000);
            check(t.shutdowns == 0 && t.sleeps == 0);
            for (int i=0; i<t.events.size(); ++i) System.out.println(t.events.get(i)+":"+t.values.get(i));
        """.replace("@RESERVED@", wire(consumeClicks=2)).replace("@THIRD@", wire(firstSampleMs=600, speechPress=3))
            .replace("@DIRECT@", wire(powerPress=1, speechPress=2)))
        self.assertEqual(result, TRACE.read_text().splitlines())

    def test_short_click_gap_dispatch_and_confirmation_timing(self):
        self.replay("""
            for (int duration : new int[]{199,200,201}) {
                for (int gap : new int[]{499,500,501}) {
                    RawTest t = new RawTest();
                    t.configure("@CUSTOM@");
                    t.press(100); t.up(100+duration);
                    t.press(100+duration+gap);
                    check((t.mPrimerPressed.previousDown == 100) == (duration <= 200 && gap <= 500));
                }
            }
            RawTest t = new RawTest();
            t.configure("@CUSTOM@");
            t.press(100); t.up(300);
            t.mHandler.advance(919);
            check(t.events.size() == 2);
            t.mHandler.advance(920);
            t.expect("down:100:100:-1:-1","up:100:300:-1:800","confirm:100:920:-1:-1");
            t.press(2000);
            t.configure(null);
            t.up(3500);
            check(t.events.subList(4,8).equals(java.util.List.of("held:2000:2600:-1:-1",
                    "held:2000:3000:-1:-1","held:2000:3400:-1:-1","up:2000:3500:-1:-1")));
        """.replace("@CUSTOM@", wire(clickMs=200,gapMs=500,firstSampleMs=600,sampleMs=400,confirmGuardMs=120)))

    def test_power_ordinal_deadline_stays_fixed_across_configuration_changes(self):
        for order in (1, 2, 3):
            self.replay("""
                for (int ordinal=1; ordinal<=5; ++ordinal) {
                    RawTest t = new RawTest();
                    t.configure("@CUSTOM@");
                    for (int i=1; i<ordinal; i++) { t.press(i*200); t.up(i*200+100); }
                    int down = ordinal*200;
                    t.press(down);
                    t.configure(null);
                    t.mHandler.advance(down+14999);
                    check(t.shutdowns == 0);
                    t.mHandler.advance(down+15000);
                    check(t.shutdowns == (ordinal == @ORDER@ ? 1 : 0));
                    check(t.sleeps == 0);
                }
            """.replace("@ORDER@",str(order)).replace("@CUSTOM@",wire(powerPress=order,
                          speechPress=2 if order==1 else 1,shutdownMs=15000)))

    def test_system_sleep_cancels_app_release_and_consumes_chain(self):
        self.replay("""
            for (int clicks : new int[]{2,3}) {
                RawTest t = new RawTest();
                t.configure(clicks == 2 ? "@DOUBLE@" : "@TRIPLE@");
                for (int n=1; n<=6; n++) { t.press(n*200); t.up(n*200+100); }
                t.mHandler.advance(12000);
                check(t.sleeps == 1 && t.shutdowns == 0 && t.events.size() == clicks*2);
                check(t.events.get(clicks*2-1).startsWith("cancel:"));
                check(t.mPrimerDelivered == null);
            }
        """.replace("@DOUBLE@",wire(sleepClicks=2)).replace("@TRIPLE@",wire(sleepClicks=3)))

    def test_late_claim_cancels_the_linked_third_but_not_a_fresh_sequence(self):
        self.replay("""
            RawTest t = new RawTest();
            t.press(100); t.up(200); t.press(300);
            PrimerPress second = t.mPrimerPressed;
            t.up(400); t.press(500);
            second.claimForSystem();
            t.up(600); t.press(700); t.up(800);
            t.mHandler.advance(1300);
            check(t.events.size()==6 && t.events.get(5).equals("cancel:500:500:300:-1"));
            t.press(1400);
            second.claimForSystem();
            t.up(1500); t.mHandler.advance(2000);
            check(t.events.get(t.events.size()-1).equals("confirm:1400:1900:-1:-1"));
        """)

    def test_no_shutdown_after_release_focus_loss_missing_scan_or_unlocked_task(self):
        self.replay("""
            for (int scenario=0; scenario<4; scenario++) {
                RawTest t = new RawTest();
                t.configure("@DIRECT@");
                t.press(100);
                t.mHandler.advance(1000);
                if (scenario == 0) t.up(3099);
                if (scenario == 1) t.invalidatePrimerSide();
                if (scenario == 2) t.physical.down = false;
                if (scenario == 3) t.activity.mode = 0;
                t.mHandler.advance(3100);
                check(t.shutdowns == 0 && t.sleeps == 0);
            }
        """.replace("@DIRECT@",wire(speechPress=2,powerPress=1,shutdownMs=3000)))

    def test_delayed_linked_speech_after_expired_confirmation_is_never_fresh_power(self):
        self.replay("""
            for (boolean stalled : new boolean[]{false, true}) {
                RawTest t = new RawTest();
                t.configure("@POWER@");
                t.press(100); t.up(200);
                t.physical.down = true;
                if (stalled) SystemClock.now = 655;
                t.mHandler.advance(660);
                // Hardware went down just within the 350 ms gap. The input
                // arrives after the 100 ms timeout, within the dispatch limit.
                t.event.action = 0;
                t.event.down = t.event.up = 550;
                check(t.route(t.event) == 0);
                t.mHandler.advance(12000);
                check(t.mPrimerPressed.previousDown == 100 && t.mPrimerPressed.claimed);
                check(t.shutdowns == 0 && t.mPrimerDelivered == null);
                check(t.events.size() == 3 && t.events.get(2).startsWith("cancel:100:"));
                t.up(12100);
                t.press(13000);
                t.mHandler.advance(23000);
                check(t.shutdowns == 1);
            }
        """.replace("@POWER@", wire(speechPress=2, powerPress=1, confirmGuardMs=10, confirmLimitMs=100)))

    def test_assignment_matrix(self):
        cases = []
        for speech in (1, 2, 3):
            for power in (1, 2, 3):
                for sleep in range(4):
                    for consume in range(4):
                        valid = (speech != power and not (sleep and consume)
                                 and (sleep or consume or 4) >= max(speech, power))
                        policy = wire(speechPress=speech, powerPress=power,
                                      sleepClicks=sleep, consumeClicks=consume)
                        accepted = policy if valid else wire()
                        cases.append(f'check(PrimerGesturePolicy.parse("{policy}").wire.equals("{accepted}"));')
        self.replay("\n".join(cases))
