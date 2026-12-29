import base64
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from tooling.batch_eval import refill_sheets as sheets


class RefillSheetTests(unittest.TestCase):
    def test_matched_prompts_and_references(self):
        scenes = [f"scene {i}".encode() for i in range(4, 16)]
        refs = {i: f"reference {i}".encode() for i in sheets.ANCHORS}
        with patch.object(sheets, "inputs", return_value=(scenes, refs)):
            for start, ref in refs.items():
                prompts = set()
                for _, model, route in sheets.MODELS:
                    body = json.loads(sheets.request(model, route, start, ref))
                    prompts.add(body["prompt"])
                    self.assertEqual(body["provider"]["only"], [route])
                    self.assertFalse(body["provider"]["allow_fallbacks"])
                    self.assertEqual(body["resolution"], "2K")
                    self.assertEqual(body["aspect_ratio"], "3:4")
                    url = body["input_references"][0]["image_url"]["url"]
                    self.assertEqual(base64.b64decode(url.split(",")[1]), ref)
                self.assertEqual(len(prompts), 1)
                prompt = prompts.pop()
                for scene in scenes:
                    self.assertEqual(scene.decode() + "." in prompt,
                                     scene in scenes[start-4:start])

    def test_reject_changed_scenes(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(sheets, "SOURCE", Path(folder)):
            for i in range(4, 16):
                (Path(folder) / f"{i}-scene").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                sheets.inputs()

    def test_midpoint_cuts_and_odd_dimensions(self):
        buffer = io.BytesIO()
        Image.new("RGB", (15, 19)).save(buffer, format="JPEG")
        with tempfile.TemporaryDirectory() as folder, patch.object(sheets, "ROOT", Path(folder)):
            result = sheets.split("test", buffer.getvalue())
            self.assertEqual(result["cells"], [(7, 9), (8, 9), (7, 10), (8, 10)])
            self.assertEqual(len(list(Path(folder).glob("*.jpg"))), 4)

    def test_fresh_ledger_and_no_retry(self):
        refs = {i: b"test" for i in sheets.ANCHORS}
        with tempfile.TemporaryDirectory() as folder, patch.object(sheets, "ROOT", Path(folder) / "trial"), \
             patch.object(sheets, "inputs", return_value=([b"scene"] * 12, refs)), \
             patch.object(sheets.router, "api_key"), patch.object(sheets.live, "RESERVE"), \
             patch.object(sheets.live, "BUDGET"), patch.object(sheets.live, "call", side_effect=TimeoutError) as call:
            with self.assertRaises(TimeoutError):
                sheets.run()
            self.assertEqual(call.call_count, 3)
            with self.assertRaises(FileExistsError):
                sheets.run()
            self.assertEqual(call.call_count, 3)
