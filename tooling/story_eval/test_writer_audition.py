"""Offline synthetic trials only. No microphone, network or browser required."""
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from tooling.story_eval import writer_audition as player


def write(path, **values):
    path.write_text(json.dumps(values))


@unittest.skipUnless(shutil.which("ffmpeg"), "Requires local ffmpeg")
class AuditionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mp3 = subprocess.check_output(
            ["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono",
             "-t", "0.5", "-c:a", "libmp3lame", "-b:a", "32k", "-f", "mp3", "pipe:1"])
        out = io.BytesIO()
        Image.new("RGB", (24, 32), "orange").save(out, "JPEG")
        cls.jpeg = out.getvalue()

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.run1 = self.book(1)
        self.first = self.run1 / "page-01"

    def book(self, i):
        model = player.trial.MODELS[i-1]
        run = self.root / f"run-{i:02}"
        run.mkdir()
        write(run / "status.json", model=model, complete=True)
        for n in range(1, 11):
            folder = run / f"page-{n:02}"
            folder.mkdir()
            page = dict(illustration="Maple stands beside a door", memory={"remember": "omit me"},
                        lines=[dict(cue="natural", text=f"Page {n}!"),
                               dict(cue="excited", text="</script><script>bad()</script> & café")])
            speech = player.trial.story.script(page)
            write(folder / "writer-0.json", model=model, page=page, speech=speech, usd="0.01",
                  request="never export this", response="private")
            write(folder / "call-draw.json", image=sha256(self.jpeg).hexdigest(), size=[24, 32], format="JPEG")
            (folder / "draw.jpg").write_bytes(self.jpeg)
            raw = json.dumps(dict(model="elevenlabs/eleven-v4-turbo", voice="sarah", input=speech,
                                  response_format="mp3", provider=dict(data_collection="deny"))).encode()
            write(run / f"voice-{n}.json", duration=.55, sha=sha256(raw).hexdigest())
            (run / f"voice-{n}.mp3").write_bytes(self.mp3)
        return run

    def test_retry_complete_only_private_and_script_safe(self):
        (self.first / "writer-0.json").rename(self.first / "writer-1.json")
        write(self.first / "writer-0.json", model=player.trial.MODELS[0], usd="0.01", rejected=True)
        (self.root / "run-02").mkdir()
        write(self.root / "run-02/status.json", complete=False)
        (self.root / "run-03").mkdir()
        self.assertEqual(player.build(self.root), 1)
        path = self.root / "listen.html"
        self.assertEqual(path.stat().st_mode & 0o077, 0)
        html = path.read_text()
        self.assertNotIn("<script>bad()", html)
        self.assertNotIn("never export this", html)
        self.assertNotIn("omit me", html)
        self.assertNotIn("autoplay", html)
        self.assertIn("default-src 'none'", html)
        data = json.loads(re.search(r'id="data">(.*?)</script>', html).group(1))
        self.assertEqual(len(data[0]["pages"]), 10)
        self.assertEqual(data[0]["pages"][9]["lines"], ["Page 10!", "</script><script>bad()</script> & café"])

    def test_missing_voice_or_changed_image_preserves_prior_copy(self):
        out = self.root / "listen.html"
        out.write_text("last valid book")
        (self.run1 / "voice-1.mp3").unlink()
        with self.assertRaises(ValueError):
            player.build(self.root)
        (self.first / "draw.jpg").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "hash"):
            player.build(self.root)
        self.assertEqual(out.read_text(), "last valid book")

    def test_reject_ambiguous_writer_and_sensitive_text(self):
        path = self.first / "writer-0.json"
        shutil.copyfile(path, self.first / "writer-1.json")
        with self.assertRaisesRegex(ValueError, "retry"):
            player.build(self.root)
        (self.first / "writer-1.json").unlink()
        row = json.loads(path.read_text())
        row["page"]["illustration"] = "Bearer synthetic"
        write(path, **row)
        with self.assertRaisesRegex(ValueError, "story text"):
            player.build(self.root)

    def test_refuse_linked_picture_and_corrupt_clip(self):
        path = self.first / "draw.jpg"
        path.unlink()
        path.symlink_to(self.run1 / "page-02/draw.jpg")
        with self.assertRaises(ValueError):
            player.build(self.root)
        path.unlink()
        path.write_bytes(self.jpeg)
        (self.run1 / "voice-1.mp3").write_bytes(b"ID3broken")
        with self.assertRaisesRegex(ValueError, "audio"):
            player.build(self.root)
        write(self.run1 / "voice-1.json", sha="wrong", duration=1)
        with self.assertRaisesRegex(ValueError, "receipt"):
            player.build(self.root)

    @unittest.skipUnless(shutil.which("node"), "Requires local Node")
    def test_player_navigation_in_stub_dom(self):
        self.book(2)
        self.assertEqual(player.build(self.root), 2)
        html = (self.root / "listen.html").read_text()
        js = html.split("<script>")[1].split("</script>")[0]
        data = re.search(r'id="data">(.*?)</script>', html).group(1)
        stub = """
const assert=require("node:assert/strict");
let calls=0;
const nodes={};
function node(){return {children:[],appendChild(x){this.children.push(x)},setAttribute(){},
  pause(){this.paused=true},play(){calls++;this.paused=false;return Promise.resolve()}}}
const document={createElement:node,getElementById:id=>nodes[id]??=node()};
document.getElementById("data").textContent=""" + json.dumps(data) + ";"
        actions = """
assert.equal(calls,0);assert.equal(reveal.checked,false);assert.match(nodes.mark.textContent,/^Writer /);
pages[6].onclick();writers[1].onclick();assert.equal(p,6);assert.equal(w,1);assert.equal(calls,0);
reveal.checked=true;reveal.onchange();assert.ok(nodes.mark.textContent.includes(books[1].name));
mode.value="compare";voice.play();voice.onended();assert.equal(w,0);assert.equal(p,6);
assert.equal(calls,2);voice.onended();assert.equal(calls,2);
mode.value="book";mode.onchange();voice.onended();assert.equal(w,0);assert.equal(p,7);
voice.onended();voice.onended();voice.onended();assert.equal(p,9);assert.equal(calls,5);
assert.equal(nodes.next.disabled,true);mode.value="single";voice.onended();assert.equal(calls,5);
"""
        subprocess.run(["node", "-"], input=stub + js + actions, text=True, check=True, timeout=8)


if __name__ == "__main__":
    unittest.main()
