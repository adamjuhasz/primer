import json
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from tooling.story_eval import judge, pages, report, router, run


def fixture(number=1):
    return dict(illustration=f"A red sock {number}",
                lines=[dict(text="Are you sick?", cue="natural"),
                       dict(text="Just a tickle!", cue="whispering")],
                memory=dict(story_so_far="The sock sneezed.", goal="Help", open_thread=""))


def receipt(name, content):
    return dict(id=name, cost="0.001", reserved="0.04", seconds=2, sha="abc",
                request=pages.request("Tell me", ("Maple", "Socks"), []),
                output=json.dumps(content))


def response(content):
    return dict(model=router.MODEL, usage={"cost": 0.001},
                choices=[dict(finish_reason="stop", message={"content": json.dumps(content)})])


class ReportTest(unittest.TestCase):
    def test_sparing_delivery_keeps_spoken_words(self):
        page = fixture()
        page["lines"][0]["cue"] = "warmly"
        self.assertEqual(report.spoken(page, sparing=True), "Are you sick? [whispering] Just a tickle!")
        page["lines"][0]["cue"] = "excited"
        self.assertEqual(report.spoken(page, sparing=True), "[excited] Are you sick? Just a tickle!")
        stats = report.stats([[page]], [receipt("one", page)])
        self.assertEqual(stats["sparse_tags"], 1)
        self.assertEqual(stats["tagged_lines"], 2)

    def test_counts_and_spoken_tags(self):
        self.assertEqual(report.spoken(fixture()), "Are you sick? [whispering] Just a tickle!")
        self.assertEqual(report.spoken(fixture(), False), "Are you sick? Just a tickle!")
        copy = fixture(2)
        copy["lines"][0]["text"] = "ARE you sick!"
        stats = report.stats([[fixture(), copy], [fixture()]],
                             [receipt(str(n), {}) for n in range(3)])
        self.assertEqual(stats["duplicate_pages"], 1)
        self.assertEqual(stats["empty_thread"], 3)
        self.assertEqual(stats["tagged_lines"], 3)
        self.assertEqual(stats["mean_words"], 6)
        silent = {**fixture(), "lines": [dict(cue="warmly", text="...")] * 2}
        self.assertEqual(report.stats([[silent]], [receipt("one", silent)])["silent_pages"], 1)

    @patch.dict(pages.CASES, {"dev": {"sock": ("Maple", "A sock")}})
    def test_pair_order_and_blinding(self):
        left, right = dict.fromkeys(judge.DIMENSIONS, 5), dict.fromkeys(judge.DIMENSIONS, 3)
        rows = [
            receipt("dev-sock-one-01", fixture()),
            receipt("dev-sock-two-01", fixture(2)),
            receipt("judge-dev-sock-one-two-1", dict(A=left, B=right, winner="A", reason="Better.")),
            receipt("judge-dev-sock-two-one-1", dict(A=right, B=left, winner="B", reason="Better.")),
        ]
        args = (rows, "dev", ["one", "two"], 1)
        result = report.score(*args)
        self.assertEqual(result["order_agreement"], 1)
        self.assertEqual(result["variants"]["one"]["win"], 2)
        self.assertEqual(result["variants"]["two"]["loss"], 2)
        self.assertEqual(result["variants"]["one"]["dimensions"]["delivery"], 5)
        packet, key = report.blind_packet(*args, 734)
        self.assertEqual((packet, key), report.blind_packet(*args, 734))
        self.assertNotIn("The sock sneezed", packet)
        self.assertNotIn("one", packet)
        self.assertEqual(set(key["sock"].values()), {"one", "two"})
        rows[-1] = receipt(rows[-1]["id"], dict(A=right, B=left, winner="tie", reason="Equal."))
        result = report.score(*args)
        self.assertEqual(result["order_disagreement"], 1)
        self.assertEqual(result["variants"]["one"]["tie"], 1)

    @patch("builtins.print")
    def test_recovery_needs_priced_response_and_opt_in(self, _):
        with TemporaryDirectory() as directory:
            send = Mock(side_effect=[response({}), response(fixture())])
            ledger = router.Ledger(directory, 1, send)
            args = ledger, "dev", "star", "lap", 1
            with self.assertRaises(FileNotFoundError):
                run.story(*args, cached_only=True)
            self.assertEqual(send.call_count, 0)
            with self.assertRaises(FileNotFoundError):
                run.story(*args)
            self.assertEqual(send.call_count, 1)
            self.assertEqual(run.story(*args, retry_invalid=True), [fixture()])
            self.assertEqual(run.story(*args, cached_only=True), [fixture()])
            self.assertEqual(send.call_count, 2)
            rows = ledger.records()
            self.assertEqual(report.expenses(rows)["reported_usd"], "0.002")
            for row in rows:
                row["seconds"] = 1.5
            book, calls = report.story({r["id"]: r for r in rows}, *args[1:])
            self.assertEqual(report.stats([book], calls)["retried_pages"], 1)
            self.assertEqual(report.stats([book], calls)["p50_seconds"], 3.0)

    @patch("builtins.print")
    def test_no_retry_for_uncertain_or_twice_invalid(self, _):
        for effects, count in (([TimeoutError()], 1), ([response({}), response({})], 2)):
            with TemporaryDirectory() as directory:
                send = Mock(side_effect=effects)
                ledger = router.Ledger(directory, 1, send)
                for _ in range(2):
                    with self.assertRaises((TimeoutError, RuntimeError, ValueError)):
                        run.story(ledger, "dev", "star", "lap", 1, retry_invalid=True)
                self.assertEqual(send.call_count, count)
                costs = report.expenses(ledger.records())
                self.assertEqual(costs["unresolved"], int(count == 1))
                self.assertEqual(costs["outstanding_usd"], "0.04" if count == 1 else "0")
