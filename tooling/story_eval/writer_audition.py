"""Make a private offline listening copy from completed ten-page writer trials."""
import base64
from hashlib import sha256
import io
import json
import math
import os
from pathlib import Path
import re
import subprocess
from tempfile import NamedTemporaryFile

from PIL import Image

from tooling.story_eval import writer_window as trial

NAMES = {
    "openai/gpt-6.1-terra": "GPT-6.1 Terra", "openai/gpt-6-luna": "GPT-6 Luna",
    "meta/muse-glimmer-1.5": "Muse Glimmer 1.5", "meta/muse-ember-1.1": "Muse Ember 1.1",
    "minimax/minimax-m4": "MiniMax M4", "mistralai/mistral-5-flash": "Mistral 5 Flash",
    "google/gemini-3.5-flash-lite": "Gemini 3.5 Flash Lite",
    "google/gemini-3.8-flash": "Gemini 3.8 Flash",
    "deepseek/deepseek-v4.1-flash-1214:exacto": "DeepSeek V4.1 Flash · Exacto",
}
# Keep blind labels stable as more writers finish without using submission order.
ORDER = sorted(NAMES, key=lambda name: sha256(("maple-audition/" + name).encode()).digest())
TOKEN = re.compile(rb"(?i)sk-or-|bearer\s+|api[_ -]?key\b|https?://")


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path, limit):
    check(path.is_file() and path.resolve() == path and 0 < path.stat().st_size <= limit,
          "Missing, linked or oversized trial file")
    with path.open("rb") as f:
        data = f.read(limit + 1)
    check(0 < len(data) <= limit, "Bad trial file length")
    return data


def receipt(path):
    row = json.loads(read(path, 131072))
    check(isinstance(row, dict), "Invalid receipt")
    return row


def encoded(raw):
    check(not re.search(rb"(?i)sk-or-|bearer\s+|api[_ -]?key\b", raw), "Unsafe media")
    return base64.b64encode(raw).decode("ascii")


def image(folder):
    meta = receipt(folder / "call-draw.json")
    raw = read(folder / "draw.jpg", 2_000_000)
    check("error" not in meta and meta.get("image") == sha256(raw).hexdigest(), "Wrong image hash")
    with Image.open(io.BytesIO(raw), formats=["JPEG"]) as picture:
        check(max(picture.size) <= 2048 and picture.width < picture.height and raw.endswith(b"\xff\xd9")
              and list(picture.size) == meta.get("size") and meta.get("format") == "JPEG",
              "Wrong image dimensions or format")
        picture.load()
    return encoded(raw)


def audio(run, n, speech):
    # voice-N.sha covers the request, not the MP3. Decode the local clip separately.
    request = dict(model="elevenlabs/eleven-v4-turbo", voice="sarah", input=speech,
                   response_format="mp3", provider=dict(data_collection="deny"))
    meta = receipt(run / f"voice-{n}.json")
    duration = float(meta["duration"])
    check("error" not in meta and 0 < duration <= 120 and
          meta.get("sha") == sha256(json.dumps(request).encode()).hexdigest(), "Wrong speech receipt")
    raw = read(run / f"voice-{n}.mp3", 3_000_000)
    decoded = subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-xerror", "-protocol_whitelist", "pipe",
         "-f", "mp3", "-i", "pipe:0", "-map", "0:a:0", "-t", "121", "-ar", "8000",
         "-ac", "1", "-f", "s16le", "pipe:1"], input=raw, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, timeout=10)
    check(decoded.returncode == 0 and decoded.stdout and
          math.isclose(len(decoded.stdout) / 16000, duration, abs_tol=.1), "Invalid audio or duration")
    return encoded(raw)


def page(run, n, model):
    folder = run / f"page-{n:02}"
    first = receipt(folder / "writer-0.json")
    retry = folder / "writer-1.json"
    if retry.exists():
        check(first.get("rejected") and "page" not in first and "error" not in first and
              first.get("model") == model and "usd" in first, "Unexpected writer retry")
        first = receipt(retry)
    check(first.get("model") == model and "page" in first and "usd" in first and
          "error" not in first and not first.get("rejected"), "No accepted page")
    data = first["page"]
    lines = [line["text"] for line in data["lines"]]
    alt = data["illustration"]
    check(len(lines) == 2 and all(isinstance(v, str) and v.strip() and not TOKEN.search(v.encode())
                                  for v in [*lines, alt])
          and max(map(len, lines)) <= 120 and len(alt) <= 240, "Bad story text")
    speech = trial.story.script(data)
    check(first["speech"] == speech, "Script mismatch")
    return dict(lines=lines, alt=alt, jpeg=image(folder), mp3=audio(run, n, speech))


def collect(root):
    books = []
    for i, model in enumerate(trial.MODELS, 1):
        run = root / f"run-{i:02}"
        if not (run / "status.json").exists():
            continue
        status = receipt(run / "status.json")
        if status.get("complete") is not True:
            continue
        check("error" not in status and status["model"] == model, "Unexpected completed run")
        books.append(dict(label="Writer " + chr(65 + ORDER.index(model)), name=NAMES[model],
                          pages=[page(run, n, model) for n in range(1, 11)]))
    check(books, "No completed books")
    return sorted(books, key=lambda b: b["label"])


def build(root):
    root = Path(root).absolute()
    check(root.resolve() == root, "Linked trial directory")
    books = collect(root)
    # Keep even a literal closing script tag inert inside the JSON data block.
    data = json.dumps(books, ensure_ascii=True, separators=(",", ":")).replace("<", r"\u003c")
    check(len(data) <= 128 * 1024 * 1024, "Book collection too large")
    output = root / "listen.html"
    f = NamedTemporaryFile("w", encoding="utf-8", dir=root, delete=False)
    try:
        with f:
            f.write(HTML.replace("BOOKS_JSON", data))
        os.replace(f.name, output)
    finally:
        Path(f.name).unlink(missing_ok=True)
    return len(books)


HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; media-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Maple and the tiny door</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#f8f4e9;color:#34291e;font:16px/1.45 system-ui,sans-serif}
main{max-width:1090px;margin:auto;padding:clamp(14px,3vw,40px)}
header,nav,.row{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
h1,p{margin:0}h1{font:normal clamp(1.65rem,3vw,2.2rem) Georgia,serif}
small,label,select{color:#635642;font-size:.9rem}
nav{border-block:1px solid #dbd3bf;margin:18px 0 24px;padding:10px 0;justify-content:flex-start}
button,select{font:inherit;color:inherit;background:none;border:1px solid #cfc2ac;border-radius:12px;min-height:42px;padding:6px 13px;cursor:pointer}
button:hover:enabled{border-color:#3f5840}
button[aria-pressed=true]{background:#3e5744;color:white;border-color:#3e5744}
button:disabled{opacity:.4;cursor:default}
input{accent-color:#3e5744}
article{display:grid;grid-template-columns:1fr 1fr;align-items:center;gap:clamp(25px,5vw,70px)}
img{display:block;width:100%;height:auto;max-height:74vh;object-fit:contain}
#mark{color:#86502e;letter-spacing:.06em;font-weight:600}
#words{font:normal clamp(1.65rem,3vw,2.2rem)/1.25 Georgia,serif;margin:24px 0 32px;overflow-wrap:anywhere}
#words p+p{margin-top:.5em}
audio{display:block;width:100%;margin:12px 0 22px}
select{margin-left:6px}
#pages{display:grid;grid-template-columns:repeat(10,1fr);gap:2px;margin-top:13px}
#pages button{padding:3px;border-color:transparent}
@media(max-width:760px){
article{display:block}img{height:40svh;margin-bottom:16px}
nav{gap:5px;margin:12px 0}nav button{padding:5px 10px}
#words{font-size:1.48rem;margin:12px 0 20px}
audio{margin:8px 0 14px}select{padding:4px 6px}}
</style></head>
<body><main>
<header><h1>Maple and the tiny door</h1><label><input id="reveal" type="checkbox" autocomplete="off"> Show writer names</label></header>
<nav id="writers" aria-label="Compare writers on this page"></nav>
<article><img id="art" alt="">
<section><p id="mark" aria-live="polite"></p><div id="words"><p id="one"></p><p id="two"></p></div>
<label>Listen to <select id="mode">
<option value="book">This book from here</option>
<option value="compare">This page across writers</option>
<option value="single">Just this page</option>
</select></label>
<audio id="voice" controls preload="metadata" aria-label="Read aloud"></audio>
<div class="row"><button id="prev">← Back</button><small id="note" role="status"></small><button id="next">Next →</button></div>
<div id="pages" role="group" aria-label="Go to page"></div></section></article>
</main>
<script type="application/json" id="data">BOOKS_JSON</script>
<script>
"use strict";
const el=id=>document.getElementById(id), books=JSON.parse(el("data").textContent);
const voice=el("voice"), mode=el("mode"), reveal=el("reveal");
let w=0,p=0,compared=0;
reveal.checked=false;
mode.value="book";
function buttons(parent,items,select){
  return items.map((item,i)=>{
    const b=document.createElement("button");
    b.textContent=String(i+1);
    b.onclick=()=>select(i);
    el(parent).appendChild(b);
    return b;
  });
}
const writers=buttons("writers",books,i=>show(i,p,!voice.paused));
const pages=buttons("pages",books[0].pages,i=>show(w,i,!voice.paused));
const title=i=>reveal.checked?books[i].name:books[i].label;
function labels(){
  writers.forEach((b,i)=>{b.textContent=title(i);b.setAttribute("aria-pressed",i===w)});
  pages.forEach((b,i)=>b.setAttribute("aria-pressed",i===p));
  el("mark").textContent=title(w)+"  ·  Page "+(p+1)+" of "+pages.length;
}
function show(writer,page,play,count=0){
  voice.pause();
  w=writer;p=page;compared=count;
  const entry=books[w].pages[p];
  el("one").textContent=entry.lines[0];el("two").textContent=entry.lines[1];
  el("art").alt=entry.alt;el("art").src="data:image/jpeg;base64,"+entry.jpeg;
  el("prev").disabled=p===0;el("next").disabled=p===pages.length-1;
  el("note").textContent="";
  labels();
  voice.src="data:audio/mpeg;base64,"+entry.mp3;
  if(play)voice.play().catch(e=>{if(e.name!=="AbortError")el("note").textContent="Press play to continue"});
}
reveal.onchange=labels;
mode.onchange=()=>{compared=0};
el("prev").onclick=()=>show(w,p-1,!voice.paused);
el("next").onclick=()=>show(w,p+1,!voice.paused);
voice.onended=()=>{
  if(mode.value==="book" && p+1<pages.length)show(w,p+1,true);
  else if(mode.value==="compare" && compared+1<books.length)show((w+1)%books.length,p,true,compared+1);
  else {compared=0;el("note").textContent="Finished"}
};
voice.onplay=()=>{el("note").textContent=""};
show(0,0,false);
</script></body></html>
"""


if __name__ == "__main__":
    print("Complete books:", build(trial.ROOT), "·", trial.ROOT / "listen.html")
