"""Host-only checks for the separately pinned stage 3 to voice comparison."""
import unittest

from . import voice


class VoiceTest(unittest.TestCase):
    def setUp(self):
        self.old = {voice.PWM + ";": "old", voice.POWER: "same"}
        self.old.update({voice.PWM + ";->" + name: "old" for name in voice.HOOKS})
        self.new = {k: "new" for k in self.old}
        self.new.update({voice.POWER: "same", voice.SIDE: "class", voice.SIDE + "->reset()V": "body"})

    def audit(self, resources=None, framework=None):
        return voice.audit(self.old, self.new, resources or {}, framework or {})

    def test_expected_changes_still_require_review(self):
        self.new[voice.PWM + "$PrimerSide$$ExternalSyntheticLambda0;"] = "callback"
        self.assertEqual(self.audit()["status"], "REVIEW")

    def test_unchanged_or_removed_hook(self):
        for hook in voice.HOOKS:
            key = voice.PWM + ";->" + hook
            self.new[key] = self.old[key]
            self.assertIn(key, self.audit()["missing"])
            del self.new[key]
            self.assertIn(key, self.audit()["missing"])
            self.new[key] = "new"

    def test_requires_new_inner_class_with_methods(self):
        self.old[voice.SIDE] = "old"
        self.assertEqual(self.audit()["status"], "BLOCKED")
        del self.old[voice.SIDE]
        del self.new[voice.SIDE + "->reset()V"]
        self.assertEqual(self.audit()["status"], "BLOCKED")

    def test_power_guard_and_neighbors(self):
        self.new[voice.POWER] = "changed"
        self.assertEqual(self.audit()["status"], "BLOCKED")
        del self.new[voice.POWER]
        self.assertEqual(self.audit()["status"], "BLOCKED")
        self.new[voice.POWER] = "same"
        outside = voice.PWM + "Other;"
        self.new[outside] = "unexpected"
        self.assertEqual(self.audit()["outside"], [outside])
        self.assertEqual(self.audit()["status"], "BLOCKED")

    def test_resource_drift(self):
        self.assertEqual(self.audit(resources={"x": [None, "y"]})["status"], "BLOCKED")
        self.assertEqual(self.audit(framework={"id": ["old", "new"]})["status"], "BLOCKED")
