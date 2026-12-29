import csv
import unittest

from bench.power import burst
from bench.power.ambient import HEADER, Sample


def fixture(extra=100, late=0):
    """Simulated discharge at 4 V with drift, startup, metering and a shutdown tail."""
    data = [HEADER]
    events = ["ms,block,event"]
    charge = 900000
    for ms in range(0, 1_530_001, 100):
        # A linear baseline should cancel between symmetrically placed windows.
        ua = -150000 - ms // 100
        cycle, offset = divmod(ms - 30_000, 300_000)
        block = min(5, cycle + 1)
        signal = ""
        mode = "idle"
        if ms < 30_000:
            mode = "warm"
        elif 150000 <= offset < 152000:
            mode = "burst"
            ua -= extra * 1000
            if offset < 150200:
                ua -= 100000  # startup at +100 mA for 200 ms
            if offset >= 150400:
                signal = "1.2E-2"
            if offset == 150000:
                for name, delay in [("request", 10), ("opened", 160), ("first", 400),
                                    ("close", 2010), ("closed", 2550)]:
                    events.append(f"{ms + delay},{block},{name}")
        elif 154000 <= offset < 155000:
            ua -= 50000  # shutdown tail at +50 mA for 1 s
        elif 165000 <= offset < 166000:
            ua -= late * 1000
        elif offset % 60_000 in range(30_000, 32_000):
            mode = "sham"
        data.append(f"{ms},{block},{mode},{signal},{ua},{round(charge)},4000,290,0,83,0")
        charge += ua / 36000
    return "\n".join(data) + "\n", "\n".join(events) + "\n"


def change(text, ms, col, value):
    target = "\n" + str(ms) + ","
    head, tail = text.split(target, 1)
    line, rest = tail.split("\n", 1)
    fields = line.split(",")
    fields[col - 1] = value
    return head + target + ",".join(fields) + "\n" + rest


class BurstTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trace, cls.events = fixture()

    def test_primary_includes_startup_and_shutdown(self):
        r = burst.analyze(self.trace, self.events)
        self.assertEqual(r["samples"], 15301)
        self.assertEqual(r["issues"], [])
        self.assertEqual(r["request_spacing_ms"], [300000] * 4)
        self.assertEqual(r["counter"]["status"], "consistent_within_20_percent")
        self.assertEqual(len(r["cycles"]), 5)
        for cycle in r["cycles"]:
            self.assertEqual(cycle["first_signal_ms"], 390)
            self.assertEqual(cycle["request_until_close_ms"], 2000)
            self.assertEqual(cycle["close_until_closed_ms"], 540)
            self.assertEqual(cycle["signal_count"], 16)
            # 4 V * (20 mA s startup + 200 mA s stream + 50 mA s tail)
            self.assertAlmostEqual(cycle["extra_mj"], 1080)
            self.assertAlmostEqual(cycle["extra_mw"], 3.6)
            self.assertAlmostEqual(cycle["extra_mah_per_hour"], 0.9)
            for key in ("pre_mj", "late_mj", "placebo_mj"):
                self.assertAlmostEqual(cycle[key], 0)
        self.assertAlmostEqual(r["metrics"]["extra_mj"]["mean"], 1080)
        self.assertAlmostEqual(sum(r["mean_phase_mj"].values()), 1080)
        self.assertAlmostEqual(r["mean_phase_mj"]["after_close"], 200)
        for cycle in r["cycles"]:
            self.assertAlmostEqual(sum(cycle["phase_mj"].values()), cycle["extra_mj"])
        self.assertAlmostEqual(r["measured_mean_mw"], 4 * (150 + 7.8) + 3.6)
        self.assertAlmostEqual(r["measured_mwh"], r["measured_mean_mw"] * 1500 / 3600)

    def test_late_cost_and_negative_differences_survive(self):
        r = burst.analyze(*fixture(extra=-40, late=100))
        m = r["metrics"]
        self.assertAlmostEqual(m["extra_mj"]["mean"], -40)
        self.assertAlmostEqual(m["tail_5s_mj"]["mean"], -40)
        self.assertAlmostEqual(m["late_mj"]["mean"], 400)
        self.assertAlmostEqual(m["tail_20s_mj"]["mean"], 360)
        self.assertTrue(any("late-window" in i for i in r["issues"]))

    def test_asymmetric_jitter_clipping_and_hold_sensitivity(self):
        rows = [Sample(ms, 1, "idle", None, -ms * 1000, None, 4000, 240, 0, 80, 0)
                for ms in [0, 100, 400, 550]]
        trace = burst.Trace(rows)
        # I(t) = t mA with t in ms. Exact integral over 50..500 ms.
        self.assertAlmostEqual(trace.window(50, 500)["mas"], 275 * 0.45)
        self.assertAlmostEqual(trace.window(50, 500)["mj"], 4 * 275 * 0.45)
        self.assertEqual(trace.window(50, 500)["max_gap_ms"], 300)
        self.assertAlmostEqual(trace.window(50, 500, 0)["mas"], 70)
        self.assertAlmostEqual(trace.window(50, 500, 1)["mas"], 180)
        with self.assertRaises(ValueError):
            trace.window(0, 600)

    def test_gap_reversal_missing_counter_and_outlier(self):
        data = change(self.trace, 180000, 5, "")
        data = change(data, 180200, 5, "1000000")
        data = change(data, 180300, 4, "-9000000")
        data = "\n".join(line for line in data.splitlines()
                         if line.startswith("ms,") or not 182100 <= int(line.split(",", 1)[0]) <= 182400)
        r = burst.analyze(data, self.events)
        self.assertEqual(r["counter"]["status"], "partial")
        self.assertEqual(r["counter"]["increases"], 1)
        self.assertEqual(r["cycles"][0]["active_max_gap_ms"], 500)
        self.assertGreater(r["metrics"]["extra_mj"]["sd"], 0)
        self.assertTrue(any("primary measurement" in i for i in r["issues"]))

    def test_rejects_incomplete_or_corrupted_readings(self):
        for col, value in [(1, "4"), (2, "sham"), (3, "nan"), (3, "1e999"),
                           (4, "1"), (4, ""), (4, "-2147483648"), (5, "-300"),
                           (6, "1000"), (7, "420"), (8, "1"), (9, "12"), (10, "2")]:
            with self.subTest(col=col, value=value), self.assertRaises(ValueError):
                burst.analyze(change(self.trace, 180500, col, value), self.events)
        for text in (change(self.trace, 120100, 3, "1.2"), self.trace[:-120],
                     self.trace.replace("\n30000,", "\n29900,", 1), self.trace + self.trace,
                     " " * (burst.LIMIT + 1), self.trace.replace("ms,", "sec,", 1)):
            with self.assertRaises((ValueError, csv.Error)):
                burst.analyze(text, self.events)

    def test_rejects_timing_or_event_mismatches(self):
        rows = list(burst._samples(self.trace))
        for events in [self.events[:-22], self.events + "1515000,5,closed\n",
                       self.events.replace("180010,1,request", "180010,2,request"),
                       self.events.replace("180400,1,first", "180900,1,first"),
                       self.events.replace("182010,1,close", "181001,1,close"),
                       self.events.replace("182550,1,closed", "199000,1,closed"),
                       self.events.replace("opened", "first")]:
            with self.assertRaises(ValueError):
                burst._events(events, rows)
