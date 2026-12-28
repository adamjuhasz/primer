import unittest

from bench.power.ambient import HEADER, LIMIT, analyze


MODES = "warm static dark room bright static bright room dark static".split()


def trace(modes=MODES, step=200):
    """Synthetic 4 V trace. Each 20 s block adds 10 mA drift, metering adds 120 mA."""
    lines = [HEADER]
    charge = 900000
    for i, mode in enumerate(modes):
        value = {"dark": "0", "room": "1.25", "bright": "4.2e1"}.get(mode, "")
        base = 180 + i * 10 + (120 if value else 0)
        for ms in range(0, 20001, step):
            # Optical values arrive once a second, with a large startup transient.
            signal = ("5000" if ms < 3000 else value) if value and ms % 1000 == 0 else ""
            ma = base + (100 if ms < 3000 else 0) + (1 if ms // step % 2 else -1)
            lines.append(f"{i*20000+ms},{i},{mode},{signal},{-ma*1000},{round(charge)},4000,295,0,87,0")
            if ms < 20000:
                charge -= ma * step / 3600
    return "\n".join(lines) + "\n"


def replace(text, column, value, predicate):
    lines = [HEADER]
    for row in text.splitlines()[1:]:
        fields = row.split(",")
        if predicate(fields):
            fields[column] = value
        lines.append(",".join(fields))
    return "\n".join(lines) + "\n"


class Ambient(unittest.TestCase):
    def test_settling_sparse_signal_repeats_and_drifting_baseline(self):
        result = analyze(trace())
        self.assertEqual(result["issues"], [])
        self.assertEqual(result["signal"], "ordered")
        self.assertEqual(result["counter"]["status"], "consistent_within_20_percent")
        self.assertEqual(len(result["blocks"]), 9)
        dark = result["blocks"][1]
        self.assertEqual(dark["seconds"], 17)
        self.assertEqual(dark["signal_samples"], 18)
        self.assertEqual(dark["median_signal"], 0)
        self.assertAlmostEqual(dark["baseline_ma"], 200)
        self.assertAlmostEqual(dark["ma"], 320)
        for mode, value in (("dark", 0), ("room", 1.25), ("bright", 42)):
            data = result["modes"][mode]
            self.assertEqual(data["signal_medians"], [value, value])
            self.assertAlmostEqual(data["extra_ma"], 120)
            self.assertAlmostEqual(data["extra_mw"], 480)
        self.assertEqual(analyze(trace(MODES[1:]))["signal"], "ordered")

    def test_missing_and_overlapping_signals_do_not_establish_order(self):
        for value, status in (("", "missing"), ("0", "not_separated"), ("43", "not_separated")):
            data = replace(trace(), 3, value, lambda f: f[1] == "3")
            report = analyze(data)
            self.assertEqual(report["signal"], status)
            self.assertAlmostEqual(report["modes"]["room"]["extra_ma"], 120)

    def test_missing_counter_does_not_rescale_power(self):
        for value, which, status in (("", lambda f: f[1] == "3", "partial"),
                                     ("-2147483648", lambda f: True, "missing"),
                                     ("900000", lambda f: True, "flat")):
            report = analyze(replace(trace(), 5, value, which))
            self.assertEqual(report["counter"]["status"], status)
            self.assertIn("counter: " + status, report["issues"])
            self.assertAlmostEqual(report["modes"]["bright"]["extra_ma"], 120)

    def test_missing_current_is_not_interpolated(self):
        report = analyze(replace(trace(), 4, "", lambda f: f[0] == "35000"))
        self.assertIn("block 1: partial current", report["issues"])
        self.assertIsNone(report["blocks"][1]["extra_ma"])
        self.assertIsNone(report["modes"]["room"]["extra_mw"])
        self.assertAlmostEqual(report["blocks"][5]["extra_ma"], 120)
        self.assertEqual(report["signal"], "ordered")

    def test_sample_gaps_flat_current_and_severe_thermal_are_flagged(self):
        self.assertTrue(analyze(trace(step=2000))["issues"])
        for column, value in ((4, "-350000"), (10, "3")):
            report = analyze(replace(trace(), column, value, lambda f: f[1] == "4"))
            self.assertTrue(report["issues"])

    def test_invalid_phases_and_measurements_rejected(self):
        text = trace()
        for bad in ("", "x" * (LIMIT + 1), trace(MODES[:-1]), text.replace("dark", "room", 1),
                    text.replace(",2,dark,", ",3,dark,"), text.replace(",295,0,", ",295,1,"),
                    text.replace("200,0,warm", "0,0,warm"), text.replace("1.25,", "nan,", 1),
                    text.replace("1.25,", "-1,", 1), text.replace("1.25,", "1e999,", 1),
                    replace(text, 4, "300000", lambda f: f[1] == "4"),
                    "\n".join(text.splitlines()[:-40])):
            with self.assertRaises(ValueError):
                analyze(bad)
