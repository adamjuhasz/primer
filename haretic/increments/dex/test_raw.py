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
