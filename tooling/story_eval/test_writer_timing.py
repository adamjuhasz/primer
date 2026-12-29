from decimal import Decimal
import io
import unittest

from tooling.story_eval import writer_timing as timing


class TimingTests(unittest.TestCase):
    def test_all_settled_costs_include_failed_pages_and_retries(self):
        csv = io.StringIO("""model,story,page,ok,seconds,usd,attempts,speech_chars,duration
a,river,1,1,2,0.003,2,100,
a,river,2,0,8,0.002,1,0,
a,sound,1,1,4,0.001,1,50,
""")
        pages = timing.read_pages(csv)["a"]
        row = timing.summary("a", pages, [2, 4], [3], Decimal("0.008"))
        self.assertEqual((row["accepted"], row["attempts"]), (2, 4))
        self.assertEqual(row["writer_p50_s"], 3)
        self.assertEqual(row["writer_p90_s"], 4)
        self.assertEqual(row["writer_usd_per_page"], Decimal("0.003"))
        self.assertEqual(row["speech_usd_per_page"], Decimal("0.003"))
        self.assertEqual(row["total_usd_per_page"], Decimal("0.014"))
        self.assertEqual(row["page_ready_s"], 6.5)

    def test_three_draw_slots_wait_for_oldest_before_next_plan(self):
        self.assertEqual(timing.ready_time([1] * 4, [9, 1, 1, 1], [1]), 12)
        self.assertEqual(timing.ready_time([1] * 10, [5], [1]), 24)

    def test_two_audio_workers_can_outlast_images(self):
        self.assertEqual(timing.ready_time([1] * 5, [1], [6]), 19)

    def test_ten_page_window_preserves_order_and_never_crosses_failure(self):
        def pages(story, count, failed=0):
            return [timing.Page(story, i, i != failed, i, Decimal("0.001"), 1, 25)
                    for i in range(1, count + 1)]
        rows = pages("river", 11) + pages("sound", 6) + pages("seed1", 1)
        projection = timing.summary("a", rows, [1], [1], Decimal("0.008"))
        self.assertEqual(projection["windows"], 1)
        self.assertEqual(projection["ten_writer_s"], 55)
        self.assertEqual(projection["ten_ready_s"], 56)
        self.assertFalse(list(timing.windows(pages("river", 11, 5) + pages("sound", 6))))
        self.assertFalse(list(timing.windows(pages("river", 9) + pages("sound", 6))))

    def test_duplicate_and_nonfinite_input_rejected(self):
        header = "model,story,page,ok,seconds,usd,attempts,speech_chars,duration\n"
        row = "a,river,1,1,2,0.003,2,100,\n"
        for data in (row + row, row.replace(",2,", ",nan,", 1), row.replace("0.003", "NaN")):
            with self.assertRaises(ValueError):
                timing.read_pages(io.StringIO(header + data))

    def test_no_accepted_pages_preserve_charges_without_projections(self):
        page = timing.Page("river", 1, False, 1, Decimal("0.001"), 1, 0)
        result = timing.summary("a", [page], [1], [1], Decimal("0.008"))
        self.assertEqual(result["writer_usd"], Decimal("0.001"))
        self.assertNotIn("page_ready_s", result)
        self.assertNotIn("ten_ready_s", result)

    def test_measured_inputs(self):
        images, voices, price = timing.media()
        self.assertEqual((len(images), len(voices)), (7, 9))
        self.assertEqual(price, Decimal("0.008"))
