"""Small file-backed cases for the offline update rehearsal."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory, TemporaryFile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rehearse_key as trial


class RoundtripTests(unittest.TestCase):
    def setUp(self):
        self.storage = TemporaryFile()
        self.addCleanup(self.storage.close)
        parts = {name: (n * 64, 64) for n, name in enumerate(trial.ORDER)}
        self.disk = trial.Disk(self.storage, parts, 4096)
        self.disk.seed(4095, b"X")

    def test_unexpected_partition_or_order_does_not_write(self):
        for at in (64, 4095, -1, 60):
            with self.assertRaises(ValueError):
                self.disk.write(at, b"12345")
        self.assertEqual(self.disk.order, [])
        self.assertEqual(self.disk.read("user", 0, 4096), bytes(4095) + b"X")
        self.disk.write(0, b"abc")
        self.disk.write(3, b"def")
        self.disk.write(64, b"next")
        self.assertEqual(self.disk.order, ["super", "vbmeta_a"])
        with self.assertRaises(ValueError):
            self.disk.write(0, b"bad")
        self.assertEqual(self.disk.read("user", 0, 6), b"abcdef")

    def test_super_run_corruption_and_bounds(self):
        path = Path(__file__)
        def runs(stream):
            stream.read()
            yield 8, b"expected"
        api = SimpleNamespace(sparse=SimpleNamespace(runs=runs))
        self.assertEqual(trial.super_runs(api, self.disk, path, seed=True), 8)
        self.assertEqual(trial.super_runs(api, self.disk, path), 8)
        self.disk.seed(10, b"bad")
        with self.assertRaisesRegex(ValueError, "readback"):
            trial.super_runs(api, self.disk, path)
        api.sparse.runs = lambda stream: [(63, b"cross")]
        with self.assertRaisesRegex(ValueError, "outside"):
            trial.super_runs(api, self.disk, path, seed=True)

    def test_detected_version_and_stored_metadata_both_required(self):
        api = Mock()
        info = api.flow.Session.return_value.inspect.return_value
        info.slot, info.lock, info.recovery = "a", "unlocked", None
        info.lk = {"a": "haretic", "b": "haretic"}
        info.installed = dict(version="earlier", root=False, gapps=False, aosp=False)
        self.disk.seed(64, b"meta")
        with self.assertRaisesRegex(ValueError, "version"):
            trial.inspect(api, self.disk, "later", b"meta")
        with self.assertRaisesRegex(ValueError, "metadata"):
            trial.inspect(api, self.disk, "earlier", b"oops")
        with patch("builtins.print"):
            self.assertIs(trial.inspect(api, self.disk, "earlier", b"meta"), api.flow.Session.return_value)

    def test_require_reviewed_archive_and_system_before_simulation(self):
        self.assertEqual(trial.DIRECTORIES[7], "base7-gestures")
        with patch.object(trial.checks, "pinned_installer") as installer:
            for plan, old in [(trial.voice.HOLD, trial.checks.LINK_SYSTEM),
                              (trial.voice.GESTURES, trial.checks.HOLD_SYSTEM)]:
                for digest, system in [(None, "a" * 64), ("a" * 64, None), ("a" * 64, old)]:
                    with self.subTest(stage=plan.stage, system=system), self.assertRaises(ValueError):
                        trial.run(digest, "b" * 64, plan=plan, system_sha256=system)
            installer.assert_not_called()

    def test_rehearsal_checks_exact_payload_before_writes(self):
        for plan in (trial.voice.HOLD, trial.voice.GESTURES):
            with self.subTest(stage=plan.stage):
                self.check_payload(plan)

    def check_payload(self, plan):
        api = Mock()
        session = Mock()
        pkg = api.package.Package.return_value
        pkg.version = plan.source
        api.flow.update_problems.return_value = []
        api.package.file_name.return_value = plan.source + "-r1_bvN.tar.xz"
        with TemporaryDirectory() as tmp, patch.object(trial, "pinned"), \
                patch.object(trial.checks, "inspect_super") as inspect:
            pkg.folder = tmp
            archive = Path(tmp) / api.package.file_name.return_value
            (Path(tmp) / "super.img").write_bytes(b"fixture")
            for system, product in [("b" * 64, trial.checks.ARTWORK), ("a" * 64, "bad")]:
                inspect.return_value = (b"", {"system": (1, system, ""), "product": (1, product, "")})
                with self.assertRaisesRegex(ValueError, f"stage {plan.stage} payload"):
                    trial.apply(api, session, archive, "c" * 64, plan.source, tmp, plan, "a" * 64)
            session.install.assert_not_called()

    def test_unpinned_simulation_source_rejected(self):
        with patch.object(trial, "SIMDATA", Path(__file__)), self.assertRaisesRegex(ValueError, "simulation"):
            trial.simdata(Mock())


if __name__ == "__main__":
    unittest.main()
