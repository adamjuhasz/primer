import unittest
from pathlib import Path
from collections import Counter

from bench.replay.workload import actions
from model import model
from traces import parse, percentiles


class Power(unittest.TestCase):
    def test_golden(self):
        for current, days in ((28, 1.10), (8, 3.17), (2, 7.27)):
            result = model(idle_ma=current)
            self.assertAlmostEqual(result["days"], days, places=2)
        for target, ceiling in ((3, 8.60), (5, 4.11), (7, 2.18)):
            self.assertAlmostEqual(result[f"max_idle_ma_{target}d"], ceiling, places=2)

    def test_modes(self):
        self.assertEqual(model(capacity=500)["days"], model()["days"] / 2)
        self.assertEqual(model(active_h=1, sync_h=1, sync_ma=100, wake_h=1, wake_ma=10)
                         ["daily_mah"], 250 + 100 + 10 + 21 * 8)
        self.assertEqual(model(sync_h=1, sync_ma=200, charging_only=True), model(sync_ma=200))
        self.assertIsNone(model(idle_ma=0, active_ma=0)["days"])
        self.assertTrue(model(idle_ma=0, active_ma=0)["zero_draw"])

    def test_invalid(self):
        for args in (dict(active_h=-1), dict(active_h=24, wake_h=1), dict(usable=0),
                     dict(usable=1.1), dict(idle_ma=float("nan")), dict(sync_ma=float("inf")),
                     dict(capacity=0), dict(wake_ma=-1)):
            with self.assertRaises(ValueError):
                model(**args)

    def test_model_boundaries(self):
        full = model(active_h=23.9, sync_h=0.1, sync_ma=50)
        self.assertEqual(full["idle_h"], 0)
        self.assertIsNone(full["max_idle_ma_3d"])
        self.assertIsNone(model(active_h=2)["max_idle_ma_3d"])
        for args in (dict(capacity=10**400), dict(idle_ma=1e308), dict(active_h=1e308),
                     dict(capacity=5e-324, usable=0.5), dict(active_ma=5e-324),
                     dict(capacity=1e308, idle_ma=0, active_ma=1e-100),
                     dict(usable=True), dict(charging_only=1), dict(sync_h=-1, charging_only=True)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                model(**args)

    def test_percentiles(self):
        self.assertEqual(percentiles(list(range(200, 0, -1))),
                         dict(count=200, p50_ms=100, p95_ms=190, p99_ms=198))
        self.assertEqual(percentiles([1.5])["p99_ms"], 1.5)
        for invalid in ([], [-1], [float("inf")], [float("nan")], [True], [10**400]):
            with self.assertRaises(ValueError):
                percentiles(invalid)

    def test_synthetic(self):
        data = Path("fixtures/traces/synthetic.txt").read_text()
        report = parse(data)
        self.assertEqual(report["current_ua"], -8000)
        self.assertEqual(report["charge_uah"], 750000)
        self.assertEqual(report["suspend_entry"], 1)
        self.assertEqual(report["transition"]["p95_ms"], 48)
        for invalid in ("", "Current: -10 mA", "Charge counter: 12",
                        data.replace("USB powered: false", "USB powered: true"),
                        data.replace("negative=discharge", "positive=discharge"),
                        data.replace("-8000", "8000"), data + "level: 1"):
            with self.assertRaises(ValueError):
                parse(invalid)

    def test_workload(self):
        counts = Counter(actions())
        self.assertEqual(counts["cold_start"], 30)
        self.assertEqual(counts["sleep"], 100)
        self.assertEqual(counts["wake"], 100)
        self.assertEqual(counts["wheel_next"] + counts["wheel_previous"], 200)

    def test_ambiguous_units_and_supply(self):
        data = Path("fixtures/traces/synthetic.txt").read_text()
        for source in ("USB", "AC", "Wireless", "Dock"):
            line = f"{source} powered: false"
            for replacement in ("", line.replace("false", "true"), line + "\n" + line):
                with self.subTest(source=source, state=replacement), self.assertRaises(ValueError):
                    parse(data.replace(line, replacement))
        self.assertEqual(parse(data.replace("-8000", "0"))["current_ua"], 0)
        for invalid in ("level: 101", "level: ７", "transition_ms: -1", "transition_ms: NaN",
                        "transition_ms: 1e-8", "transition_ms: " + "9" * 5000,
                        "Charge counter: -1 uAh", "Charge counter: 100 mAh",
                        "Charge counter: 9223372036854775808 uAh",
                        "Estimated power use (mA): 5", data.replace(" uA ", " mA "),
                        data.replace(" (negative=discharge)", ""), data.replace("-8000", "+8000"),
                        "#" * (1024 * 1024) + "\nlevel: 10"):
            with self.assertRaises(ValueError):
                parse(invalid)
