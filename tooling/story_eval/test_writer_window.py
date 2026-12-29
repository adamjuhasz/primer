from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from tooling.story_eval import writer_window as w


class WindowTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "window"
        self.model = w.MODELS[0]
        self.page = w.story.OPENING
        self.accept = dict(usd="0.001", page=self.page, speech=w.story.script(self.page))
        self.fixture = Mock(return_value=dict(request={}))

    def test_failed_writer_cannot_trigger_media_or_uncertain_retry(self):
        with patch.object(w.writers, "attempt", return_value=dict(error="HTTP 429")) as plan, \
             patch.object(w.story, "speak") as voice, patch.object(w.live, "call") as draw:
            w.window(self.root, self.model, b"anchor", self.fixture)
            self.assertEqual(plan.call_count, 1)
            self.assertFalse(voice.called or draw.called)
            self.assertFalse(w.media.receipt(self.root / "status.json")["complete"])
            with self.assertRaises(FileExistsError):
                w.window(self.root, self.model, b"anchor", self.fixture)

    def test_anchor_advances_and_only_first_page_carries_idea(self):
        with patch.object(w.writers, "attempt", side_effect=[dict(rejected=True, usd="0.01")] + [self.accept]*10) as writer, \
             patch.object(w.story, "speak") as voice, patch.object(w.live, "call", return_value=b"pic") as draw:
            w.window(self.root, self.model, b"anchor", self.fixture)
        self.assertTrue(w.media.receipt(self.root / "status.json")["complete"])
        self.assertEqual((writer.call_count, voice.call_count, draw.call_count), (11, 10, 10))
        for i, call in enumerate(writer.call_args_list):
            self.assertEqual(call.args[2].get("idea"), w.IDEA if i < 2 else None)
            self.assertEqual(call.args[2]["retry"], i == 1)
        for i in range(1, 11):
            ref = w.media.receipt(self.root / f"page-{i:02}/reference.json")
            self.assertIn(ref["anchor"], range(max(0, i-3), i))

    def test_reject_unbounded_run(self):
        with patch.object(w, "MODELS", w.writers.MODELS):
            with self.assertRaises(ValueError):
                w.run(self.fixture)

    def test_report_counts_failed_pages_without_fast_or_free_credit(self):
        from tooling.story_eval import window_report
        paid = dict(model="fixture", attempts="1", writer_usd="0.002", image_usd="0.008",
                    speech_estimate_usd="0.003", unresolved_usd="0", complete=1, duration_s=3)
        failed = dict(paid, complete=0, image_usd="0", speech_estimate_usd="0", unresolved_usd="0.20")
        stats = window_report.summarize([paid, failed])
        self.assertEqual(stats["per_page_usd"], w.Decimal("0.015"))
        self.assertEqual(stats["unresolved_usd"], w.Decimal("0.20"))
        self.assertIsNone(stats["ten_s"])
        self.assertIsNone(window_report.summarize([failed])["per_page_usd"])

    def test_report_uses_last_media_receipt_and_prefix(self):
        from tooling.story_eval import window_report
        stats = window_report.summarize([
            dict(model="fixture", page=n, attempts="1", writer_usd="0.002", image_usd="0.008",
                 speech_estimate_usd="0.003", unresolved_usd="0", complete=1, duration_s=3,
                 plan_start_s=n-1, plan_end_s=n, voice_end_s=11 if n == 2 else n+1, draw_end_s=n+3)
            for n in range(1, 11)])
        self.assertEqual(stats["first_s"], 4)
        self.assertEqual(stats["five_s"], 11)
        self.assertEqual(stats["ten_s"], 13)
        self.assertEqual(stats["waits"], 1)
        self.assertEqual(stats["waits_with_two_ready"], 0)
