"""Only fake providers. Use writers.sh ten --check to exercise the Kotlin bridge."""
import csv
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from tooling.story_eval import ten_pages as ten


def fake_contract(turn, **kw):
    lines = dict(items=dict(properties=dict(text=dict(type="string"))))
    item = dict(properties=dict(lines=lines))
    semantics = dict(properties=dict(pages=dict(minItems=10, maxItems=10, items=item)))
    template = dict(temperature=.9, model=ten.router.ROUTE, reasoning=dict(effort="low", exclude=True),
                    messages=[dict(role="system", content="Give ten pages."),
                              dict(role="user", content=json.dumps(turn["history"]))],
                    response_format=dict(type="json_schema", json_schema=dict(strict=True, schema=semantics)))
    result = dict(request=template)
    if "output" in kw:
        if kw["output"] == "valid":
            result["pages"] = [dict(illustration=f"Moss sees a pear {i}",
                                    lines=[dict(text="Hello"), dict(text="- Listen")],
                                    memory=dict(remember="secret note")) for i in range(10)]
            if turn["rhythm"]:
                for n, page in enumerate(result["pages"]):
                    page["lines"] = [dict(text="Where?", cue="natural")] * (n+1)
                result["pages"][0]["lines"] = [dict(text="- " + "Hello " * 50, cue="natural")]
                result["speech"] = [" ".join(line["text"] for line in p["lines"]) for p in result["pages"]]
        else:
            result.update(invalid=[2, 8], repeated=[5], wrongHero=[], count=10)
    return result


def response(raw, text="valid"):
    return dict(model=json.loads(raw)["model"], usage=dict(cost=.003),
                choices=[dict(finish_reason="stop", message=dict(content=text))])


class BatchTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "trial"

    def test_limits_and_original_guidance(self):
        self.assertEqual(len(set(ten.MODELS)), 5)
        self.assertEqual(ten.RESERVE * len(ten.MODELS) * 2, Decimal("1.00"))
        template = fake_contract(ten.spec([]))["request"]
        for model in ten.MODELS:
            data = json.loads(ten.request(template, model))
            self.assertEqual(data["messages"], template["messages"])
            self.assertEqual(data["max_tokens"], 12000)
            self.assertEqual(data["provider"], dict(require_parameters=True, data_collection="deny",
                                                     max_price=dict(prompt=1, completion=5, request=0)))
            self.assertEqual("temperature" in data, model not in ten.writers.NOTEMP)
        self.assertRaises(ValueError, ten.request, template, "not-a-writer")
        template["messages"][0]["content"] = "sk-or-fake"
        self.assertRaises(ValueError, ten.request, template, ten.MODELS[0])

    def test_embedded_schema_drift_is_caught_before_spending(self):
        template = fake_contract(ten.spec([], True))["request"]
        send = Mock()
        with unittest.mock.patch.object(ten, "BOTH_ROOT", self.root.parent):
            self.assertRaises(ValueError, ten.attempt, self.root / "opening.json", ten.MODELS[0], [],
                              fake_contract, send, True)
        send.assert_not_called()
        system = template["messages"][0]
        system["content"] += "\n" + json.dumps(template["response_format"]["json_schema"]["schema"])
        ten.check_embedded(template)
        for model in ten.roster(ten.BOTH_ROOT, True):
            ten.check_embedded(json.loads(ten.request(template, model, True)))
        system["content"] = system["content"].replace('"minItems": 10', '"minItems": 9')
        self.assertRaises(ValueError, ten.check_embedded, template)

    def test_same_schema_and_low_effort_for_all_eighteen(self):
        template = fake_contract(ten.spec([], True))["request"]
        del template["temperature"]
        models = ten.roster(ten.FINAL_ROOT, True) + ten.roster(ten.EXTENDED_ROOT, True)
        self.assertCountEqual(ten.writers.MODELS, models)
        self.assertEqual(18, len(set(models)))
        for model in models:
            data = json.loads(ten.request(template, model, True))
            self.assertEqual(template["response_format"], data["response_format"])
            self.assertEqual("low", data["reasoning"]["effort"])
            self.assertEqual("flex" if model == "google/gemini-3.8-flash" else None, data.get("service_tier"))
            self.assertEqual(None if model in ten.writers.NOTEMP else .9, data.get("temperature"))

    def test_two_chained_calls_each_and_safe_flat_report(self):
        send = Mock(side_effect=response)
        ten.run(self.root, fake_contract, send)
        self.assertEqual(send.call_count, 10)
        ten.report(self.root)
        for i in range(1, 6):
            folder = self.root / f"run-{i:02}"
            first = json.loads((folder / "opening.json").read_text())
            second = json.loads((folder / "continuation.json").read_text())
            self.assertEqual(first["pages"], json.loads(second["request"]["messages"][1]["content"]))
            self.assertEqual(first["model"], second["model"])
        with (self.root / "calls.csv").open() as f:
            calls = list(csv.DictReader(f))
        self.assertEqual(len(calls), 10)
        self.assertEqual(calls[0]["usd_per_page"], "0.0003")
        self.assertTrue(all(r["status"] == "accepted" and r["elapsed_s_per_page"] for r in calls))
        with (self.root / "pages.csv").open() as f:
            pages = list(csv.DictReader(f))
        self.assertEqual(len(pages), 100)
        self.assertEqual(pages[19]["page"], "20")
        self.assertEqual(pages[0]["line2"], "'- Listen")
        self.assertNotIn("secret note", str(pages))
        self.assertRaises(FileExistsError, ten.run, self.root, fake_contract, send)
        self.assertEqual(send.call_count, 10)

    def test_rejected_opening_is_charged_once_and_never_continued(self):
        send = Mock(side_effect=lambda raw: response(raw, "invalid"))
        ten.trial(self.root, ten.MODELS[0], fake_contract, send)
        self.assertEqual(send.call_count, 1)
        row = json.loads((self.root / "opening.json").read_text())
        self.assertEqual(row["usd"], "0.003")
        self.assertNotIn("pages", row)
        self.assertEqual(ten.diagnosis(row, 10), "invalid 12 18 / repeated 15")

    def test_uncertain_receipt_and_paid_limit_stop_without_retries(self):
        def lost(raw):
            raise TimeoutError("do not save this")
        def excessive(raw):
            msg = response(raw)
            msg["usage"]["cost"] = .101
            return msg
        for i, provider in enumerate((lost, excessive)):
            send = Mock(side_effect=provider)
            folder = self.root.parent / str(i)
            ten.trial(folder, ten.MODELS[0], fake_contract, send)
            path = folder / "opening.json"
            row = json.loads(path.read_text())
            self.assertEqual(row["reserved"], "0.10")
            self.assertIn("error", row)
            self.assertNotIn("do not save", path.read_text())
            self.assertNotIn("pages", row)
            self.assertRaises(FileExistsError, ten.attempt, path, ten.MODELS[0], [], fake_contract, send)
            self.assertEqual(send.call_count, 1)

    def test_truncated_linked_account_charge(self):
        def cut(raw):
            msg = response(raw)
            msg["usage"].update(is_byok=True, prompt_tokens=1000, completion_tokens=12000,
                                cost_details=dict(upstream_inference_cost=.05,
                                                  upstream_inference_prompt_cost=.001,
                                                  upstream_inference_completions_cost=.049))
            msg["choices"][0]["finish_reason"] = "length"
            return msg
        row = ten.attempt(self.root, ten.MODELS[0], [], fake_contract, cut)
        self.assertEqual(ten.diagnosis(row, 0), "truncated")
        self.assertEqual(row["usd"], "0.053")
        self.assertNotIn("pages", row)

    def test_stop_if_price_or_batch_size_changes(self):
        template = fake_contract(ten.spec([]))["request"]
        template["response_format"]["json_schema"]["schema"]["properties"]["pages"]["maxItems"] = 11
        self.assertRaises(ValueError, ten.request, template, ten.MODELS[0])
        self.assertRaises(ValueError, ten.safe, "Bearer unsafe")

    def test_rhythm_preflight(self):
        self.assertEqual(len(set(ten.RHYTHM_MODELS)), 10)
        self.assertEqual(ten.RESERVE * len(ten.RHYTHM_MODELS) * 2, Decimal("2.00"))
        self.assertNotEqual(ten.RHYTHM_ROOT, ten.ROOT)
        template = fake_contract(ten.spec([], True))["request"]
        for model in ten.RHYTHM_MODELS:
            data = json.loads(ten.request(template, model, True))
            self.assertEqual(data["reasoning"], dict(effort="low", exclude=True))
            self.assertIs(data["provider"]["require_parameters"], True)
            self.assertEqual(data["messages"], template["messages"])
        for reasoning in ({}, dict(effort="low", exclude=False), dict(effort="high", exclude=True)):
            self.assertRaises(ValueError, ten.request, dict(template, reasoning=reasoning), model, True)
        data["provider"]["require_parameters"] = False
        with unittest.mock.patch.object(ten.writers, "request", return_value=json.dumps(data)):
            self.assertRaises(ValueError, ten.request, template, model, True)
        item = template["response_format"]["json_schema"]["schema"]["properties"]["pages"]["items"]
        item["properties"]["lines"]["minItems"] = 2
        self.assertRaises(ValueError, ten.request, template, model, True)

    def test_rhythm_exports_all_lines_and_measures_them(self):
        send = Mock(side_effect=response)
        ten.run(self.root, fake_contract, send, True)
        self.assertEqual(send.call_count, 20)
        ten.report(self.root, True)
        with (self.root / "pages.csv").open() as f:
            pages = list(csv.DictReader(f))
        with (self.root / "lines.csv").open() as f:
            lines = list(csv.DictReader(f))
        self.assertEqual(len(pages), 200)
        self.assertEqual(len(lines), 1100)
        self.assertTrue(lines[0]["text"].startswith("'- "))
        self.assertEqual(pages[0]["spoken_words"], "50")
        self.assertEqual(pages[19]["narration"], " ".join(["Where?"] * 10))
        self.assertEqual(lines[-1]["line"], "10")
        metrics = json.loads((self.root / "analytics.json").read_text())
        for model in ten.RHYTHM_MODELS:
            values = metrics[model]["accepted"]
            self.assertEqual(values["lines_per_page"], dict(total=110, min=1, max=10, mean=5.5))
            self.assertEqual(values["words_per_page"]["total"], 208)
            self.assertEqual(values["pages_ending_question"], 18)
            self.assertEqual(values["question_marks"], 108)
            self.assertEqual(values["same_cue_pairs_within_page"], 90)

    def test_rejected_statistics_never_publish_raw_text_or_unknown_cues(self):
        raw = json.dumps(dict(pages=[{}, dict(lines=[dict(text="private?", cue="secret")])]))
        send = Mock(side_effect=lambda body: response(body, raw))
        ten.run(self.root, fake_contract, send, True)
        self.assertEqual(send.call_count, 10)
        ten.report(self.root, True)
        for name in ("analytics.json", "lines.csv", "pages.csv", "calls.csv"):
            self.assertNotRegex((self.root / name).read_text(), "private|secret")
        metrics = json.loads((self.root / "analytics.json").read_text())
        values = metrics[ten.MODELS[0]]["rejected"]
        self.assertEqual(values["skipped_pages"], 1)
        self.assertEqual(values["cue_counts"], {"other": 1})
        self.assertEqual(values["pages_with_question"], 1)
        self.assertEqual(ten.describe([dict(output="{")])["measured_pages"], 0)

    def test_variation_splits_live_and_report_only_roots(self):
        self.assertEqual(ten.VARIATION_ROOT.name, "writer-ten-variation-01")
        with unittest.mock.patch.object(ten.os, "umask"), unittest.mock.patch.object(
                ten.writers, "Contract") as bridge, unittest.mock.patch.object(
                ten, "smoke") as smoke, unittest.mock.patch.object(ten, "report") as report:
            for flags in ([], ["--rhythm"], ["--variation", "--revalidate"]):
                with unittest.mock.patch("sys.argv", ["ten", "--classpath", "local", "--live", *flags]), \
                        unittest.mock.patch("sys.stderr"):
                    self.assertRaises(SystemExit, ten.main)
            bridge.assert_not_called()
            with unittest.mock.patch("sys.argv", ["ten", "--classpath", "local", "--variation", "--check"]):
                ten.main()
            smoke.assert_called_once_with(bridge.return_value, True)
            report.assert_not_called()
            with unittest.mock.patch("sys.argv", ["ten", "--variation"]):
                ten.main()
            report.assert_called_once_with(ten.VARIATION_ROOT, True)

    def test_revalidation_uses_original_history_and_preserves_receipts(self):
        folder = self.root / "run-01"
        folder.mkdir(parents=True)
        (self.root / "calls.csv").write_text("original verdicts")
        original = [dict(illustration="Moss sleeps")] * 10
        opening = dict(model=ten.MODELS[0], pages=original, output=json.dumps(
            dict(pages=[dict(illustration="Moss sleeps.")] * 10)))
        continuation = dict(model=ten.MODELS[0], rejected=True, diagnosis=dict(count=10, invalid=[1]),
                            output=json.dumps(dict(pages=[dict(illustration="Moss hops!")]*10)))
        (folder / "opening.json").write_text(json.dumps(opening))
        (folder / "continuation.json").write_text(json.dumps(continuation))
        pending = self.root / "run-02"
        pending.mkdir()
        (pending / "opening.json").write_text(json.dumps(dict(model=ten.MODELS[1], truncated=True,
                                                              output="incomplete")))
        saved = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        bridge = Mock(side_effect=[dict(count=10, invalid=[3]), dict(pages=[dict(illustration="Moss hops")]*10)])
        with unittest.mock.patch("sys.argv", ["ten", "--classpath", "local", "--rhythm", "--revalidate"]), \
                unittest.mock.patch.object(ten.os, "umask"), unittest.mock.patch.object(ten, "RHYTHM_ROOT", self.root), \
                unittest.mock.patch.object(ten.writers, "Contract", return_value=bridge), \
                unittest.mock.patch.object(ten.router, "post") as send:
            ten.main()
        send.assert_not_called()
        self.assertEqual(bridge.call_count, 2)
        bridge.assert_called_with(ten.spec(original, True), output=continuation["output"])
        with (self.root / "revalidation.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([(r["original"], r["replay"]) for r in rows],
                         [("accepted", "invalid 3"), ("invalid 11", "accepted"), ("truncated", "not replayed")])
        self.assertEqual(rows[1]["changed_beyond_final_period"], "11 12 13 14 15 16 17 18 19 20")
        for path, contents in saved.items():
            self.assertEqual(path.read_bytes(), contents)
