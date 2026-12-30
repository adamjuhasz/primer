"""The stage 6 comparison accepts only the new press policy for manual review."""
import unittest

from . import hold
from ..services import hold as builder


class HoldTest(unittest.TestCase):
    def setUp(self):
        self.before = dict.fromkeys((*hold.PRESERVED, *hold.CHANGED, *hold.OLD), "old")
        self.after = dict.fromkeys(hold.PRESERVED, "old")
        self.after.update(dict.fromkeys((*hold.CHANGED, *hold.NEW), "new"))
        self.actions = ("org.primer.book.SIDE_KEY_V2", "org.primer.book.SIDE_KEY_V3")
        self.focus = ("invoke callback", "callback", "callback calls wheel")

    def audit(self, **extra):
        args = dict(resources={}, framework={}, focus=(self.focus, self.focus), actions=self.actions)
        args.update(extra)
        return hold.audit(self.before, self.after, **args)["status"]

    def test_only_the_pinned_jumbo_encoding_with_all_offsets_can_reach_review(self):
        load = '    const-string p1, "mServer already set in setDeviceServer"'
        before = load + "\n" + "    if-eqz p1, :cond_18\n    :cond_18\n" * 18
        after = before.replace("const-string ", "const-string/jumbo ").replace(":cond_18", ":cond_19")
        self.before[hold.MIDI_RECORD] = "old"
        self.after[hold.MIDI_RECORD] = "new"
        self.assertEqual(self.audit(), "BLOCKED")
        midi = (hold.HOLD_JAR, before, after)
        self.assertEqual(self.audit(midi=midi), "REVIEW")
        self.assertEqual(self.audit(midi=("unverified", before, after)), "BLOCKED")
        for invalid in (after.replace(":cond_19", ":cond_18", 1), after.replace("p1", "p0", 1),
                        after.replace("already", "never"), after + "    return-void"):
            self.assertEqual(self.audit(midi=(hold.HOLD_JAR, before, invalid)), "BLOCKED")
        self.after[hold.MIDI + "->other()V"] = "new"
        self.assertEqual(self.audit(midi=midi), "BLOCKED")

    def test_scope_and_resources(self):
        self.assertEqual(hold.PREDECESSOR, builder.RAW[0])
        self.assertEqual(self.audit(), "REVIEW")
        self.assertEqual(self.audit(resources={"META-INF/data": []}), "BLOCKED")
        self.assertEqual(self.audit(framework={"layout": []}), "BLOCKED")
        self.assertEqual(self.audit(actions=self.actions[::-1]), "BLOCKED")
        self.after["Lcom/android/server/wm/PrimerWatchdog;"] = "new"
        self.assertEqual(self.audit(), "BLOCKED")

    def test_only_known_changes(self):
        for key in (*hold.PRESERVED, *hold.CHANGED, *hold.NEW):
            with self.subTest(key=key):
                value = self.after.pop(key)
                self.assertEqual(self.audit(), "BLOCKED")
                if key not in hold.NEW:
                    self.after[key] = "new" if value == "old" else "old"
                    self.assertEqual(self.audit(), "BLOCKED")
                self.after[key] = value
        for key in hold.OLD:
            self.after[key] = "old"
            self.assertEqual(self.audit(), "BLOCKED")
            del self.after[key]

    def test_unrelated_observer_or_press_change_blocks_review(self):
        for owner in (hold.PRESS, hold.OBSERVER):
            self.after[owner + "->extra()V"] = "unexpected"
            self.assertEqual(self.audit(), "BLOCKED")
            del self.after[owner + "->extra()V"]

    def test_focus_body_checked_even_when_caller_is_unchanged(self):
        changed = (*self.focus[:2], "callback skips wheel")
        self.assertEqual(self.audit(focus=(self.focus, changed)), "BLOCKED")

    def test_action_must_appear_in_send(self):
        header = ".method public " + hold.SEND + "\n"
        for instruction in ("const-string", "const-string/jumbo"):
            line = f'    {instruction} v1, "{self.actions[0]}"\n'
            self.assertEqual(hold.relay_action(header + line + ".end method"), self.actions[0])
            for bad in (line + header + ".end method", header + line * 2 + ".end method",
                        (header + line + ".end method\n") * 2):
                with self.assertRaises(ValueError):
                    hold.relay_action(bad)

    def test_v3_carries_both_layouts_from_the_press(self):
        strings = [self.actions[1], "layout", "hold_to_talk", "click_hold_to_talk"]
        lines = [f'const-string v1, "{value}"' for value in strings]
        extra = "->putExtra(Ljava/lang/String;Ljava/lang/String;)"
        lines += ["->clickHoldToTalk:Z", extra, extra]

        def check(body):
            return hold.relay_action(".method public " + hold.SEND + "\n" + "\n".join(body) + "\n.end method")

        self.assertEqual(check(lines), self.actions[1])
        for i in range(len(lines)):
            with self.subTest(i=i), self.assertRaises(ValueError):
                check(lines[:i] + lines[i+1:])

    def test_cached_setting_and_observer_stay_off_input_thread(self):
        def method(name, body):
            return f".method public {name}\n{body}\n.end method\n"
        key = '"primer_side_button_layout"'
        observer = method("observe()V", key + " Settings$Global;->getUriFor( ->registerContentObserver(")
        update = method("updateSettings()V", key + ' "click_hold_to_talk" Settings$Global;->getString('
                        " ->mPrimerClickHoldToTalk:Z")
        route = method(hold.ROUTE, "->mPrimerClickHoldToTalk:Z ->clickHoldToTalk:Z")
        dump = method(hold.DUMP, '"mPrimerSideButtonLayout=" ->mPrimerClickHoldToTalk:Z '
                      '"hold_to_talk" "click_hold_to_talk"')
        for token in ("mPrimerSideButtonLayout=", "->mPrimerClickHoldToTalk:Z",
                      '"hold_to_talk"', '"click_hold_to_talk"'):
            with self.subTest(missing=token), self.assertRaisesRegex(ValueError, "policy dump"):
                hold.check_layout(update + route + dump.replace(token, ""), observer)
        update += dump
        hold.check_layout(update + route, observer)
        for bad in (observer.replace(key, ""), observer.replace("registerContentObserver", "")):
            with self.assertRaises(ValueError):
                hold.check_layout(update + route, bad)
        for bad in (update.replace(key, "") + route, update + route.replace("->clickHoldToTalk:Z", ""),
                    update + route.replace("->", "Landroid/provider/Settings$Global;->")):
            with self.assertRaises(ValueError):
                hold.check_layout(bad, observer)

    def test_system_claim_cancels_app_delivery_but_release_disarms_power(self):
        methods = {
            "heartbeat()V": "->powerHold:Z ->claimForSystem()V ->stillDown()Z ->eligible()Z",
            "claimForSystem()V": "->claimed:Z ->cancelDelivery()V",
            "cancelDelivery()V": '"cancel" ->' + hold.SEND,
            "cancel()V": "->power: ->removeCallbacks(",
            "end(ZJ)V": "->power: ->removeCallbacks(",
        }

        def check(parts):
            hold.check_claim("".join(f".method public {name}\n{body}\n.end method\n"
                                     for name, body in parts.items()))

        check(methods)
        for name, body in methods.items():
            with self.subTest(name=name), self.assertRaises(ValueError):
                check({**methods, name: ""})
            if name in ("claimForSystem()V", "cancelDelivery()V"):
                with self.assertRaises(ValueError):
                    check({**methods, name: body + " ->power: ->removeCallbacks("})
