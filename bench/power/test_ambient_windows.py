import unittest

from bench.power.ambient_windows import evaluate
from bench.power.test_ambient_compare import trial, replace


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.half = trial(200, 60)
        self.full = trial(400, 100, room=15, bright=45)

    def test_no_remainders_or_overlap(self):
        result = evaluate(self.half, self.full)
        self.assertEqual(result["status"], "exploratory")
        for seconds, count in [(1, 17), (2, 8), (3, 5), (5, 3)]:
            self.assertEqual(result["window_seconds"][str(seconds)], dict(
                low_windows=count * 8, bright_windows=count * 4,
                false_bright=0, missed_bright=0))

    def test_early_contamination_retained_in_protocol_window(self):
        # One sustained burst misclassifies one room window. A late slice
        # alone would miss it and give unwarranted confidence.
        full = replace(self.full, 3, "49", lambda f: 63_000 <= int(f[0]) < 66_000)
        result = evaluate(self.half, full)
        self.assertEqual(result["window_seconds"]["3"]["false_bright"], 1)
        self.assertFalse(result["raw_after_seconds"]["3"]["separated"])
        self.assertTrue(result["raw_after_seconds"]["10"]["separated"])

    def test_no_separable_training_set(self):
        self.assertEqual(evaluate(trial(200, 60, room=55), self.full)["status"],
                         "training_medians_not_separated")

    def test_incomplete_short_window_is_rejected(self):
        full = replace(self.full, 3, "", lambda f: 63_000 <= int(f[0]) < 64_000)
        with self.assertRaises(ValueError):
            evaluate(self.half, full)
