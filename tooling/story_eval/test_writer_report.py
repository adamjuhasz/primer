"""Offline report and picnic recall checks with synthetic fixtures."""
from decimal import Decimal
import json
from pathlib import Path
import tempfile
import unittest

from tooling.story_eval import writer_endurance as endurance
from tooling.story_eval import writer_report as report


class RecallTests(unittest.TestCase):
    def setUp(self):
        self.history = [dict(illustration="Moss watches", lines=[dict(text="Look!")],
                             memory={"remember": ""}) for _ in range(19)]

    def test_partial_story_has_no_recall_result(self):
        self.assertEqual(endurance.summarize(self.history[:18]), ("partial", "", "", ""))

    def test_words_and_possessives_but_not_substrings(self):
        self.history[17]["memory"]["remember"] = "A dotted mousetrap"
        self.history[18]["illustration"] = "Dotted greenish feathers on that"
        self.assertEqual(endurance.summarize(self.history), ("neither", False, False, False))
        self.history[17]["memory"]["remember"] = "Dot’s hat"
        self.history[18]["illustration"] = "DOT's green feathered hat"
        self.assertEqual(endurance.summarize(self.history), ("memory", True, True, True))

    def test_preceding_five_pages_take_priority_over_notes(self):
        self.history[12]["illustration"] = "Dot waves"
        self.history[17]["memory"]["remember"] = "A mouse"
        self.history[18]["lines"][0]["text"] = "Dot, look at your green hat with a feather!"
        self.assertEqual(endurance.summarize(self.history), ("memory", True, False, False))
        self.history[13]["lines"][0]["text"] = "Hello, mouse!"
        self.history[18]["illustration"] = "Moss sees a green hat with a feather"
        self.assertEqual(endurance.summarize(self.history), ("recent", True, True, True))


class ReportTests(unittest.TestCase):
    def test_reported_charges_include_upstream_once_and_preserve_uncertainty(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for index, row in enumerate((
                dict(seconds=1, usd="0.013", upstream_usd="0.010"),
                dict(seconds=2, usd="0.002", error="FailedValidation"),
                dict(error="TimeoutError"),
            )):
                (root / f"call-{index}.json").write_text(json.dumps(dict(row, reserved="0.04")))
            self.assertEqual(report.paid(root, "call-*.json"), dict(
                calls=3, reported=Decimal("0.015"), upstream=Decimal("0.010"),
                uncertain=Decimal("0.04")))
            (root / "call-3.json").write_text('{"reserved":"0.04"}')
            with self.assertRaises(ValueError):
                report.paid(root, "call-*.json")

    def test_cold_media_excludes_failed_latency_but_counts_settled_spend(self):
        row = dict(status="complete", wall_s="10", writer_s="3", image_s="7", speech_s="2",
                   writer_usd="0.001", image_usd="0.008", speech_estimate_usd="0.004")
        failed = dict(status="Rejected", writer_usd="0.003", image_usd="", speech_estimate_usd="")
        stats = report.cold([row, dict(row, wall_s="12"), failed])
        self.assertEqual(stats["live_pages"], 2)
        self.assertEqual(stats["live_attempts"], 3)
        self.assertEqual(stats["live_wall_s"], 11)
        self.assertEqual(stats["live_cost_usd"], Decimal("0.0145"))
        self.assertEqual(report.cold([failed]), dict(live_pages=0, live_attempts=1))

    def test_csv_round_trip_preserves_blank_fields_and_precision(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "summary.csv"
            report.save(path, [dict(model="sample", cost=Decimal("0.00123456789"),
                                    elapsed=1.234567, missing=None)])
            self.assertEqual(report.read(path), [dict(model="sample", cost="0.001234567890",
                                                     elapsed="1.234567", missing="")])
