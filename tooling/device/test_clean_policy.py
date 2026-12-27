import unittest

from clean_policy import BASELINE, CHANGES, Observation, review


class CleanPolicy(unittest.TestCase):
    def setUp(self):
        self.rows = [Observation(n, n not in CHANGES) for n in BASELINE]

    def test_unchanged_protected_partitions(self):
        self.assertEqual(review(self.rows), ("para", "md_udc", "metadata", "userdata",
                                             "super", "vbmeta_a", "boot_a", "para"))

    def test_missing_or_different_is_fatal(self):
        for i, name in enumerate(BASELINE):
            if name in CHANGES:
                continue
            for state in (None, False, 1):
                with self.subTest(partition=name, state=state), self.assertRaises(ValueError):
                    review(self.rows[:i] + [Observation(name, state)] + self.rows[i + 1:])

    def test_reordered_or_extra_step_is_fatal(self):
        for rows in (self.rows[1:], self.rows[::-1], self.rows + [Observation("seccfg", True)],
                     self.rows + [Observation("lk_a", True)], self.rows[:-1]):
            with self.assertRaises(ValueError):
                review(rows)
