from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import Mock

from tooling.story_eval import router


class LedgerTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = directory.name
        self.content = {"messages": [], "response_format": {"type": "json_schema"}}
        self.body = router.paid_body(self.content)
        self.send = Mock(return_value={
            "model": router.MODEL, "provider": "fixture",
            "usage": {"cost": 0.001, "completion_tokens": 12},
            "choices": [{"finish_reason": "stop", "message": {"content": "Pop!"}}],
        })
        self.ledger = router.Ledger(self.directory, "0.04", self.send)

    def test_provider_settings(self):
        for judging, temperature in [(False, 0.9), (True, 0.2)]:
            body = router.paid_body(self.content, judging)
            self.assertEqual(body["model"], router.MODEL + ":exacto")
            self.assertEqual(body["temperature"], temperature)
            self.assertEqual(body["max_tokens"], 4096)
            self.assertEqual(body["reasoning"], {"effort": "low", "exclude": True})
            self.assertEqual(body["provider"], {
                "data_collection": "deny", "require_parameters": True,
                "max_price": {"prompt": 0.5, "completion": 2, "request": 0},
            })

    def test_receipt_and_cache(self):
        row = self.ledger.call("page", self.body)
        raw, = self.send.call_args.args
        self.assertEqual(json.loads(raw), self.body)
        self.assertEqual(row["sha"], sha256(raw).hexdigest())
        self.assertEqual(row["reserved"], "0.04")
        self.assertEqual(row["cost"], "0.001")
        self.assertEqual(row["tokens"], 12)
        self.assertEqual(row["output"], "Pop!")
        self.assertEqual(self.ledger.records(), [row])
        reopened = router.Ledger(self.directory, "0.04", self.send)
        self.assertEqual(reopened.call("page", self.body), row)
        with self.assertRaisesRegex(ValueError, "Changed input"):
            reopened.call("page", router.paid_body(self.content, judging=True))
        self.assertEqual(self.send.call_count, 1)

    def test_concurrent_reservation(self):
        started, finish = Event(), Event()

        def hold(raw):
            started.set()
            self.assertTrue(finish.wait(5))
            return self.send.return_value

        self.send.side_effect = hold
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(self.ledger.call, "first", self.body)
            try:
                self.assertTrue(started.wait(5))
                other = router.Ledger(self.directory, "0.04", self.send)
                with self.assertRaisesRegex(RuntimeError, "Budget exhausted"):
                    other.call("second", self.body)
                with self.assertRaisesRegex(RuntimeError, "Unresolved"):
                    other.call("first", self.body)
            finally:
                finish.set()
            pending.result()
        self.assertEqual(self.send.call_count, 1)

    def test_lost_response(self):
        self.send.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.ledger.call("lost", self.body)
        self.assertEqual(self.ledger.records()[0]["error"], "TimeoutError")
        self.assert_blocked("lost")

    def test_missing_price_or_uncertain_output_is_not_paid_twice(self):
        self.send.return_value["usage"] = {}
        with self.assertRaises(KeyError):
            self.ledger.call("missing", self.body)
        self.assert_blocked("missing")

    def test_blocks_oversize_or_secret_before_dispatch(self):
        for value in ("A" * router.LIMIT, "sk-or-fixture"):
            with self.assertRaises(ValueError):
                self.ledger.call("unsafe", {**self.body, "messages": [value]})
        self.assertEqual(self.ledger.records(), [])
        self.send.assert_not_called()

    def test_model_mismatch(self):
        self.send.return_value["model"] = "wrong"
        with self.assertRaisesRegex(ValueError, "Unexpected model"):
            self.ledger.call("wrong", self.body)
        self.assertEqual(self.ledger.records()[0]["cost"], "0.001")
        self.assert_blocked("wrong")

    def test_error_with_content_stops_queued_requests(self):
        for target in ("reply", "choice"):
            with TemporaryDirectory() as directory:
                reply = {**self.send.return_value, "choices": [dict(self.send.return_value["choices"][0])]}
                (reply if target == "reply" else reply["choices"][0])["error"] = {"code": 503}
                send = Mock(return_value=reply)
                ledger = router.Ledger(directory, 1, send)
                with ThreadPoolExecutor(max_workers=1) as pool:
                    jobs = [pool.submit(ledger.call, name, self.body) for name in ("first", "queued")]
                with self.assertRaises(ValueError):
                    jobs[0].result()
                with self.assertRaisesRegex(RuntimeError, "Dispatch stopped"):
                    jobs[1].result()
                self.assertEqual(send.call_count, 1)
                self.assertNotIn("output", ledger.records()[0])

    def assert_blocked(self, name):
        reopened = router.Ledger(self.directory, "0.04", self.send)
        with self.assertRaisesRegex(RuntimeError, "Unresolved"):
            reopened.call(name, self.body)
        with self.assertRaisesRegex(RuntimeError, "Budget exhausted"):
            reopened.call("fresh", self.body)
        self.assertEqual(self.send.call_count, 1)
