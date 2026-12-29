import csv
import io
import unittest

from tooling.story_eval.writer_pacing import replay


def pages():
    return [dict(page=i, draw_end_s=0, voice_end_s=0, duration_s=1.0) for i in range(1, 11)]


class WriterPacingTests(unittest.TestCase):
    def test_playback_then_immediate_taps_with_overlapping_cooldown(self):
        result = replay(pages())
        self.assertEqual(result["turns"][0], dict(page=1, ready_s=0, tap_s=4.048938,
                                                  narration_s=6.048938, finish_s=7.048938, extra_s=0))
        self.assertEqual(result["turns"][1]["tap_s"], 7.048938)
        self.assertEqual(result["finish_s"], 34.048938)
        for key in ("waits", "total_extra_s", "max_extra_s", "head_start_s"):
            self.assertEqual(result[key], 0)

    def test_csv_unordered_prefix_and_media_deadlines(self):
        stream = io.StringIO("page,draw_end_s,voice_end_s,duration_s\n" +
                             "".join(f"{i},0,0,1\n" for i in range(10, 2, -1)) +
                             "2,8.240001,2,1\n1,0,5.24,1\n")
        result = replay(csv.DictReader(stream), "3.8")
        self.assertEqual(result["turns"][0]["extra_s"], 0)
        self.assertEqual(result["turns"][1]["extra_s"], 0.000001)
        self.assertEqual(result["turns"][2]["ready_s"], 8.240001)
        self.assertEqual(result["waits"], 1)

    def test_two_stalls_shift_later_taps_and_final_audio_counts(self):
        rows = pages()
        rows[0].update(voice_end_s=4.44, duration_s=2)
        rows[1].update(draw_end_s=8.94)
        rows[9].update(duration_s=4)
        result = replay(rows, 1)
        self.assertEqual([t["extra_s"] for t in result["turns"]], [2, 0.5] + [0]*8)
        self.assertEqual(result["waits"], 2)
        self.assertEqual(result["total_extra_s"], 2.5)
        self.assertEqual(result["max_extra_s"], 2)
        self.assertEqual(result["finish_s"], 37.5)
        self.assertEqual(result["head_start_s"], 2.5)
        self.assertEqual(replay(rows, 3.5)["waits"], 0)
        self.assertEqual(replay(rows, 3.499)["waits"], 1)

    def test_return_at_animation_limit_and_omitted_afterwards(self):
        rows = pages()
        rows[0]["draw_end_s"] = 23.94
        self.assertEqual(replay(rows, 0)["turns"][0]["narration_s"], 24.5)
        rows[0]["draw_end_s"] = 26
        result = replay(rows, 0)
        self.assertEqual(result["turns"][0]["narration_s"], 26)
        self.assertEqual(result["total_extra_s"], 24)
        self.assertEqual(result["head_start_s"], 24.56)
        self.assertEqual(replay(rows, 24.56)["waits"], 0)

    def test_incomplete_mixed_duplicate_and_malformed_inputs(self):
        for rows in (pages()[:-1], pages() + pages()[:1], pages()[:-1] + [None]):
            with self.assertRaises(ValueError):
                replay(rows)
        for field, bad in (("page", 2), ("page", 11), ("page", "1.5"), ("page", False),
                           ("duration_s", 0), ("duration_s", None), ("duration_s", "-Infinity"),
                           ("voice_end_s", "NaN"), ("draw_end_s", -0.1), ("voice_end_s", "")):
            with self.subTest(field=field, bad=bad), self.assertRaises(ValueError):
                rows = pages()
                rows[0][field] = bad
                replay(rows)
        rows = pages()
        rows[0]["model"], rows[1]["model"] = "one", "two"
        with self.assertRaises(ValueError):
            replay(rows)
        for bad in (-1, float("inf"), None):
            with self.assertRaises(ValueError):
                replay(pages(), bad)
