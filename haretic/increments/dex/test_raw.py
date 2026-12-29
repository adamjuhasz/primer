"""Check that the fifth increment remains confined to the power key policy."""
import unittest

from . import raw
from ..services import raw as builder


class RawTest(unittest.TestCase):
    def setUp(self):
        self.old = dict.fromkeys(raw.OLD + raw.HOOKS, "old")
        self.new = dict.fromkeys(raw.NEW, "new")
        self.new.update(dict.fromkeys(raw.HOOKS, "old"))
        self.new[raw.HOOKS[0]] = "changed"

    def audit(self):
        return raw.audit(self.old, self.new, {}, {})

    def test_review_only(self):
        self.assertEqual(raw.VOICE, builder.VOICE[0])
        self.assertEqual(self.audit()["status"], "REVIEW")
        self.assertEqual(raw.audit(self.old, self.new, {"META-INF/data": []}, {})["status"], "BLOCKED")
        self.assertEqual(raw.audit(self.old, self.new, {}, {"layout": []})["status"], "BLOCKED")
        self.new[raw.voice.PWM + "Unexpected;"] = "other"
        self.assertEqual(self.audit()["status"], "BLOCKED")

    def test_replaces_relay_and_shutdown(self):
        for key in raw.NEW:
            del self.new[key]
            self.assertEqual(self.audit()["status"], "BLOCKED")
            self.new[key] = "new"
        for key in raw.OLD:
            self.new[key] = "retained"
            self.assertEqual(self.audit()["status"], "BLOCKED")
            del self.new[key]
        for key in raw.HOOKS:
            value = self.new[key]
            self.new[key] = "old" if key == raw.HOOKS[0] else "changed"
            self.assertEqual(self.audit()["status"], "BLOCKED")
            self.new[key] = value

    def test_renumbered_focus_callback_requires_exact_body_and_caller(self):
        self.new[raw.HOOKS[1]] = "changed"
        a = raw.voice.PWM + "$$ExternalSyntheticLambda13;"
        b = raw.voice.PWM + "$$ExternalSyntheticLambda14;"
        old = ("new-instance v1, " + a, a, ".class " + a + "\ncall original")
        new = ("new-instance v1, " + b, b, ".class " + b + "\ncall original")
        def check(other):
            return raw.audit(self.old, self.new, {}, {}, (old, other))["status"]
        self.assertEqual(check(new), "REVIEW")
        self.assertEqual(check((new[0].replace("v1", "v2"), b, new[2])), "BLOCKED")
        self.assertEqual(check((new[0], b, new[2].replace("original", "other"))), "BLOCKED")
        self.assertEqual(check((new[0], b, "")), "BLOCKED")
        self.assertEqual(check(old), "BLOCKED")
        self.new[raw.HOOKS[2]] = "changed"
        self.assertEqual(check(new), "BLOCKED")

    def test_follow_renamed_bridge_and_lambda_to_wheel_behavior(self):
        pwm = raw.voice.PWM + ";"
        window = "Lcom/android/server/policy/WindowManagerPolicy$WindowState;"
        bridge = "$r8$lambda$old(" + pwm + window + ")V"
        target = "lambda$onDefaultDisplayFocusChangedLw$9(" + window + ")V"
        callback = "invoke-static {v0, p0}, " + pwm + "->" + bridge
        policy = (".method public static synthetic " + bridge + "\n"
                  "invoke-virtual {p0, p1}, " + pwm + "->" + target + "\n.end method\n"
                  ".method public final synthetic " + target + "\n"
                  "invoke-virtual {p0, p1}, " + pwm + "->touchModeForWheelMode(" +
                  window + ")V\n.end method")
        original = raw.focus_chain(policy, callback)
        changed = policy.replace("$old", "$new").replace("$9(", "$10(")
        call = callback.replace("$old", "$new")
        self.assertEqual(original, raw.focus_chain(changed, call))
        for before, after in (("touchModeForWheelMode", "otherMethod"), ("p1", "v1"),
                              ("static", "private"), ("invoke-virtual", "invoke-direct")):
            with self.subTest(change=before):
                self.assertNotEqual(original, raw.focus_chain(changed.replace(before, after), call))
        for body, entry in ((changed, callback), (policy + "\n" + policy, callback),
                            (changed, call + "\n" + call), (policy.replace("ChangedLw", "Other"), callback),
                            (changed, call.replace(window, "I"))):
            with self.assertRaises(ValueError):
                raw.focus_chain(body, entry)
