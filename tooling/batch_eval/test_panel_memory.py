import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
from tooling.batch_eval import panel_memory as experiment


class PanelMemoryTests(unittest.TestCase):
    def test_balanced_placement_and_matched_reference(self):
        for column in zip(*experiment.ORDERS):
            self.assertEqual(sorted(column), list(range(4)))
        source = Image.new("RGB", (65, 81))
        for i in range(4):
            x, y = i % 2 * 32, i // 2 * 40
            source.paste((50*i,)*3, (x, y, x+32, y+40))
        for order in experiment.ORDERS:
            refs = experiment.variants(source, order)
            with Image.open(io.BytesIO(refs["sheet"])) as full, Image.open(io.BytesIO(refs["crop"])) as crop:
                self.assertEqual(full.size, (64, 80))
                self.assertEqual(crop.size, (32, 40))
                self.assertEqual(full.crop((32, 40, 64, 80)).tobytes(), crop.tobytes())
                self.assertAlmostEqual(crop.getpixel((16, 20))[0], 50*order[-1], delta=1)

    def test_prompt_and_route(self):
        for name in experiment.SOURCES:
            body = json.loads(experiment.request(name, b"fixture"))
            self.assertEqual(len(body["input_references"]), 1)
            self.assertEqual(body["prompt"], experiment.PROMPT)
            for item in ("umbrella", "boat", "kite", "firefly"):
                self.assertNotIn(item, body["prompt"].lower())
            self.assertEqual((body["output_format"], body["resolution"], body["n"]), ("jpeg", "2K", 1))
            self.assertFalse(body["provider"]["allow_fallbacks"])
            self.assertEqual(body["provider"]["data_collection"], "deny")

    def test_one_shot_and_ceiling(self):
        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(experiment, "ROOT", Path(tmp)/"out"),
              patch.object(experiment.router, "api_key"),
              patch.object(experiment, "sheet", return_value=Image.new("RGB", (64, 80))),
              patch("builtins.print"),
              patch.object(experiment.live, "call") as send):
            def check_limits(*args, **kwargs):
                self.assertEqual(experiment.live.RESERVE * 24, 6)
                self.assertEqual(experiment.live.BUDGET * 3, 6)
            send.side_effect = check_limits
            experiment.run()
            with self.assertRaises(FileExistsError):
                experiment.run()
            self.assertEqual(send.call_count, 24)
