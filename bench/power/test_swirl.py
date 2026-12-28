import unittest

from bench.power.swirl import HEADER, LIMIT, Sample, analyze, integrate


def trace(deltas=(90,) * 8, counter="normal", step=500, order="ABBABAAB"):
    """Synthetic trace with ±1 mA ripple, a 4 V battery and duplicate boundaries."""
    modes = ["warm", "static"]
    for letter in order:
        modes.extend(("old", "new") if letter == "A" else ("new", "old"))
    modes.append("static")
    lines = [HEADER]
    charge = 900_000
    for i, mode in enumerate(modes):
        ma = 360 if mode == "old" else 360 - deltas[(i-2)//2] if mode == "new" else 180
        for ms in range(0, 20001, step):
            current = -1000 * (ma + (1 if (ms // step) % 2 else -1))
            uah = round(charge - ma * ms / 3600)
            value = dict(normal=uah, flat=900000, coarse=uah // 10000 * 10000,
                         wrong=2*uah, missing="", sentinel=-2147483648)[counter]
            frames = 0 if mode == "static" else ms * 30 // 1000
            lines.append(f"{i*20000+ms},{i},{mode},{frames},{current},{value},4000,300,0,90,0")
        charge -= ma * 20000 / 3600
    return "\n".join(lines) + "\n"


class Swirl(unittest.TestCase):
    def test_elapsed_weighted_trapezoid_uses_instantaneous_power(self):
        def reading(ms, ua, mv):
            return Sample(ms, 0, "warm", 0, ua, None, mv, 300, 0, 90, 0)
        mah, mwh = integrate([reading(0, -100000, 3000), reading(250, -300000, 4000),
                              reading(1000, -200000, 3500)])
        self.assertAlmostEqual(mah, (200 * .25 + 250 * .75) / 3600)
        self.assertAlmostEqual(mwh, (750 * .25 + 950 * .75) / 3600)

    def test_both_balanced_orders_exclude_warm_and_static(self):
        for order in ("ABBABAAB", "ABABABAB", "BABABABA"):
            report = analyze(trace(order=order))
            self.assertEqual(report["result"], "lower_new")
            self.assertAlmostEqual(report["modes"]["static"]["ma"], 180)
            self.assertEqual(report["modes"]["static"]["seconds"], 40)
            self.assertNotIn("mah_per_turn", report["modes"]["static"])
            old = report["modes"]["old"]
            self.assertAlmostEqual(old["ma"], 360)
            self.assertAlmostEqual(old["mah"], 16)
            self.assertAlmostEqual(old["mwh"], 64)
            self.assertAlmostEqual(old["mah_per_turn"], .2)
            self.assertAlmostEqual(old["fps"], 30)
            self.assertAlmostEqual(report["old_minus_new"]["percent_of_old_charge"], 25)
            self.assertAlmostEqual(report["old_minus_new"]["percent_of_old_energy"], 25)
            self.assertAlmostEqual(report["counter"]["counter_to_integrated"], 1)
            self.assertEqual(report["counter"]["status"], "consistent_within_20_percent")

    def test_only_warmup_can_contain_usb_cutover_current(self):
        text = trace()
        warm = text.replace("-179000", "250000", 1)
        self.assertEqual(analyze(warm)["counter"], analyze(text)["counter"])
        with self.assertRaises(ValueError):
            analyze(text.replace("-179000", "250000"))
        with self.assertRaises(ValueError):
            analyze(trace(order="AAAAAAAB"))

    def test_statistics_use_eight_pairs_not_individual_samples(self):
        result = analyze(trace(deltas=(18, 36, 54, 72, 90, 108, 126, 144)))
        saved = result["old_minus_new"]["mah_per_turn"]
        self.assertEqual(len(saved["pairs"]), 8)
        self.assertAlmostEqual(saved["mean"], .045)
        self.assertAlmostEqual(saved["ci95"][0], .045 - 2.364624251 * (.0006 / 8)**.5)
        self.assertAlmostEqual(result["old_minus_new"]["mwh_per_turn"]["mean"], .18)
        self.assertEqual(analyze(trace(deltas=(-36,) * 8))["result"], "higher_new")
        self.assertEqual(analyze(trace(deltas=(90, -90) * 4))["result"], "inconclusive")

    def test_missing_or_coarse_counters_never_rescale_the_readings(self):
        for mode, status in (("flat", "flat"), ("coarse", "coarse_or_stale"), ("missing", "missing"),
                             ("sentinel", "missing"), ("wrong", "disagreement_over_20_percent")):
            report = analyze(trace(counter=mode))
            self.assertEqual(report["counter"]["status"], status)
            self.assertAlmostEqual(report["modes"]["new"]["mah_per_turn"], .15)
            if mode == "wrong":
                self.assertEqual(report["result"], "inconclusive")

    def test_sparse_stale_or_hot_traces_are_inconclusive(self):
        for text in (trace(step=2000), trace().replace("-361000", "-359000"),
                     trace().replace(",90,0\n", ",90,3\n")):
            self.assertEqual(analyze(text)["result"], "inconclusive")

    def test_rejects_unsafe_or_malformed_samples_and_incomplete_pairs(self):
        text = trace()
        for bad in (text.replace(",300,0,", ",300,1,"), text.replace("-361000", "361000"),
                    text.replace("-361000", "-2147483648"), text.replace("old", "new"),
                    text.replace("500,0,warm", "0,0,warm", 1), text.replace("4000", "nan", 1),
                    text.replace(",2,old", ",7,old"), text.replace("ms,", "s,", 1),
                    text[:len(text)//2], "", "x" * (LIMIT+1)):
            with self.assertRaises(ValueError):
                analyze(bad)
