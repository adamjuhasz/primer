"""Opt-in retrieval diagnostic using only three pinned synthetic four-panel sheets."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path

from PIL import Image, ImageDraw

from tooling.batch_eval import highres, live, review
from tooling.story_eval import router

ROOT = Path("bench/results/panel-memory")
SOURCES = {
    "muse": "245e317c97ecd77bb4c027c7418ed836e0ef7f6474bc0b6106f72792a9ac589b",
    "klein-2k": "dcc6f068fa1792eb7477a674ef696cb8029c66975a3118d9853e791fed1a0217",
    "flux-31": "af76045e4a61f20d994de503192b909f986984dee7644f25e610ea689c07c477",
}
ORDERS = ((1, 3, 2, 0), (2, 0, 3, 1), (3, 1, 0, 2), (0, 2, 1, 3))
PROMPT = live.STYLE + (
    "The reference is the previous page. Use ONLY its bottom-right picture if there are four, "
    "or the sole picture if there is one. Identify the main object the hedgehog interacts with "
    "in that picture, excluding clothing. Keep that exact object, including its shape and color. "
    "Draw a NEW page of four separate full-bleed illustrations in a precise two by two grid. "
    "Equal portrait panels, cuts exactly halfway across and down, no borders, gutters or text. "
    "Top left: Inside a cozy bakery, the hedgehog shows that object prominently to a rabbit baker "
    "in a white chef hat beside shelves of bread. Show no objects from the other pictures. "
    "Top right: The rabbit kneads dough at a counter while the hedgehog watches. "
    "Bottom left: The hedgehog peeks into a brick oven. "
    "Bottom right: The two friends share a warm loaf at a table."
)


def sheet(name):
    raw = (highres.ROOT / f"{name}.image").read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCES[name]:
        raise ValueError("Unexpected source")
    with Image.open(io.BytesIO(raw)) as image:
        return image.convert("RGB")


def variants(source, order):
    cells = review.crops(source)
    w, h = cells[0].size
    page = Image.new("RGB", (2*w, 2*h))
    for i, index in enumerate(order):
        page.paste(cells[index].crop((0, 0, w, h)), ((i % 2)*w, (i // 2)*h))
    refs = {}
    for key, image in (("sheet", page), ("crop", review.crops(page)[3])):
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=95, subsampling=0)
        refs[key] = buffer.getvalue()
    return refs


def request(name, reference):
    route, = [row[1:] for row in highres.MODELS if row[0] == name and name in SOURCES]
    body = json.loads(highres.request(*route, reference))
    body["prompt"] = PROMPT
    if body["resolution"] != "2K" or body["output_format"] != "jpeg":
        raise ValueError("Unexpected route")
    return json.dumps(body, sort_keys=True).encode()


def run():
    router.api_key()
    sources = {name: sheet(name) for name in SOURCES}
    ROOT.mkdir(parents=True, mode=0o700)  # one shot only, even after interruption

    def draw(name):
        for i, order in enumerate(ORDERS):
            refs = variants(sources[name], order)
            for mode in (("sheet", "crop") if i % 2 == 0 else ("crop", "sheet")):
                label = f"{i}-{mode}"
                try:
                    live.call(label, request(name, refs[mode]), folder=ROOT / name)
                except Exception as exc:
                    print(name, label, type(exc).__name__, flush=True)
                    return
                print(name, label, "ok", flush=True)

    previous = live.RESERVE, live.BUDGET
    try:
        live.RESERVE = Decimal("0.25")
        live.BUDGET = Decimal("2")  # separate locked ledger per model
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(draw, SOURCES))
    finally:
        live.RESERVE, live.BUDGET = previous


def comparison():
    """Summarize only previously completed, matched pairs for offline review."""
    canvas = Image.new("RGB", (3*480, 4*246), "white")
    labels = ImageDraw.Draw(canvas)
    for col, name in enumerate(SOURCES):
        source = sheet(name)
        for row, target in enumerate(review.crops(source)):
            for index, mode in enumerate(("target", "sheet", "crop")):
                if mode == "target":
                    frame = target
                else:
                    path = ROOT / name / f"{row}-{mode}.jpg"
                    if not path.exists():
                        continue
                    with Image.open(path) as output:
                        frame = review.crops(output)[0]
                x, y = col*480 + index*158, row*246
                labels.text((x+3, y+3), f"{name} / {mode}", fill="black")
                frame.thumbnail((156, 214))
                canvas.paste(frame, (x, y+22))
    canvas.save(ROOT / "panel-memory.jpg", quality=92)


def previews():
    paths = sorted(ROOT.glob("*/*.jpg"), key=lambda path: hashlib.sha256(path.read_bytes()).digest())
    for i, path in enumerate(paths):
        with Image.open(path) as picture:
            if i % 6 == 0:
                canvas = Image.new("RGB", (1200, 1120), "white")
            picture.thumbnail((400, 536))
            x, y = i % 3 * 400, i % 6 // 3 * 560
            ImageDraw.Draw(canvas).text((x+5, y), str(i+1), fill="black")
            canvas.paste(picture, (x, y+20))
            if i % 6 == 5 or i == len(paths)-1:
                canvas.save(ROOT / f"blind-{i//6}.jpg", quality=93)
    (ROOT / "key.json").write_text(json.dumps([str(p.relative_to(ROOT)) for p in paths], indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    if parser.parse_args().live:
        run()
    previews()
    comparison()
