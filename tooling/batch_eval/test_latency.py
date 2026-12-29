from unittest import TestCase
from latency import estimate, first_sheet_delay, routes, trace, uncached


class ModelReplay(TestCase):
    def test_corpus(self):
        self.assertEqual(sorted(map(len, routes().values())), [1]*7 + [6]*5)
        lead, writing, voices = trace()
        self.assertEqual((len(writing), len(voices)), (10, 11))
        self.assertGreater(lead, 0)

    def test_uncached_parallel_and_long_speech(self):
        voices = [(0, 7), (1, 3), (10, 3)]
        self.assertAlmostEqual(uncached([4, 4], voices, [6]), (10.56 + 14) / 2)
        self.assertEqual(uncached([0], voices, [.5]), 2)

    def test_first_sheet_requires_all_four_prompts(self):
        timing = (5, [4]*10, [(1, 6)]*11)
        self.assertAlmostEqual(first_sheet_delay(9, timing), 15.56)
        uncached_turn, first, _, gap, _, _ = estimate([6], timing)
        self.assertEqual(first, 6)
        self.assertEqual(gap, 0)
        self.assertAlmostEqual(uncached_turn, 10.56)
