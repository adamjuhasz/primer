import json
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from tooling.story_eval import writers as w, writer_panel as panel


def response(model=w.MODELS[0]):
    return dict(model=model, provider="fiction", usage=dict(cost=0.0005, prompt_tokens=500, completion_tokens=100),
                choices=[dict(finish_reason="stop", message=dict(content="{}"))])


def template(spec, **extra):
    result = dict(request=dict(model=w.router.ROUTE, messages=[dict(role="system", content="Write a book.")],
                               temperature=0.9, response_format=dict(type="json_schema")))
    if "output" in extra and spec["retry"]:
        result.update(page=w.OPENING, speech="Hello.")
    return result


class WriterTests(TestCase):
    def test_provider_cap_and_prompt_isolation(self):
        self.assertLessEqual(2 * len(w.MODELS) * w.MAX_PAGES * w.MAX_COST, w.LIMIT)
        original = template({})["request"]
        for model in w.MODELS:
            payload = json.loads(w.request(original, model, True))
            self.assertEqual(payload["provider"]["max_price"], dict(prompt=1, completion=5, request=0))
            self.assertEqual(payload["provider"]["data_collection"], "deny")
            self.assertIn(w.INVITATION, payload["messages"][0]["content"])
            self.assertEqual("service_tier" in payload, model == "google/gemini-3.8-flash")
            self.assertEqual("temperature" in payload, model not in w.NOTEMP)
        self.assertEqual(original, template({})["request"])
        with self.assertRaises(ValueError):
            w.request(original, "unknown")

    def test_charge_and_upstream_accounting(self):
        model = w.MODELS[0]
        msg = response()
        details = dict(upstream_inference_cost=0.0009, upstream_inference_prompt_cost=0.0004,
                       upstream_inference_completions_cost=0.0005)
        msg["usage"].update(cost=0.00002, is_byok=True, cost_details=details)
        row = dict(model=model)
        self.assertRaises(ValueError, w.check_reply, row, msg)
        self.assertEqual(w.check_reply(row, msg, True), "{}")
        self.assertEqual(Decimal(row["usd"]), Decimal("0.00092"))
        # Upstream counters on an ordinary, non-linked route are already included.
        msg["usage"].update(is_byok=False)
        other = dict(model=model)
        w.check_reply(other, msg, True)
        self.assertEqual(Decimal(other["usd"]), Decimal("0.00002"))
        msg["usage"].update(is_byok=True)
        details["upstream_inference_completions_cost"] = 0.0008
        self.assertRaises(ValueError, w.check_reply, row, msg, True)
        details.clear()
        self.assertRaises(KeyError, w.check_reply, row, msg, True)

    def test_uncertain_call_stops_this_writer_and_cannot_replay(self):
        with TemporaryDirectory() as d:
            p = Path(d) / "one"
            def fail(_):
                raise TimeoutError()
            w.trial(p, w.MODELS[0], template, fail)
            self.assertEqual(len(list(p.glob("*.json"))), 1)
            row = json.loads(next(p.glob("*.json")).read_text())
            self.assertEqual(row["error"], "TimeoutError")
            self.assertNotIn("usd", row)
            self.assertRaises(FileExistsError, w.trial, p, w.MODELS[0], template, fail)

    def test_one_settled_retry_and_one_cost_per_attempt(self):
        with TemporaryDirectory() as d:
            p = Path(d) / "W01"
            w.trial(p, w.MODELS[0], template, lambda raw: response(), cases={"river": (1, "Maple", w.OPENING)})
            w.report(Path(d))
            self.assertEqual(len(list(p.glob("*.json"))), 2)
            with (p.parent / "pages.csv").open() as f:
                row, = w.csv.DictReader(f)
            self.assertEqual((row["attempts"], row["ok"]), ("2", "1"))
            self.assertEqual(Decimal(row["usd"]), Decimal("0.001"))

    def test_truncation_rejected_and_bad_model_stopped(self):
        msg = response()
        msg["choices"][0]["finish_reason"] = "length"
        row = dict(model=w.MODELS[0])
        self.assertEqual(w.check_reply(row, msg), "")
        self.assertTrue(row["truncated"])
        self.assertRaises(ValueError, w.check_reply, dict(model=w.MODELS[1]), msg)

    def test_anonymous_portfolio_and_rubric(self):
        items = [dict(story=s, turn=i, model="not-public", **w.OPENING)
                 for s, (n, _, _) in w.CASES.items() for i in range(1, n+1)]
        self.assertRaises(ValueError, panel.portfolio, items[:-1])
        body = panel.portfolio(items)
        self.assertNotIn("not-public", body)
        self.assertIn("idea: more bears", body)
        self.assertIn("idea: a banana", body)
        for judge in panel.JUDGES:
            self.assertEqual(json.loads(panel.prompt(judge, body))["model"], judge)
        scores = dict.fromkeys(panel.DIMENSIONS, 3)
        scores.update(strength="A", weakness="B", concern="")
        self.assertEqual(panel.score(json.dumps(scores)), scores)
        for bad in [6, 0, True, "3"]:
            self.assertRaises(ValueError, panel.score, json.dumps(dict(scores, art=bad)))


class PlayPromptTests(TestCase):
    def test_play_trial_keeps_reader_schema_and_separate_budget(self):
        self.assertEqual(2 * len(w.FINALISTS) * w.MAX_PAGES * w.MAX_COST, Decimal("8.40"))
        self.assertTrue(set(w.FINALISTS).issubset(w.MODELS))
        self.assertEqual(len(w.FINALISTS) * len(panel.JUDGES) * panel.RESERVE, Decimal("0.90"))
        variant = w.playful(template)({})["request"]
        actual = json.loads(w.request(variant, w.FINALISTS[0], True))
        self.assertTrue(actual["messages"][0]["content"].endswith(w.PLAY_NOTE + w.INVITATION))
        self.assertEqual(actual["response_format"], template({})["request"]["response_format"])
        self.assertNotIn(w.PLAY_NOTE, template({})["request"]["messages"][0]["content"])
