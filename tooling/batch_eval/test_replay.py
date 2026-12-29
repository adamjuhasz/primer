import unittest

from replay import metrics, schedule


class ReplayTests(unittest.TestCase):
    def test_bounded_workers(self):
        pictures, audio = schedule([6] * 10, 3)
        self.assertEqual(pictures, [6] * 3 + [12] * 3 + [18] * 3 + [24])
        self.assertEqual(audio, list(range(2, 21, 2)))

    def test_refill_waits_for_first_five_pairs(self):
        pictures, audio = schedule([3] * 10, 3, refill=True)
        self.assertEqual(pictures[5], 13)
        self.assertEqual(audio[5], 12)
        self.assertEqual(len(pictures), 10)

    def test_grid_includes_unused_cells_and_crop(self):
        for cells in (4, 6):
            pictures, _ = schedule([5] * 10, 3, grid=cells, factor=2)
            self.assertEqual(pictures, [10 + cells * 0.1] * 10)

    def test_stall_shifts_next_deadline(self):
        self.assertEqual(metrics([2, 10, 13], [3, 4, 5], 5), (2, 3, 13, 2, 1, 2))

    def test_out_of_order_completion(self):
        self.assertEqual(metrics([1, 12, 3], [2, 4, 6]), (1, 2, 12, 5, 1, 5))


if __name__ == "__main__":
    unittest.main()
