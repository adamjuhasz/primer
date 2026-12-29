"""Build a private, offline listening page from accepted ten-page runs and saved speech."""
import json
from pathlib import Path

from tooling.story_eval import ten_pages, ten_voice

OUT = Path("bench/results/writer-ten-listen")
SOURCES = (ten_pages.FINAL_ROOT, ten_pages.EXTENDED_ROOT)


def collect(sources=SOURCES):
    books = []
    for source in sources:
        audio = source.with_name(source.name + "-voice")
        if not audio.is_dir():
            continue
        by_model = {}
        for key, job in ten_voice.accepted(source).items():
            clip = audio / f"voice-{key}.mp3"
            receipt = clip.with_suffix(".json")
            if not clip.exists() or not receipt.exists():
                continue
            if (clip.resolve() != clip.absolute() or not clip.is_file()
                    or not 0 < clip.stat().st_size <= 3_000_000):
                raise ValueError("Invalid clip")
            timing = ten_voice.measurement(audio, key, job)
            page = job["page"]
            by_model.setdefault(job["model"], []).append(dict(
                number=job["number"], seconds=timing["duration_s"], lines=page["lines"],
                picture=page["illustration"], clip=f"../{audio.name}/{clip.name}"))
        for model, pages in by_model.items():
            books.append(dict(model=model, source=source.name, pages=pages,
                              seconds=sum(p["seconds"] for p in pages)))
    if not books:
        raise ValueError("No accepted pages with audio")
    return books


HTML = """<!doctype html>
<html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Moss · Listening room</title>
<link rel="icon" href="data:,">
<style>
body{font:18px/1.5 Georgia,serif;color:#253d35;background:#faf8ee;max-width:1000px;margin:2rem auto;padding:0 1rem}
header{position:sticky;top:0;background:#faf8ee;padding:.5rem 0;border-bottom:1px solid #aaa}
button,select{font:16px system-ui;padding:.45em;border:1px solid #82958c;border-radius:6px;background:white;color:inherit}
audio{display:block;width:100%;margin:.6rem 0}
article{display:grid;grid-template-columns:minmax(10em,1fr) 3fr;gap:1em;border-bottom:1px solid #d6ddd4;padding:1em 0}
small,aside{font:14px/1.5 system-ui;color:#4f645b}aside{margin-top:.5em}
p{margin:.15em 0}article.active{background:#e2eee3}button{cursor:pointer}button:disabled{opacity:.5}
@media(max-width:600px){article{display:block}header{position:static}}
</style>
<h1>Moss · Listening room</h1>
<header>
<select id="model" aria-label="Writer"></select>
<select id="page" aria-label="Page"></select>
<button id="compare">Compare this page</button>
<button id="whole">Play whole book</button>
<button id="sample">Play next 3</button>
<audio id="player" controls preload="none"></audio>
<small id="status" aria-live="polite"></small>
</header>
<main id="list"></main>
<script type="application/json" id="data">__BOOKS__</script>
<script>
const books=JSON.parse(document.getElementById('data').textContent);
const get=id=>document.getElementById(id), model=get('model'), page=get('page'),
      player=get('player'), list=get('list'), status=get('status');
let comparing=false, queue=[];
const time=s=>s.toFixed(2)+' s';
function element(tag,text,parent){
  const el=document.createElement(tag);el.textContent=text;parent.append(el);return el;
}
books.forEach((b,i)=>model.add(new Option(b.model+' · '+b.pages.length+' pages · '+time(b.seconds),i)));
for(let i=1;i<=Math.max(...books.flatMap(b=>b.pages.map(p=>p.number)));i++)page.add(new Option('Page '+i,i));
function draw(){
  list.replaceChildren();
  const selected=books[model.value], number=+page.value;
  get('compare').textContent=comparing?'Show book':'Compare this page';
  get('whole').disabled=comparing;
  const entries=comparing?books.flatMap(b=>b.pages.filter(p=>p.number===number).map(p=>[b,p])):
      selected.pages.map(p=>[selected,p]);
  for(const [b,p] of entries){
    const row=element('article','',list);row.id='clip-'+books.indexOf(b)+'-'+p.number;
    const lead=element('div','',row), body=element('div','',row);
    element('button','Play '+p.number+' · '+time(p.seconds),lead).onclick=()=>play([[b,p]]);
    element('p',b.model,lead);
    for(const line of p.lines){
      const text=element('p','',body);element('small',line.cue+'  ',text);
      text.append(document.createTextNode(line.text));
    }
    element('aside',p.picture,body);
  }
}
function next(){
  if(!queue.length)return;
  const [b,p]=queue.shift();
  page.value=p.number;
  status.textContent=b.model+' · Page '+p.number+' · '+time(p.seconds);
  document.querySelector('.active')?.classList.remove('active');
  document.getElementById('clip-'+books.indexOf(b)+'-'+p.number)?.classList.add('active');
  player.src=p.clip;
  player.play().catch(()=>{status.textContent+=' · Press play to continue';});
}
function play(entries){queue=entries;next();}
function stop(){queue=[];player.pause();status.textContent='';}
player.onended=next;
player.onerror=()=>{queue=[];status.textContent='Clip unavailable. Check the local audio folder.';};
model.onchange=()=>{stop();comparing=false;draw();};
page.onchange=()=>{stop();draw();if(!comparing)document.getElementById('clip-'+model.value+'-'+page.value)?.scrollIntoView({block:'center'});};
get('compare').onclick=()=>{stop();comparing=!comparing;draw();};
get('whole').onclick=()=>{const b=books[model.value];play(b.pages.map(p=>[b,p]));};
get('sample').onclick=()=>{
  const b=books[model.value];
  const entries=comparing?books.flatMap(book=>book.pages.filter(p=>p.number===+page.value).map(p=>[book,p])):
      b.pages.filter(p=>p.number>=+page.value).map(p=>[b,p]);
  play(entries.slice(0,3));
};
draw();
</script></html>
"""


def build(books, output=OUT):
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    if output.resolve() != output.absolute():
        raise ValueError("Linked output directory")
    data = json.dumps(books, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    path = output / "index.html"
    if path.is_symlink():
        raise ValueError("Linked output file")
    path.write_text(HTML.replace("__BOOKS__", data), encoding="utf-8")
    return path


if __name__ == "__main__":
    for sources, folder in ((SOURCES, OUT), ((ten_pages.BOTH_ROOT,), OUT.with_name("writer-ten-both-listen"))):
        if any(source.with_name(source.name + "-voice").is_dir() for source in sources):
            books = collect(sources)
            print(build(books, folder), len(books), "books", sum(len(b["pages"]) for b in books), "clips")
