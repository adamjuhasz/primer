import base64
from decimal import Decimal
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

import live
from review import crops


class LiveTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = patch.object(live, "ROOT", Path(temp.name))
        root.start()
        self.addCleanup(root.stop)
        buffer = io.BytesIO()
        Image.new("RGB", (8, 8)).save(buffer, format="JPEG")
        self.reply = dict(usage={"cost": 0.008},
                          data=[{"b64_json": base64.b64encode(buffer.getvalue()).decode()}])

    def test_receipt_reuse_and_input_binding(self):
        raw = live.call("one", b"request", lambda _: self.reply)
        self.assertEqual(raw, live.call("one", b"request", self.fail))
        with self.assertRaises(RuntimeError):
            live.call("one", b"changed", self.fail)

    def test_uncertain_billing_blocks_next_attempt(self):
        with self.assertRaises(TimeoutError):
            live.call("one", b"request", lambda _: self.timeout())
        for name in ("one", "two"):
            with self.assertRaises(RuntimeError):
                live.call(name, b"request", self.fail)

    def timeout(self):
        raise TimeoutError()

    def test_budget_before_dispatch(self):
        with patch.object(live, "BUDGET", Decimal("0.19")):
            with self.assertRaises(RuntimeError):
                live.call("one", b"request", self.fail)

    def test_odd_dimension_crops_preserve_every_pixel(self):
        source = Image.new("RGB", (7, 9))
        for x in range(7):
            for y in range(9):
                source.putpixel((x, y), (x, y, 0))
        tiles = crops(source)
        self.assertEqual([tile.getpixel((0, 0)) for tile in tiles],
                         [(0, 0, 0), (3, 0, 0), (0, 4, 0), (3, 4, 0)])
        self.assertEqual(sum(t.width * t.height for t in tiles), 63)


if __name__ == "__main__":
    unittest.main()
