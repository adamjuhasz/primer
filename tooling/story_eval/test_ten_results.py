import unittest
from decimal import Decimal
from tooling.story_eval import ten_results as results


class Costs(unittest.TestCase):
    def test_missing_charge_and_no_usable_pages(self):
        entry = results.summarize("x", [dict(seconds=1, error="timeout")], [])
        self.assertEqual(entry["unresolved_max_usd"], Decimal("0.10"))
        self.assertIsNone(entry["writer_per_usable_usd"])
        self.assertIsNone(entry["full_page_est_usd"])

    def test_rejected_second_batch_still_counts_once(self):
        first = dict(usd="0.006", seconds=8, pages=[{}]*10)
        rejected = dict(usd="0.007", seconds=10, error="malformed")
        clips = [dict(voice_est_usd="0.002", duration_s=3, lines=1)] * 10
        entry = results.summarize("x", [first, rejected], clips)
        self.assertEqual(entry["pages"], 10)
        self.assertEqual(entry["full_page_est_usd"], Decimal("0.01130"))
        self.assertEqual(entry["writer_per_usable_usd"], Decimal("0.00130"))
        self.assertRaises(ValueError, results.summarize, "x", [first], clips[:9])
