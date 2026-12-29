"""Opt-in matched synthetic branches through the Kotlin writer and parallel media lanes."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from decimal import Decimal
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import time

from PIL import Image, ImageDraw, ImageOps

from tooling.batch_eval import live, story
from tooling.story_eval import router, writers

BASE = Path("bench/results")
ROOT = BASE / "writer-media-01"
PINS = {
    "batch-story/draw-0.jpg": "76f7db540fee3a4bd5d34c616120ae17a67777d85da25bbd45d5b228b088bf14",
    "batch-pip/draw-0.jpg": "74f49b7f93bdfbd6e0b162bee84d7022133c330c532b4210766d1a606d558028",
    "reader-moss/story-1/0-page": "0c8d7ff6ba27a656c31894dfa754a1e22207aac1b85879b01d82d1b44b941be7",
    "reader-moss/story-1/0-story": "6690fb08579bb40702d851d1ab44730ba8c7e2eae971b89928f508a8803025fe",
}
RESERVE = Decimal("0.38")
MAXIMUM = Decimal("20.52")


def branches():
    data = {}
    for name, digest in PINS.items():
        raw = (BASE / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("Changed synthetic input")
        data[name] = raw
    return (
        ("Maple", story.OPENING, "a dinosaur", data["batch-story/draw-0.jpg"]),
        ("Pip", story.PIP_OPENING, "more bears", data["batch-pip/draw-0.jpg"]),
        ("Moss", json.loads(data["reader-moss/story-1/0-story"][43:]), None,
         data["reader-moss/story-1/0-page"]),
    )


def spec(hero, opening, idea, retry=False):
    result = dict(hero=hero, history=[opening], openings=[], retry=retry)
    if idea is not None:
        result["idea"] = idea
    return result


def image_request(hero, scene, reference):
    prompt = (f"New picture book page. Show this action clearly: {scene}. "
              f"Use the reference for {hero}'s character design and cut-paper texture only. "
              "Rebuild the entire background, pose and camera angle for this event. "
              "Show one large readable action, a clear silhouette and a simple setting. No lettering or borders.")
    return live.body(live.KLEIN, prompt, reference)


def pipeline(folder, number, model, branch, contract):
    hero, opening, idea, reference = branch
    folder.mkdir(mode=0o700)
    status = dict(number=number, model=model, hero=hero, idea=idea, reserved=str(RESERVE))
    router.write(folder / "status.json", status)
    start = time.perf_counter()
    try:
        for attempt in range(2):
            row = writers.attempt(folder / f"writer-{attempt}.json", model,
                                  spec(hero, opening, idea, bool(attempt)), contract, craft=True)
            if "error" in row:
                status["error"] = row["error"]
                return
            if "page" in row:
                break
            if not row.get("rejected") or "usd" not in row:
                raise ValueError("Unsettled writer")
        else:
            status["error"] = "Rejected"
            return
        page = row["page"]
        if story.script(page) != row["speech"] or len(row["speech"]) > 2048:
            raise ValueError("Mismatched speech")
        raw = image_request(hero, page["illustration"], reference)
        with ThreadPoolExecutor(2) as pool:
            draw = pool.submit(live.call, "draw", raw, folder=folder)
            voice = pool.submit(story.speak, number, page)
            draw.result()
            voice.result()
        status["complete"] = True
    except Exception as exc:
        status["error"] = type(exc).__name__
    finally:
        status["wall_s"] = round(time.perf_counter() - start, 5)
        router.write(folder / "status.json", status)
        print(folder.name, hero, status.get("error", "complete"), flush=True)


def run(models, contract):
    if not models or len(models) > 18 or len(set(models)) != len(models) or not set(models) <= set(writers.MODELS):
        raise ValueError("Select distinct known writers")
    inputs = branches()
    if (len(inputs) != 3 or len(inputs) * len(models) * RESERVE > MAXIMUM or
            2 * writers.MAX_COST + live.RESERVE + Decimal("0.10") != RESERVE):
        raise ValueError("Unexpected reservation")
    if shutil.which("ffprobe") is None:
        raise ValueError("ffprobe required")
    for hero, opening, idea, _ in inputs:
        template = contract(spec(hero, opening, idea))["request"]
        for model in models:
            writers.request(template, model, craft=True)
    router.api_key()
    ROOT.mkdir(parents=True, mode=0o700)
    # The speech helper resolves its destination through story.ROOT. Bind once
    # before launching any workers and use an exclusive number for every clip.
    original = story.ROOT
    story.ROOT = ROOT
    try:
        with ThreadPoolExecutor(3) as pool:
            # Vary hero and writer across concurrent jobs. Avoid a burst of
            # three simultaneous requests to the identical writer route.
            jobs = [(model, inputs[(i + shift) % len(inputs)])
                    for shift in range(len(inputs)) for i, model in enumerate(models)]
            futures = [pool.submit(pipeline, ROOT / f"P{i:02}", i, model, branch, contract)
                       for i, (model, branch) in enumerate(jobs, 1)]
            for future in futures:
                future.result()
    finally:
        story.ROOT = original


def receipt(path):
    return json.loads(path.read_text()) if path.is_file() and path.stat().st_size else {}


def report():
    rows = []
    groups = {}
    for folder in sorted(ROOT.glob("P*")):
        status = receipt(folder / "status.json")
        if not status:
            continue
        writers_used = [receipt(path) for path in sorted(folder.glob("writer-*.json"))]
        draw = receipt(folder / "call-draw.json")
        voice = receipt(ROOT / f"voice-{status['number']}.json")
        last = writers_used[-1] if writers_used else {}
        image = folder / "draw.jpg"
        if "image" in draw:
            data = image.read_bytes()
            if hashlib.sha256(data).hexdigest() != draw["image"]:
                raise ValueError("Changed image")
            groups.setdefault(status["hero"], []).append((status["model"], data))
        spent = sum(Decimal(item.get("usd", "0")) for item in writers_used)
        unknown = sum(Decimal(item.get("reserved", "0")) for item in writers_used if "usd" not in item)
        if draw and "cost" not in draw:
            unknown += Decimal(draw["reserved"])
        if voice and "estimate" not in voice:
            unknown += Decimal(voice["reserved"])
        rows.append(dict(model=status["model"], hero=status["hero"], idea=status["idea"],
                         status=status.get("error", "complete" if status.get("complete") else "running"),
                         wall_s=status.get("wall_s"), attempts=len(writers_used),
                         writer_s=sum(Decimal(str(item.get("seconds", 0))) for item in writers_used),
                         image_s=draw.get("seconds"), speech_s=voice.get("seconds"),
                         duration_s=voice.get("duration"), writer_usd=spent, image_usd=draw.get("cost"),
                         speech_estimate_usd=voice.get("estimate"), unresolved_usd=unknown,
                         scene=last.get("page", {}).get("illustration"), speech=last.get("speech")))
    if not rows:
        raise ValueError("No receipts")
    with (ROOT / "pages.csv").open("w", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for hero, images in groups.items():
        canvas = Image.new("RGB", (960, 350 * ((len(images)+3)//4)), "white")
        label = ImageDraw.Draw(canvas)
        for i, (model, data) in enumerate(images):
            x, y = i % 4 * 240, i // 4 * 350
            label.text((x+2, y+6), model, fill="black")
            with Image.open(io.BytesIO(data)) as image:
                canvas.paste(ImageOps.fit(image, (240, 320)), (x, y+28))
        canvas.save(ROOT / f"{hero}.jpg", quality=94)
    print(len(rows), "pages", ROOT / "pages.csv")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--classpath")
    parser.add_argument("--models", nargs="+", choices=writers.MODELS)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if args.live:
        if not args.classpath or not args.models:
            parser.error("Live runs need --classpath and --models")
        os.environ["OPENROUTER_API_KEY"] = sys.stdin.readline().strip()
        bridge = writers.Contract(args.classpath)
        try:
            run(args.models, bridge)
        finally:
            bridge.close()
    report()


if __name__ == "__main__":
    main()
