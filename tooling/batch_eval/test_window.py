import unittest
from itertools import repeat

from window import TIMINGS, playback, refill


class WindowTests(unittest.TestCase):
    def test_corpus(self):
        self.assertEqual(len(TIMINGS["writer"]), 96)
        self.assertEqual(len(TIMINGS["turbo"]), 9)

    def test_oldest_future_blocks_writer_and_publication(self):
        pages = list(refill(0, 3, 2, repeat(1), iter([9, 1, 1]), repeat((1, 5)), [0, 0]))
        self.assertEqual(pages, [(10, 2, 5), (10, 3, 5), (12, 12, 5)])

    def test_audio_workers_independent_of_images(self):
        pages = list(refill(0, 3, 3, repeat(1), repeat(1), repeat((4, 5)), [0, 0]))
        self.assertEqual([p[:2] for p in pages], [(2, 5), (3, 6), (4, 9)])

    def test_first_narration_and_swirl_overlap(self):
        first, ready, wait, total, misses, end = playback(
            3, repeat(4), repeat(6), repeat((1, 7)), turns=1)
        self.assertEqual((first, ready, misses), (10, 46, 1))
        self.assertAlmostEqual(wait, 1.56)
        self.assertAlmostEqual(total, wait)
        self.assertAlmostEqual(end, 17.56)

    def test_head_start_only_moves_first_writer(self):
        pages = list(refill(0, 3, 3, iter([2, 4, 4]), repeat(6), repeat((1, 7)), [0, 0], 5))
        self.assertEqual(pages, [(6, 1, 7), (10, 5, 7), (14, 9, 7)])

    def test_opening_display_never_waits_for_writer(self):
        result = playback(3, repeat(8), repeat(6), repeat((1, 7)), turns=1, head_start=5)
        self.assertEqual(result[0], 9)
        self.assertAlmostEqual(result[2], 0.56)
        self.assertAlmostEqual(result[-1], 16.56)

    def test_head_start_does_not_repeat_on_refills(self):
        def replay(lead):
            return playback(3, repeat(10), repeat(1), repeat((1, 2)), turns=20, head_start=lead)
        self.assertAlmostEqual(replay(0)[-1] - replay(5)[-1], 5)

    def test_single_window_needs_only_ten_drafts(self):
        result = playback(3, iter([2] * 10), iter([1] * 10), iter([(1, 5)] * 11),
                          turns=10, rolling=False)
        self.assertEqual(result[1], 21)

    def test_refill_when_five_remain(self):
        calls = []
        def writer():
            while True:
                calls.append(1)
                yield 1
        playback(3, writer(), repeat(1), repeat((1, 7)), turns=5)
        self.assertEqual(len(calls), 10)
        playback(3, writer(), repeat(1), repeat((1, 7)), turns=6)
        self.assertEqual(len(calls), 25)


if __name__ == "__main__":
    unittest.main()
