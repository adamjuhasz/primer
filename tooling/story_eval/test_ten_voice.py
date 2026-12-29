"""Synthetic receipts and in-memory provider replies only."""
import csv
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from tooling.story_eval import ten_voice as voice


def mock_speech(key, page):
    text = voice.story.script(page)
    payload = dict(model="elevenlabs/eleven-v4-turbo", voice="sarah", input=text,
                   response_format="mp3", provider=dict(data_collection="deny"))
    row = dict(reserved="0.10", duration=2.5, seconds=1.25,
               sha=hashlib.sha256(json.dumps(payload).encode()).hexdigest(),
               estimate=str(voice.RATE * len(text)))
    (voice.story.ROOT / f"voice-{key}.json").write_text(json.dumps(row))
    return 2.5


class VoiceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.src = self.root / "fixture"
        self.out = self.root / "audio"
        folder = self.src / "run-01"
        folder.mkdir(parents=True)
        self.page = dict(lines=[dict(cue="natural", text="Can you hear it?"),
                                dict(cue="whispering", text="Tiny toes!")])
        self.batch = dict(model=voice.ten_pages.RHYTHM_MODELS[0], usd="0.02",
                          pages=[self.page]*10, speech=["Can you hear it? [whispering] Tiny toes!"]*10)
        self.opening = folder / "opening.json"
        self.opening.write_text(json.dumps(self.batch))
        self.continuation = folder / "continuation.json"
        self.continuation.write_text(json.dumps(dict(model=self.batch["model"], rejected=True)))
        allowed = patch.object(voice, "SOURCES", (self.src,))
        allowed.start()
        self.addCleanup(allowed.stop)

    def test_only_accepted_and_exact_speech(self):
        self.assertRaises(ValueError, voice.accepted, self.root)
        self.assertEqual(len(voice.accepted(self.src)), 10)
        self.continuation.write_text(json.dumps(self.batch))
        self.assertEqual(len(voice.accepted(self.src)), 20)
        for changed in [dict(speech=["incorrect"]*10), dict(usd="NaN"), dict(truncated=True),
                        dict(error="Timeout"), dict(rejected=True)]:
            self.opening.write_text(json.dumps(dict(self.batch, **changed)))
            self.assertRaises(ValueError, voice.accepted, self.src)

    @patch.object(voice.shutil, "which", return_value="ffprobe")
    @patch.object(voice.story, "speak", side_effect=mock_speech)
    def test_isolation_summary_and_no_retry(self, send, _):
        jobs = voice.accepted(self.src)
        old = voice.story.ROOT
        voice.synthesize(self.out, jobs)
        self.assertEqual(voice.story.ROOT, old)
        self.assertRaises(FileExistsError, voice.synthesize, self.out, jobs)
        self.assertEqual(send.call_count, 10)
        voice.report(self.out, jobs)
        with (self.out / "durations.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 10)
        self.assertNotIn("Tiny", str(rows))
        self.assertEqual(rows[0]["words"], "6")
        self.assertEqual(rows[0]["lines"], "2")
        self.assertEqual(Decimal(rows[0]["page_est_usd"]),
                         Decimal("0.01") + len(self.batch["speech"][0])*voice.RATE)
        metrics = json.loads((self.out / "summary.json").read_text())
        self.assertEqual(metrics["overall"]["duration_s"]["mean"], 2.5)
        self.assertEqual(metrics["models"][self.batch["model"]]["pages"], 10)
        for i, row in enumerate(rows):
            row["latency_s"] = i+1
        self.assertEqual(voice.summarize(rows)["latency_s"], dict(min=1, mean=5.5, p90=9, max=10))

    @patch.object(voice.shutil, "which", return_value="ffprobe")
    def test_stop_on_uncertainty_or_over_budget(self, _):
        jobs = voice.accepted(self.src)
        with patch.object(voice, "BUDGET", Decimal("0.10")), \
                patch.object(voice.story, "speak", side_effect=mock_speech) as send:
            self.assertRaises(RuntimeError, voice.synthesize, self.out, jobs)
            self.assertEqual(send.call_count, 1)
        def bad_price(key, page):
            (voice.story.ROOT / f"voice-{key}.json").write_text('{"estimate":"NaN"}')
        for i, failure in enumerate((TimeoutError(), bad_price)):
            with patch.object(voice.story, "speak", side_effect=failure) as send:
                self.assertRaises((TimeoutError, KeyError, ValueError), voice.synthesize, self.root / str(i), jobs)
                self.assertLessEqual(send.call_count, 8)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires local ffmpeg")
    def test_real_helper_and_probe_with_silent_synthetic_reply(self):
        audio = subprocess.check_output(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                                         "anullsrc=r=24000:cl=mono", "-t", "1", "-f", "mp3", "pipe:1"])
        conn = Mock()
        conn.getresponse.return_value.status = 200
        conn.getresponse.return_value.read.return_value = audio
        jobs = voice.accepted(self.src)
        with patch.object(voice.story.http.client, "HTTPSConnection", return_value=conn), \
                patch.object(voice.router, "api_key", return_value="offline-fixture"):
            voice.synthesize(self.out, {"01-01": jobs["01-01"]})
        self.assertEqual(conn.request.call_count, 1)
        row = voice.measurement(self.out, "01-01", jobs["01-01"])
        self.assertAlmostEqual(row["duration_s"], 1, delta=.15)

    def test_cli_offline_by_default_and_rejects_nonpipe_live_input(self):
        argv = ["ten_voice", "--source", str(self.src)]
        with patch.object(voice.os, "umask"), patch.object(voice, "synthesize") as send, \
                patch.object(voice, "report") as report, patch.object(voice.sys, "argv", argv), \
                patch.object(voice.sys, "stderr"), patch.object(voice.sys, "stdin") as stdin:
            voice.main()
            report.assert_called_once()
            argv.append("--live")
            with patch.object(voice.stat, "S_ISFIFO", return_value=False), \
                    patch.object(voice.os, "fstat"):
                self.assertRaises(SystemExit, voice.main)
            send.assert_not_called()
            stdin.readline.assert_not_called()
