import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from tooling.batch_eval import continuity as run


def sample():
    image = Image.new("RGB", (101, 125), "blue")
    image.paste("red", (50, 62, 101, 125))
    out = io.BytesIO()
    image.save(out, format="JPEG")
    return out.getvalue()


class ContinuityTest(unittest.TestCase):
    def test_only_bottom_right_keeps_odd_remainder_and_native_resolution(self):
        raw = sample()
        self.assertEqual(raw, run.reference("whole", raw))
        with Image.open(io.BytesIO(run.reference("last", raw))) as picture:
            self.assertEqual((51, 63), picture.size)
            self.assertGreater(picture.getpixel((25, 30))[0], 220)
        with self.assertRaises(ValueError):
            run.reference("unknown", raw)

    def test_paired_anchors_and_independent_third_handoff(self):
        for name, _, _ in run.baseline.MODELS:
            for stage, slot in [("first", 8), ("matched", 12)]:
                a, b = (run.source(stage, name, arm) for arm in run.ARMS)
                self.assertEqual(a, b)
                self.assertEqual(a, (run.baseline.ROOT, f"{name}-{slot-4}", slot))
            for arm in run.ARMS:
                self.assertEqual((run.ROOT / "first", f"{name}-{arm}", 12),
                                 run.source("chain", name, arm))

    def test_stale_or_absent_receipt_never_starts_a_new_call(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"a.jpg").write_bytes(sample())
            for record in [{"error": "Timeout"}, {"image": "old"}]:
                (root/"call-a.json").write_text(json.dumps(record))
                with self.assertRaises(ValueError):
                    run.read(root, "a")
            with patch.object(run, "ROOT", root), patch.object(run.router, 'api_key'), \
                 patch.object(run.live, 'call') as call:
                with self.assertRaises(FileExistsError):
                    run.trial()
                call.assert_not_called()
