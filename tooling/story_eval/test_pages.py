import json
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from tooling.story_eval import judge, pages, router, run


def page(n):
    return {
        "illustration": f"Maple finds bubble {n}",
        "lines": [{"cue": "natural", "text": "Look!"}, {"cue": "excited", "text": "Pop!"}],
        "memory": {"story_so_far": f"Found {n}", "goal": "Play", "open_thread": ""},
    }


def transmitted(history):
    request = pages.request("Tell a story", ("Maple", "Bubbles"), history)
    return json.loads(request["messages"][1]["content"])


class PagesTest(unittest.TestCase):
    def test_notes_only_changes_memory_in_flow(self):
        def query(variant):
            prompt = (pages.HERE / f"prompts/{variant}.txt").read_text()
            return pages.request(prompt, pages.CASES["days"]["boots"], [])

        flow, notes = query("flow"), query("notes")
        self.assertEqual(flow["messages"], notes["messages"])
        self.assertNotIn("maxLength", json.dumps(pages.NOTES_SCHEMA["properties"]["memory"]))
        memory = dict(story_so_far="Pip played.", remember="P" * 501, in_play="")
        with self.assertRaises(ValueError):
            pages.validate(dict(page(1), memory=memory), pages.NOTES_SCHEMA)
        with self.assertRaises(ValueError):
            pages.request("@typo\nHello", pages.CASES["days"]["boots"], [])

    def test_flow_format_and_placeholder_rejection(self):
        prompt = (pages.HERE / "prompts/flow.txt").read_text()
        query = pages.request(prompt, pages.CASES["days"]["boots"], [])
        schema = query["response_format"]["json_schema"]["schema"]
        self.assertEqual(schema, pages.FLOW_SCHEMA)
        self.assertNotIn("@flow", query["messages"][0]["content"])
        valid = dict(page(1), memory=dict(story_so_far="Pip tried the boot.", remember="Pip", in_play=""))
        self.assertEqual(pages.validate(valid, schema), valid)
        for change in (
            dict(illustration="A" * 241), dict(lines=[{"cue": "natural", "text": "..."}] * 2),
            dict(memory={**valid["memory"], "story_so_far": "…"}),
            dict(memory={**valid["memory"], "in_play": "A" * 181}),
        ):
            with self.assertRaises(ValueError):
                pages.validate({**valid, **change}, schema)

    def test_living_memory_can_rest_and_resume_from_an_earlier_branch(self):
        prompt = (pages.HERE / "prompts/living.txt").read_text()
        history = [page(n) for n in range(1, 19)]
        for n, item in enumerate(history, 1):
            item["memory"] = dict(story_so_far=f"Played {n} times.", remember="Pip is a mouse.",
                                  in_play="Try the boot" if n < 4 else "")
        for n in (2, 8, 16):
            # Cold start with only a persisted prefix. No later sibling can leak.
            prefix = json.loads(json.dumps(history[:n]))
            query = pages.request(prompt, pages.CASES["days"]["boots"], prefix)
            data = json.loads(query["messages"][1]["content"])
            schema = query["response_format"]["json_schema"]["schema"]
            self.assertEqual(pages.validate(prefix[-1], schema), prefix[-1])
            self.assertEqual(data["memory"], history[n - 1]["memory"])
            self.assertEqual(data["page"], n + 1)
            self.assertEqual(len(data["recent"]), min(n, 5))
            self.assertNotIn(f"bubble {n + 1}", json.dumps(data))
            self.assertNotIn("goal", json.dumps(schema))
            self.assertNotIn("open_thread", json.dumps(schema))
            with self.assertRaises(ValueError):
                pages.validate(page(n), schema)

    def test_validation(self):
        valid = page(1)
        self.assertEqual(pages.validate(valid), valid)
        for change in (
            {"illustration": " "}, {"illustration": "x" * 501}, {"lines": []},
            {"memory": {}}, {"memory": {**valid["memory"], "goal": None}}, {"extra": 1},
        ):
            with self.assertRaises(ValueError):
                pages.validate({**valid, **change})
        for change in ({"cue": "unknown"}, {"text": "[sigh]"}, {"text": None}):
            first, second = valid["lines"]
            with self.assertRaises(ValueError):
                pages.validate({**valid, "lines": [{**first, **change}, second]})

    def test_history(self):
        self.assertEqual(transmitted([]), {
            "hero": pages.HEROES["Maple"], "opening": "Bubbles", "page": 1,
            "memory": None, "recent": [],
        })
        book = [page(n) for n in range(1, 8)]
        data = transmitted(book)
        self.assertEqual(data["page"], 8)
        self.assertEqual(data["memory"], book[-1]["memory"])
        self.assertEqual(data["recent"], [
            {"illustration": p["illustration"], "lines": p["lines"]} for p in book[2:]
        ])
        branch = transmitted(book[:2])
        self.assertEqual(branch["memory"], book[1]["memory"])
        self.assertEqual(branch["page"], 3)
        self.assertEqual(len(branch["recent"]), 2)
        self.assertNotIn("bubble 3", json.dumps(branch))

    @patch("builtins.print")
    def test_story_and_reversed_comparison_replay(self, _print):
        comparisons = []

        def fake(raw):
            body = json.loads(raw)
            data = json.loads(body["messages"][1]["content"])
            if "page" in data:
                result = page(data["page"])
                result["illustration"] += str(len(body["messages"][0]["content"]))
            else:
                comparisons.append(data)
                result = dict(winner="tie", reason="Both bubbles pop.",
                              A=dict.fromkeys(judge.DIMENSIONS, 4),
                              B=dict.fromkeys(judge.DIMENSIONS, 4))
            return dict(model=router.MODEL, usage={"cost": 0.001},
                        choices=[dict(finish_reason="stop", message={"content": json.dumps(result)})])

        send = Mock(side_effect=fake)
        case = next(iter(pages.CASES["dev"]))
        with TemporaryDirectory() as directory:
            for attempt in range(2):
                ledger = router.Ledger(directory, "0.32", send)
                for variant in ("baseline", "heart"):
                    run.story(ledger, "dev", case, variant, 3)
                for pair in (["baseline", "heart"], ["heart", "baseline"]):
                    run.compare(ledger, "dev", case, pair, 3)
                self.assertEqual(send.call_count, 8)
                self.assertEqual(len(ledger.records()), 8)
        first, second = comparisons
        self.assertNotEqual(first["A"], first["B"])
        self.assertEqual(second, {"A": first["B"], "B": first["A"]})
        self.assertEqual(len(first["A"]), 3)
        self.assertNotIn("memory", first["A"][0])
