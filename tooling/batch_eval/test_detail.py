"""No network. Exercise both trial drivers with a private temporary ledger."""
import base64
from contextlib import ExitStack
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import Mock, patch

from PIL import Image

from tooling.batch_eval import audit, detail, live, sequence


class DetailTests(TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.reference = b"synthetic fixture"
        (self.root / "opening.jpg").write_bytes(self.reference)
        stack.enter_context(patch.object(live, "ROOT", self.root))
        for module in (detail, sequence):
            stack.enter_context(patch.object(module, "OUT", self.root / module.__name__.split(".")[-1]))
        stack.enter_context(patch("builtins.print"))
        self.transport = Mock(side_effect=AssertionError("Unexpected dispatch"))
        real_call = live.call
        stack.enter_context(patch.object(live, "call", side_effect=lambda *args, **kwargs:
                                       real_call(*args, post=self.transport, **kwargs)))

    def approve_fixture(self, module):
        # Stub only the driver's opening pin. The ledger still computes real request and image hashes.
        pin = Mock()
        pin.sha256.return_value.hexdigest.return_value = (
            "b98b7beddf60bdca3e482b1dc58d26fe05632e59a282f87b31d9d072f01c96a1")
        return patch.object(module, "hashlib", pin)

    def test_matched_variants_and_prompts(self):
        jobs = list(detail.requests(self.reference))
        self.assertEqual(len(jobs), 12)
        self.assertEqual(len({name for name, _ in jobs}), 12)
        self.assertEqual({json.loads(body)["resolution"] for _, body in jobs}, {"768", "1K", "1.5K", "2K", "4K"})
        for _, raw in jobs:
            payload = json.loads(raw)
            self.assertEqual(payload["prompt"], detail.SCENE)
            self.assert_reference(payload)
        self.assertEqual(len(sequence.BEATS), 6)
        self.assertEqual(len(sequence.ROUTES), 5)
        for beat in sequence.BEATS:
            for _, model, size in sequence.ROUTES:
                payload = json.loads(sequence.payload(model, size, beat, self.reference))
                self.assertEqual((payload["model"], payload["resolution"]), (model, size))
                self.assertTrue(payload["prompt"].endswith(beat))
                self.assertIn("Keep only the character design", payload["prompt"])
                self.assertEqual(payload.get("quality"), "low" if "flux-3-1" in model else None)
                self.assert_reference(payload)

    def assert_reference(self, payload):
        self.assertEqual(payload["n"], 1)
        self.assertEqual(payload["aspect_ratio"], "3:4")
        self.assertEqual(payload["output_format"], "jpeg")
        self.assertEqual(payload["provider"]["data_collection"], "deny")
        self.assertFalse(payload["provider"]["allow_fallbacks"])
        ref, = payload["input_references"]
        self.assertEqual(ref["image_url"]["url"], "data:image/jpeg;base64," +
                         base64.b64encode(self.reference).decode())

    def test_reference_and_budget_fail_before_dispatch(self):
        for module in (detail, sequence):
            with self.assertRaises(ValueError):
                module.trial()
            with self.approve_fixture(module), patch.object(live, "RESERVE", Decimal("0.35")):
                with self.assertRaises(ValueError):
                    module.trial()
        self.transport.assert_not_called()

    def test_failed_round_stops_and_uncertain_calls_are_not_reissued(self):
        self.transport.side_effect = TimeoutError
        with self.approve_fixture(sequence):
            with self.assertRaises((TimeoutError, RuntimeError)):
                sequence.trial()
            dispatched = self.transport.call_count
            self.assertTrue(1 <= dispatched <= 5)
            with self.assertRaises((TimeoutError, RuntimeError)):
                sequence.trial()
            self.assertEqual(self.transport.call_count, dispatched)
            self.assertFalse((sequence.OUT / "1").exists())
            receipts = list((sequence.OUT / "0").glob("call-*.json"))
            self.assertEqual(len(receipts), dispatched)
            for path in receipts:
                row = json.loads(path.read_text())
                self.assertEqual(row["reserved"], "0.20")
                self.assertNotIn("image", row)

    def test_completed_trials_reuse_receipts_and_export_exactly_once_per_scene(self):
        data = io.BytesIO()
        Image.new("RGB", (12, 16)).save(data, format="JPEG")
        self.transport.side_effect = None
        self.transport.return_value = dict(usage={"cost": "0.014"},
                                           data=[{"b64_json": base64.b64encode(data.getvalue()).decode()}])
        for module in (detail, sequence):
            with self.approve_fixture(module):
                module.trial()
                module.trial()
        self.assertEqual(self.transport.call_count, 42)
        export = self.root / "evidence.csv"
        with patch.object(audit, "opening_reference", return_value=self.reference):
            audit.export(export)
            self.assertEqual(len(export.read_text().splitlines()), 43)
            before = export.read_bytes()
            (sequence.OUT / "4" / "1.jpg").write_bytes(b"corrupt")
            with self.assertRaises(ValueError):
                audit.export(export)
            self.assertEqual(export.read_bytes(), before)
