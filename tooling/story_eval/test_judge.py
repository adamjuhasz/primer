import json
import unittest

from tooling.story_eval import judge


class JudgeTest(unittest.TestCase):
    def test_blind_ordered_pages(self):
        line = {"text": "Pop!", "cue": "whisper"}
        page = {"illustration": "Bubble", "lines": [line], "memory": {"private": True}}
        other = {**page, "illustration": "Splash", "variant": "hidden",
                 "lines": [{**line, "id": 42}]}
        request = judge.request([page, other], [other, page])
        self.assertEqual(request.keys(), {"messages", "response_format"})
        system, user = request["messages"]
        self.assertEqual((system["role"], user["role"]), ("system", "user"))
        pages = [{"illustration": image, "lines": [line]} for image in ("Bubble", "Splash")]
        self.assertEqual(json.loads(user["content"]), {"A": pages, "B": pages[::-1]})
        spec = request["response_format"]["json_schema"]
        self.assertTrue(spec["strict"])
        schema = spec["schema"]
        for obj in (schema, schema["properties"]["A"], schema["properties"]["B"]):
            self.assertFalse(obj["additionalProperties"])
            self.assertEqual(set(obj["required"]), obj["properties"].keys())

    def test_incomplete_pair(self):
        for pair in ([], [{}]):
            with self.assertRaises(ValueError):
                judge.request([], pair)

    def test_multiple_days_do_not_require_a_destination(self):
        page = dict(illustration="Bubbles", lines=[dict(text="Look!", cue="natural")] * 2)
        system = judge.request([page] * 19, [page] * 19, days=True)["messages"][0]["content"]
        self.assertIn("no planned destination", system)
        self.assertIn("8 and 16", system)
        first = judge.request([page], [page], days=True)["messages"][0]["content"]
        self.assertIn("first visit", first)
        self.assertNotIn("8 and 16", first)

    def test_validation(self):
        scores = dict.fromkeys(judge.DIMENSIONS, 5)
        result = {"winner": "tie", "A": scores, "B": scores, "reason": "Both bubbles pop."}
        self.assertEqual(judge.validate(result), result)
        for change in ({"winner": "C"}, {"reason": " "}, {"reason": "x" * 401},
                       {"extra": 1}, {"B": {}}, {"B": {**scores, "extra": 3}}):
            with self.assertRaises(ValueError):
                judge.validate({**result, **change})
        for value in (True, 1.0, 0, 6, "5"):
            with self.assertRaises(ValueError):
                judge.validate({**result, "A": {**scores, "delivery": value}})
