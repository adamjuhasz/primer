"""Nine matched Moss sheets. Explicit live opt-in, otherwise offline review only."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import time

from PIL import Image, ImageDraw, ImageOps

from . import live, review
from tooling.story_eval import router

SOURCE = Path("bench/results/reader-moss/story-1")
ROOT = Path("bench/results/refill-sheets")
MODELS = (
    ("muse", "meta/muse-image-2", "meta"),
    ("klein", live.KLEIN, "black-forest-labs"),
    ("flux", "black-forest-labs/flux-3-1-image", "black-forest-labs"),
)
ANCHORS = {
    4: "d63afb05696027434f59dd8e8d7953ab7c5dfd5de6b005cdbe53010a72d076fa",
    8: "ceddcf1d6286ab5c588ef997eb5bfda6cb79fd761cb4e2bbdee02225e87a7140",
    12: "51c356d4028ca8758dc04330121b1652e1fa54b1b6848280850300498f10ca87",
}
SCENES_HASH = "580d9f0135a664a72e4644f3b11ff6b07dd38d37bf854a6ff240e5b7e761142d"


def inputs():
    scenes = [(SOURCE / f"{n}-scene").read_bytes() for n in range(4, 16)]
    if hashlib.sha256(b"\n".join(scenes)).hexdigest() != SCENES_HASH:
        raise ValueError("Changed scenes")
    references = {}
    for start, digest in ANCHORS.items():
        ref = (SOURCE / f"{start-1}-page").read_bytes()
        if hashlib.sha256(ref).hexdigest() != digest:
            raise ValueError("Changed anchor")
        with Image.open(io.BytesIO(ref)) as image:
            if image.size != (480, 640) or image.format != "JPEG":
                raise ValueError("Unexpected anchor")
        references[start] = ref
    return scenes, references


def prompt(start):
    scenes, _ = inputs()
    if start not in ANCHORS:
        raise ValueError("Unknown block")
    text = ("Four separate full-bleed picture book pages in one precise two by two grid. "
            "Four equal portrait panels, straight cuts exactly halfway across and halfway down. "
            "No gutters, borders, lettering or labels. Keep all objects inside their own panel. "
            "Use the reference for Moss's character design and cut-paper texture only. "
            "Rebuild the entire background, pose and camera angle for each event. "
            "Show one large readable action, a clear silhouette and a simple setting in each panel. ")
    positions = ("Top left", "Top right", "Bottom left", "Bottom right")
    return text + " ".join(f"{position}: {scene.decode()}." for position, scene in
                           zip(positions, scenes[start-4:start]))


def request(model, provider, start, reference):
    body = json.loads(live.body(model, prompt(start), reference))
    body["provider"]["only"] = [provider]
    body["resolution"] = "2K"
    if model == MODELS[2][1]:
        body["quality"] = "low"
    return json.dumps(body, sort_keys=True).encode()


def split(name, data):
    start = time.perf_counter()
    with Image.open(io.BytesIO(data)) as image:
        cells = review.crops(image.convert("RGB"))
    for i, cell in enumerate(cells):
        cell.save(ROOT / f"{name}-{i}.jpg", quality=90)
    return dict(crop_seconds=round(time.perf_counter()-start, 5), cells=[c.size for c in cells])


def run():
    router.api_key()
    _, refs = inputs()
    jobs = [(f"{name}-{start}", request(model, provider, start, refs[start]))
            for start in ANCHORS for name, model, provider in MODELS]
    if len(jobs) != 9 or len({name for name, _ in jobs}) != 9:
        raise ValueError("Expected nine unique calls")
    ROOT.mkdir(parents=True, mode=0o700)
    live.RESERVE = Decimal("1")
    live.BUDGET = Decimal("9")

    def draw(job):
        name, body = job
        data = live.call(name, body, folder=ROOT)
        result = split(name, data)
        router.write(ROOT / f"crop-{name}.json", result)
        print(name, result, flush=True)

    with ThreadPoolExecutor(3) as pool:
        for offset in range(0, 9, 3):
            for future in [pool.submit(draw, job) for job in jobs[offset:offset+3]]:
                future.result()


def grid():
    for start in ANCHORS:
        canvas = Image.new("RGB", (960, 1020), "white")
        labels = ImageDraw.Draw(canvas)
        for row, (model, _, _) in enumerate(MODELS):
            name = f"{model}-{start}"
            receipt = json.loads((ROOT / f"call-{name}.json").read_text())
            data = (ROOT / f"{name}.jpg").read_bytes()
            if hashlib.sha256(data).hexdigest() != receipt["image"]:
                raise ValueError("Changed sheet")
            labels.text((0, row * 340), name, fill="black")
            for i, cell in enumerate(review.crops(Image.open(io.BytesIO(data)))):
                canvas.paste(ImageOps.fit(cell, (240, 320)), (i * 240, row * 340 + 18))
            crop = json.loads((ROOT / f"crop-{name}.json").read_text())
            print(name, receipt["seconds"], crop["crop_seconds"], receipt["cost"], receipt["size"])
        canvas.save(ROOT / f"grid-{start}.jpg", quality=95)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    if parser.parse_args().live:
        run()
    grid()
