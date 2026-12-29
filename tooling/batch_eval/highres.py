"""One matched synthetic sheet per supported route. No retries or fallback."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import time

from PIL import Image, ImageDraw

from tooling.batch_eval import live, review
from tooling.story_eval import router

ROOT = Path("bench/results/batch-highres")
REFERENCE = live.ROOT / "opening.jpg"
MODELS = (
    ("klein-768", live.KLEIN, "black-forest-labs", "768"),
    ("klein-2k", live.KLEIN, "black-forest-labs", "2K"),
    ("klein-4k", live.KLEIN, "black-forest-labs", "4K"),
    ("flux-31", "black-forest-labs/flux-3-1-image", "black-forest-labs", "2K"),
    ("seedream", "bytedance-seed/seedream-5-0-flash", "seed", "2K"),
    ("qwen", "qwen/qwen-image-2.1-turbo", "alibaba", "2K"),
    ("muse", "meta/muse-image-2", "meta", "2K"),
    ("minimax", "minimax/minimax-h3-image-highspeed", "minimax", "2K"),
    ("riverflow", "sourceful/riverflow-v2.7-pro", "sourceful", "2K"),
)
PROMPT = live.STYLE + (
    "Four separate full-bleed storybook pictures in a precise two by two grid. "
    "Four equal portrait panels, straight cuts exactly halfway across and halfway down. "
    "No gutters, borders, lettering or labels. Keep every object strictly inside its own panel. "
    "Top left: The hedgehog raises a bright orange umbrella beneath a tall sunflower in rain. "
    "Top right: The hedgehog sails in a red paper boat on a blue pond beside a yellow duck. "
    "Bottom left: The hedgehog climbs a mossy hill carrying a small purple kite. "
    "Bottom right: The hedgehog sits under a crescent moon catching a glowing firefly in its paws."
)


def request(model, provider, resolution, reference):
    body = json.loads(live.body(model, PROMPT, reference))
    body["provider"]["only"] = [provider]
    body["resolution"] = resolution
    if provider == "alibaba":
        del body["output_format"]
    if model == "black-forest-labs/flux-3-1-image":
        body["quality"] = "low"
    return json.dumps(body, sort_keys=True).encode()


def run():
    router.api_key()
    reference = REFERENCE.read_bytes()
    receipt = json.loads(REFERENCE.with_name("call-opening.json").read_text())
    if hashlib.sha256(reference).hexdigest() != receipt["image"]:
        raise ValueError("Changed synthetic reference")
    ROOT.mkdir(parents=True, mode=0o700)
    live.ROOT = ROOT
    live.BUDGET = Decimal("10")
    live.RESERVE = Decimal("1")

    def draw(args):
        name, *route = args
        try:
            live.call(name, request(*route, reference), formats=("JPEG", "PNG", "WEBP"), extension="image")
        except Exception as exc:
            print(name, type(exc).__name__, flush=True)
            return
        print(name, "complete", flush=True)

    with ThreadPoolExecutor(len(MODELS)) as pool:
        list(pool.map(draw, MODELS))


def grid():
    rows = []
    for name, *_ in MODELS:
        path = ROOT / f"call-{name}.json"
        if not path.exists():
            continue
        result = json.loads(path.read_text())
        if "image" not in result:
            print(name, "unresolved", result.get("error"))
            continue
        start = time.perf_counter()
        with Image.open(ROOT / f"{name}.image") as picture:
            cells = review.crops(picture.convert("RGB"))
        for i, cell in enumerate(cells):
            cell.save(ROOT / f"{name}-{i}.png")
        elapsed = time.perf_counter() - start
        print(name, result["seconds"], result["cost"], cells[0].size, round(elapsed, 3))
        rows.append((name, cells))
    if not rows:
        return
    canvas = Image.new("RGB", (960, 340 * len(rows)), "white")
    labels = ImageDraw.Draw(canvas)
    for y, (name, cells) in enumerate(rows):
        labels.text((4, y * 340), name, fill="black")
        for x, cell in enumerate(cells):
            cell.thumbnail((240, 320))
            canvas.paste(cell, (x * 240, y * 340 + 18))
    canvas.save(ROOT / "grid.jpg", quality=95)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--live", action="store_true")
    args = cli.parse_args()
    if args.live:
        run()
    grid()
