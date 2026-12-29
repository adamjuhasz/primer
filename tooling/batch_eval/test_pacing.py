"""Network-free checks of paired inputs and the maximum number of dispatches."""
import json
from tempfile import TemporaryDirectory
import unittest

from tooling.batch_eval import pacing
from tooling.story_eval import router


def synthetic(raw):
    req = json.loads(raw)
    data = json.loads(req["messages"][1]["content"])
    name = data["hero"].split(",")[0]
    n = data["page"]
    page = dict(illustration=f"{name} watches a blue boat sail.",
                memory=dict(story_so_far=f"A boat on page {n}.", remember="", in_play=""),
                lines=[dict(cue="natural", text="Go!") for _ in range(2)])
    return dict(usage=dict(cost="0.04"), model=router.MODEL,
                choices=[dict(finish_reason="stop", message=dict(content=json.dumps(page)))])


class PacingTest(unittest.TestCase):
    def test_pairs_share_opening_and_bound_history(self):
        with TemporaryDirectory() as tmp:
            ledger = router.Ledger(tmp, pacing.BUDGET, synthetic)
            pacing.experiment(ledger)
            rows = {r["id"]: r["request"] for r in ledger.records()}
            self.assertEqual(len(rows), 75)
            self.assertEqual(len(rows) * router.RESERVE, pacing.BUDGET)
            with self.assertRaises(ValueError):
                pacing.experiment(ledger)
        for hero in ("maple", "moss", "pip"):
            for n in (1, 2, 3):
                req = rows[f"{hero}-open-{n}"]
                self.assertEqual(req["model"], router.ROUTE)
                self.assertEqual(req["messages"][0]["content"], pacing.OPEN)
                context = json.loads(req["messages"][1]["content"])
                self.assertEqual(set(context), {"hero", "page"})
                self.assertEqual(context["page"], 1)
            baseline = rows[hero + "-current-01"]
            altered = rows[hero + "-skip-01"]
            self.assertEqual(baseline["messages"][1], altered["messages"][1])
            self.assertEqual(altered["messages"][0]["content"].replace(" " + pacing.EXTRA, ""),
                             baseline["messages"][0]["content"])
            last = json.loads(rows[hero + "-skip-11"]["messages"][1]["content"])
            self.assertEqual(last["page"], 12)
            self.assertEqual(len(last["recent"]), 5)
            self.assertEqual(last["memory"]["story_so_far"], "A boat on page 11.")

    def test_uncertain_call_stops_trial_and_blocks_restart(self):
        def lost(_):
            raise TimeoutError()
        with TemporaryDirectory() as tmp:
            ledger = router.Ledger(tmp, pacing.BUDGET, lost)
            with self.assertRaises((TimeoutError, RuntimeError)):
                pacing.experiment(ledger)
            count = len(ledger.records())
            self.assertTrue(1 <= count <= 3)
            with self.assertRaises(ValueError):
                pacing.experiment(router.Ledger(tmp, pacing.BUDGET, synthetic))
            self.assertEqual(len(ledger.records()), count)

    def test_overlap_ignores_hero_and_common_words(self):
        a = dict(illustration="Maple with a tiny snail")
        b = dict(illustration="Moss and the shiny snail")
        self.assertAlmostEqual(pacing.overlap(a, b), 1 / 3)

    def test_novelty_has_five_picture_memory(self):
        a = dict(illustration="Moss and the snail")
        b = dict(illustration="Moss in a boat")
        self.assertEqual(pacing.novelty([a, b, a]), [1, 0])
        self.assertEqual(pacing.novelty([a] + [b] * 5 + [a])[-1], 1)
