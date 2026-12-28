import unittest

from bench.power.ambient import HEADER
from bench.power.ambient_compare import compare
from bench.power.test_ambient import MODES, replace


def trial(base, cost, room=10, bright=40):
    """Simulated 4 V capture with current ripple, overlapping dark/room and a large settling transient."""
    lines = [HEADER]
    charge = 900000
    for i, mode in enumerate(MODES):
        signal = {"dark": room, "room": room, "bright": bright}.get(mode)
        ma = base + (cost if signal is not None else 0)
        for ms in range(0, 20000, 200):
            ua = -(ma + (1 if ms % 400 else -1)) * 1000
            value = "" if signal is None else 2000 if ms < 3000 else signal + (i > 5)
            lines.append(f"{i*20000+ms},{i},{mode},{value},{ua},{round(charge)},4000,290,0,75,0")
            charge += ua / 18000
    return "\n".join(lines) + "\n"


class Comparison(unittest.TestCase):
    def setUp(self):
        self.half = trial(200, 60)
        self.full = trial(400, 100, room=15, bright=45)

    def test_joint_gap_repeats_and_asymmetric_break_even(self):
        report = compare(self.half, self.full)
        optics = report["optics"]
        self.assertEqual(optics["full_minus_half_by_repeat"]["room"], [5, 5])
        self.assertEqual(optics["hysteresis"], {"dim_below": 24, "brighten_above": 32})
        power = report["power"]
        self.assertAlmostEqual(power["static_saving_mw"], 800)
        self.assertAlmostEqual(power["bright_penalty_mw"], 400)
        room = power["versus_fixed_full"]["room"]
        self.assertAlmostEqual(room["net_mw_while_dimmed"], 560)
        self.assertAlmostEqual(room["break_even_dimmed_fraction"], 400 / 960)

    def test_screen_feedback_or_one_outlier_blocks_threshold(self):
        for full in (trial(400, 100, room=41, bright=60),
                     replace(self.full, 3, "40", lambda f: f[0] == "145000")):
            optics = compare(self.half, full)["optics"]
            self.assertEqual(optics["status"], "no_clear_gap")
            self.assertIsNone(optics["hysteresis"])

    def test_missing_repeat_cannot_be_pooled_away(self):
        full = replace(self.full, 3, "", lambda f: f[1] == "6")
        self.assertEqual(compare(self.half, full)["optics"]["status"], "insufficient_coverage")

    def test_even_always_dimmed_cannot_offset_camera(self):
        result = compare(trial(200, 210), self.full)["power"]["versus_fixed_full"]["room"]
        self.assertFalse(result["can_save"])
        self.assertIsNone(result["break_even_dimmed_fraction"])

    def test_bad_gauge_or_reversed_display_savings(self):
        for full in (replace(self.full, 5, "", lambda f: True), trial(180, 80)):
            result = compare(self.half, full)
            self.assertEqual(result["power"]["status"], "inconclusive")
            self.assertIsNotNone(result["optics"]["hysteresis"])

    def test_rejects_duplicate_or_wrong_schedule(self):
        for full in (self.half, self.full.replace("dark", "tmp").replace("room", "dark").replace("tmp", "room")):
            with self.assertRaises(ValueError):
                compare(self.half, full)
