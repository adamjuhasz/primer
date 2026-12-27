import unittest
from collections import Counter
from statistics import mean

from handheld_cases import cases


class HandheldCases(unittest.TestCase):
    def test_replay_and_coverage(self):
        attempts = cases()
        self.assertEqual(attempts, cases())
        self.assertNotEqual(attempts, cases(seed=1))
        self.assertEqual(len(attempts), 1000)
        self.assertEqual(Counter(label for label, _ in attempts), {
            "back_left": 100, "back_right": 100,
            "diagonal_left": 100, "diagonal_right": 100,
            "switch_left": 100, "switch_right": 100,
            "notification_shade": 200, "quick_settings": 100, "home": 100,
        })

    def test_swipe_geometry_and_timing(self):
        durations = []
        for label, swipes in cases():
            self.assertIsInstance(swipes, tuple)
            self.assertEqual(len(swipes), 2 if label == "quick_settings" else 1)
            for swipe in swipes:
                self.assertIsInstance(swipe, tuple)
                self.assertTrue(all(value.isascii() and value.isdecimal() for value in swipe))
                x, y, end_x, end_y, ms = map(int, swipe)
                self.assertTrue(0 <= x < 480 and 0 <= end_x < 480)
                self.assertTrue(0 <= y < 640 and 0 <= end_y < 640)
                self.assertGreaterEqual(max(abs(end_x - x), abs(end_y - y)), 100)
                self.assertTrue(100 <= ms <= 300)
                durations.append(ms)
                if label in ("notification_shade", "quick_settings"):
                    self.assertTrue(y <= 12 and end_y > y)
                elif label == "home":
                    self.assertTrue(y >= 627 and end_y < y)
                else:
                    if label.endswith("_left"):
                        self.assertTrue(x <= 12 and end_x > x)
                    else:
                        self.assertTrue(x >= 467 and end_x < x)
                    if label.startswith("switch"):
                        self.assertGreaterEqual(y, 627)
                    if label.startswith("diagonal"):
                        self.assertGreaterEqual(abs(end_y - y), 90)
        self.assertAlmostEqual(mean(durations), 200, delta=10)
        self.assertGreater(len(set(durations)), 100)
