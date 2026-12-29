"""Offline review of synthetic image batches. Only derived previews are written."""
from pathlib import Path
import json
import time

from PIL import Image, ImageDraw

ROOT = Path("bench/results/batch-eval")


def crops(image):
    width, height = image.size
    xs, ys = (0, width // 2, width), (0, height // 2, height)
    return [image.crop((xs[x], ys[y], xs[x+1], ys[y+1])) for y in range(2) for x in range(2)]


def review():
    groups = []
    for name in ("chain", "shared", "sheet", "gemini"):
        if not (ROOT / f"wall-{name}.json").exists():
            continue
        if name == "sheet":
            start = time.perf_counter()
            with Image.open(ROOT / "sheet.jpg") as image:
                pages = crops(image)
            for i, page in enumerate(pages):
                page.save(ROOT / f"crop-{i}.jpg", quality=95)
            print("Crop + JPEG seconds", round(time.perf_counter() - start, 4))
        else:
            pages = [Image.open(ROOT / f"{name}-{i}.jpg") for i in range(4)]
        rows = [json.loads(p.read_text()) for p in ROOT.glob(f"call-{name}*.json")]
        wall = json.loads((ROOT / f"wall-{name}.json").read_text())["seconds"]
        print(name, wall, [r["seconds"] for r in rows], sum(float(r["cost"]) for r in rows), pages[0].size)
        groups.append((name, pages))
    canvas = Image.new("RGB", (960, 340 * len(groups)), "white")
    labels = ImageDraw.Draw(canvas)
    for row, (name, pages) in enumerate(groups):
        labels.text((4, row * 340), name, fill="black")
        for col, page in enumerate(pages):
            page.thumbnail((240, 320))
            canvas.paste(page, (col * 240, row * 340 + 18))
    if groups:
        canvas.save(ROOT / "comparison.jpg", quality=90)


if __name__ == "__main__":
    review()
