"""Compare full-sheet and last-panel references using only the synthetic Moss trial."""
import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import hashlib
import io
import json
import os
from pathlib import Path
import time

from PIL import Image, ImageDraw, ImageFont, ImageOps

from . import live, refill_sheets as baseline, review
from tooling.story_eval import router

ROOT = Path("bench/results/sheet-continuity")
ARMS = ("whole", "last")
STAGES = ("first", "matched", "chain")
GUIDE = ("The reference shows either one page or four in reading order. If it shows four, "
         "the bottom right is the most recent page. Continue from that page. ")
LABEL = {"muse": "Muse 2K", "klein": "Klein 2K", "flux": "FLUX 3.1 low 2K"}


def read(folder, key):
    raw = (folder / f"{key}.jpg").read_bytes()
    receipt = json.loads((folder / f"call-{key}.json").read_text())
    if receipt.get("image") != hashlib.sha256(raw).hexdigest() or "error" in receipt:
        raise ValueError("Unsettled or modified source")
    with Image.open(io.BytesIO(raw)) as image:
        if list(image.size) != receipt["size"] or image.format != "JPEG" or max(image.size) > 4096:
            raise ValueError("Invalid sheet")
    return raw, receipt


def reference(arm, raw):
    if arm == "whole":
        return raw
    if arm != "last":
        raise ValueError("Unknown arm")
    with Image.open(io.BytesIO(raw)) as image:
        crop = review.crops(image)[-1]
        buffer = io.BytesIO()
        crop.save(buffer, format="JPEG", quality=95, subsampling=0)
        return buffer.getvalue()


def source(stage, name, arm):
    if stage == "chain":
        return ROOT / "first", f"{name}-{arm}", 12
    if stage not in ("first", "matched"):
        raise ValueError("Unknown stage")
    start = 8 if stage == "first" else 12
    return baseline.ROOT, f"{name}-{start-4}", start


def make(stage, route, arm):
    name, model, provider = route
    folder, key, start = source(stage, name, arm)
    raw, receipt = read(folder, key)
    if stage != "chain":
        _, anchors = baseline.inputs()
        body = baseline.request(model, provider, start-4, anchors[start-4])
        if receipt["sha"] != hashlib.sha256(body).hexdigest():
            raise ValueError("Wrong synthetic input")
    ref = reference(arm, raw)
    payload = json.loads(baseline.request(model, provider, start, ref))
    payload["prompt"] = GUIDE + payload["prompt"]
    return json.dumps(payload, sort_keys=True).encode(), len(ref)


def trial():
    router.api_key()
    if len(baseline.MODELS) * len(ARMS) * len(STAGES) * live.RESERVE > Decimal("3.60"):
        raise ValueError("Too many calls")
    ROOT.mkdir(mode=0o700)
    def one(stage, name, payload):
        folder = ROOT / stage
        raw = live.call(name, payload, folder=folder)
        start = time.perf_counter()
        with Image.open(io.BytesIO(raw)) as image:
            for i, cell in enumerate(review.crops(image)):
                cell.save(folder / f"{name}-{i}.jpg", quality=90)
        router.write(folder / f"split-{name}.json", {"seconds":round(time.perf_counter()-start, 5)})
        print(stage, name, "OK", flush=True)
    with ThreadPoolExecutor(6) as pool:
        for stage in STAGES:
            jobs = [(route[0]+"-"+arm, make(stage, route, arm)[0])
                    for route in baseline.MODELS for arm in ARMS]
            for future in [pool.submit(one, stage, *job) for job in jobs]:
                future.result()


def report():
    rows = []
    for stage in STAGES:
        board = Image.new("RGB", (1140, 1650), "#faf7ee")
        pen = ImageDraw.Draw(board)
        font = ImageFont.load_default(size=19)
        for i, route in enumerate(baseline.MODELS):
            name = route[0]
            def paste(raw, column, heading):
                x, y = 12+column*375, i*548+14
                with Image.open(io.BytesIO(raw)) as photo:
                    board.paste(ImageOps.fit(photo, (360,480), method=Image.Resampling.LANCZOS), (x,y+32))
                pen.text((x,y),heading,fill="#163c42",font=font)
            before, label, _ = source(stage, name, "whole")
            prev = read(before, label)[0]
            if stage != "chain":
                paste(prev, 0, LABEL[name]+"   /   previous sheet")
            else:
                # Both inputs differ after one generation. Show their last panels.
                for j, arm in enumerate(ARMS):
                    folder, key, _ = source(stage, name, arm)
                    with Image.open(io.BytesIO(read(folder, key)[0])) as image:
                        tile = ImageOps.fit(review.crops(image)[-1], (175,234))
                        board.paste(tile, (12 + j*182, i*548+164))
                pen.text((12,i*548+14),LABEL[name]+"   /   prior last panels",font=font,fill="#163c42")
            for column, arm in enumerate(ARMS, 1):
                key = name+"-"+arm
                folder = ROOT / stage
                raw, row = read(folder, key)
                payload, size = make(stage, route, arm)
                if row["sha"] != hashlib.sha256(payload).hexdigest():
                    raise ValueError("Unexpected request")
                split = json.loads((folder / f"split-{key}.json").read_text())["seconds"]
                total = round(row["seconds"] + split, 5)
                heading = ("Whole sheet" if arm == "whole" else "Last panel") + f"    {total:.2f} s"
                paste(raw, column, heading)
                rows.append([stage, name, arm, size, len(raw), row["seconds"], split, total, row["cost"]])
        board.save(ROOT / f"{stage}.jpg", quality=94, subsampling=0)
    with (ROOT / "results.csv").open("w") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow("stage model reference input_bytes output_bytes http_s split_s total_s usd".split())
        writer.writerows(rows)
    print("Reported USD", sum(Decimal(row[-1]) for row in rows))


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live", action="store_true", help="18 paid calls reserving $3.60")
    if cli.parse_args().live:
        trial()
    report()
