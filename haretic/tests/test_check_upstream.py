import contextlib
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_upstream


class UpstreamTest(unittest.TestCase):
    def setUp(self):
        self.pin = "a" * 40
        self.launcher = "haretic/android_packages_apps_Launcher3"
        self.sources = {
            "privateRelease": {"source": "https://github.com/haretic/release/releases/tag/nightly"},
            "kernelExperiment": {"repository": "haretic/kernel", "revision": self.pin},
            "manifest": {"repository": "haretic/android", "revision": self.pin},
            "projects": {"launcher": {"repository": self.launcher, "revision": self.pin}},
        }
        self.overlay = ET.fromstring(f"""
            <manifest>
                <extend-project path="launcher" name="{self.launcher}"
                    revision="{self.pin}" upstream="refs/heads/lineage-24.0"/>
            </manifest>""")
        self.heads = {
            ("haretic/release", check_upstream.RELEASE): "nightly",
            ("haretic/kernel", "default branch"): self.pin,
            ("haretic/android", "default branch"): self.pin,
            (self.launcher, "lineage-24.0"): self.pin,
        }
        self.resolved = {"launcher": (self.launcher, self.pin, "lineage-24.0")}
        self.output = io.StringIO()

    def check(self):
        with contextlib.redirect_stdout(self.output):
            return check_upstream.check(self.sources, self.overlay, self.resolved,
                                        lambda repo, branch: self.heads[(repo, branch)])

    def test_exact_refs_and_tag_dates(self):
        latest = "haretic-20261222-1654-nightly"
        older = "haretic-20261130-1100-release"
        text = "".join(f"{self.pin}\trefs/tags/{tag}\n" for tag in (latest, older))
        self.assertEqual(check_upstream.parse_reply(text, "refs/tags/haretic-*"), latest)
        with self.assertRaises(ValueError):
            check_upstream.parse_reply(text, "refs/heads/main")
        with self.assertRaises(ValueError):
            check_upstream.parse_reply(text.replace(latest, "haretic-other"), "refs/tags/haretic-*")

    def test_matching(self):
        self.assertEqual(self.check(), 0)
        self.assertIn("4 SAME", self.output.getvalue())

    def test_inherited_fork(self):
        self.resolved["kernel/configs"] = ("haretic/android_kernel_configs", self.pin, "main")
        self.heads[("haretic/android_kernel_configs", "main")] = self.pin
        self.assertEqual(self.check(), 0)
        self.assertIn("5 SAME", self.output.getvalue())

    def test_candidates(self):
        head = "b" * 40
        self.heads[("haretic/kernel", "default branch")] = head
        self.heads[("haretic/release", check_upstream.RELEASE)] = "next"
        self.assertEqual(self.check(), 1)
        self.assertIn(f"kernel/compare/{self.pin}...{head}", self.output.getvalue())
        self.assertIn("releases/tag/next", self.output.getvalue())

    def test_unknown_takes_precedence(self):
        self.heads[("haretic/kernel", "default branch")] = "invalid"
        self.heads[("haretic/release", check_upstream.RELEASE)] = "next"
        del self.heads[("haretic/android", "default branch")]
        self.assertEqual(self.check(), 2)
        self.assertIn("1 SAME, 1 DIFFERENT, 2 UNKNOWN", self.output.getvalue())

    def test_pin_disagreement_stops_before_fetch(self):
        self.overlay[0].set("revision", "b" * 40)
        fetch = Mock()
        with self.assertRaises(ValueError):
            check_upstream.check(self.sources, self.overlay, self.resolved, fetch)
        fetch.assert_not_called()
