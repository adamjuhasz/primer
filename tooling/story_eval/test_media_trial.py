import csv
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from tooling.story_eval import media_trial as trial


class MediaTrialTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.branch = ("Pip", trial.story.PIP_OPENING, "more bears", b"fixture")
        self.model = trial.writers.MODELS[0]
        page = trial.story.PIP_OPENING
        self.accepted = dict(page=page, speech=trial.story.script(page), usd="0.002", seconds=2)
        self.reject = dict(rejected=True, usd="0.001", seconds=1)
        self.contract = Mock()

    def test_scene_and_hero_preserved(self):
        for hero in ("Pip", "Maple", "Moss"):
            scene = f"{hero} holds a bright apple"
            body = json.loads(trial.image_request(hero, scene, b"fixture"))
            self.assertIn(scene, body["prompt"])
            self.assertIn(f"{hero}'s character design", body["prompt"])
            self.assertEqual(body["resolution"], "768")
            self.assertEqual(body["provider"]["only"], ["black-forest-labs"])
        self.assertNotIn("idea", trial.spec("Moss", {}, None))

    def test_only_settled_rejection_retries(self):
        for i, first in enumerate((dict(error="TimeoutError"), dict(rejected=True), self.reject)):
            with patch.object(trial.writers, "attempt", side_effect=[first, self.accepted]) as writer, \
                 patch.object(trial.live, "call") as draw, patch.object(trial.story, "speak") as speak:
                trial.pipeline(self.root / f"P{i}", i, self.model, self.branch, self.contract)
                self.assertEqual(writer.call_count, 2 if i == 2 else 1)
                self.assertEqual(draw.call_count, int(i == 2))
                self.assertEqual(speak.call_count, int(i == 2))
                self.assertTrue(writer.call_args.kwargs["craft"])
                self.assertEqual(writer.call_args.args[2]["retry"], i == 2)

    def test_changed_source_prevents_dispatch(self):
        with patch.object(trial, "BASE", self.root):
            path = self.root / next(iter(trial.PINS))
            path.parent.mkdir()
            path.write_bytes(b"altered")
            with self.assertRaises(ValueError):
                trial.branches()

    def test_fresh_directory_and_unique_clip_numbers(self):
        root = self.root / "run"
        with patch.object(trial, "ROOT", root), patch.object(trial, "branches", return_value=[self.branch]*3), \
             patch.object(trial.router, "api_key"), patch.object(trial.writers, "request"), \
             patch.object(trial.writers, "attempt", return_value=self.accepted), \
             patch.object(trial.live, "call"), patch.object(trial.story, "speak") as speak:
            before = trial.story.ROOT
            self.contract.return_value = {"request": {}}
            with self.assertRaises(ValueError):
                trial.run([self.model]*2, self.contract)
            trial.run([self.model], self.contract)
            self.assertEqual(sorted(c.args[0] for c in speak.call_args_list), [1, 2, 3])
            self.assertEqual(trial.story.ROOT, before)
            with self.assertRaises(FileExistsError):
                trial.run([self.model], self.contract)
            self.assertEqual(speak.call_count, 3)

    def test_partial_offline_report_and_image_hash(self):
        folder = self.root / "P01"
        folder.mkdir()
        trial.router.write(folder / "status.json", dict(number=1, model=self.model, hero="Pip", idea="more bears"))
        trial.router.write(folder / "writer-0.json", self.accepted)
        trial.router.write(self.root / "voice-1.json", dict(reserved="0.10"))
        buffer = io.BytesIO()
        Image.new("RGB", (12, 16)).save(buffer, format="JPEG")
        data = buffer.getvalue()
        (folder / "draw.jpg").write_bytes(data)
        trial.router.write(folder / "call-draw.json", dict(image=hashlib.sha256(data).hexdigest(),
                                                          seconds=5, cost="0.008"))
        with patch.object(trial, "ROOT", self.root):
            trial.report()
            with (self.root / "pages.csv").open() as stream:
                row, = csv.DictReader(stream)
            self.assertEqual(row["status"], "running")
            self.assertEqual(row["unresolved_usd"], "0.10")
            self.assertTrue((self.root / "Pip.jpg").is_file())
            (folder / "draw.jpg").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                trial.report()
