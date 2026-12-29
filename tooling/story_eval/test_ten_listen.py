import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tooling.story_eval import ten_listen as audition


class ListenTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name).resolve()
        self.sources = [self.root / name for name in ("final", "extended")]
        self.job = dict(model="writer", number=1, page=dict(
            illustration="Moss raises a leaf", lines=[dict(cue="natural", text="Hello!")]))
        for name, value in (("accepted", {"01-01": self.job}), ("measurement", {"duration_s": 1.25})):
            mock = patch.object(audition.ten_voice, name, return_value=value)
            mock.start()
            self.addCleanup(mock.stop)

    def audio(self, index):
        root = self.root / (self.sources[index].name + "-voice")
        root.mkdir()
        clip = root / "voice-01-01.mp3"
        clip.write_bytes(b"fixture")
        clip.with_suffix(".json").write_text("{}")
        return clip

    def test_second_source_added_when_available(self):
        self.audio(0)
        first, = audition.collect(self.sources)
        self.assertEqual(first["seconds"], 1.25)
        self.assertEqual(first["pages"][0]["clip"], "../final-voice/voice-01-01.mp3")
        self.audio(1)
        self.assertEqual([book["source"] for book in audition.collect(self.sources)], ["final", "extended"])

    def test_partial_or_linked_clips(self):
        clip = self.audio(0)
        clip.with_suffix(".json").unlink()
        with self.assertRaises(ValueError):
            audition.collect(self.sources)
        clip.with_suffix(".json").write_text("{}")
        clip.unlink()
        clip.symlink_to(clip.with_suffix(".json"))
        with self.assertRaises(ValueError):
            audition.collect(self.sources)

    def test_offline_page_preserves_lines_and_escapes_script_terminator(self):
        self.audio(0)
        self.job["page"]["lines"].append(dict(cue="gently", text="</script>"))
        books = audition.collect(self.sources)
        result = audition.build(books, self.root / "output")
        markup = result.read_text()
        data = markup.split('id="data">')[1].split("</script>")[0]
        self.assertEqual(json.loads(data), books)
        self.assertIn("Play whole book", markup)
        self.assertIn("Play next 3", markup)
        self.assertIn("Compare this page", markup)
        self.assertNotIn("https:", markup)
