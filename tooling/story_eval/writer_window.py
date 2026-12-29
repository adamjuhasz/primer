"""Measure ten illustrated, narrated turns with the reader's rolling reference policy."""
import argparse
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import hashlib
import os
from pathlib import Path
import shutil
import sys
from threading import Event
import time

from tooling.story_eval import media_trial as media, router, writers
from tooling.batch_eval import story, live

ROOT = Path("bench/results/writer-window-01")
MODELS = ("openai/gpt-6.1-terra", "meta/muse-glimmer-1.5", router.ROUTE,
          "openai/gpt-6-luna", "minimax/minimax-m4", "meta/muse-ember-1.1",
          "mistralai/mistral-5-flash", "google/gemini-3.5-flash-lite", "google/gemini-3.8-flash")
IDEA = "a tiny door"
COUNT = 10


def plan(folder, model, history, contract):
    spec = dict(hero="Maple", history=history, openings=[])
    if len(history) == 1:
        spec["idea"] = IDEA
    for retry in (False, True):
        row = writers.attempt(folder / f"writer-{int(retry)}.json", model, dict(spec, retry=retry),
                              contract, craft=True)
        if "error" in row or "usd" not in row:
            raise ValueError("Uncertain or failed writer")
        if "page" in row:
            page = row["page"]
            if row["speech"] != story.script(page) or len(row["speech"]) > 2048:
                raise ValueError("Speech mismatch")
            return page
        if not row.get("rejected"):
            break
    raise ValueError("Unusable story")


def window(root, model, seed_image, contract):
    root.mkdir(mode=0o700)
    start = time.monotonic()
    failed = Event()

    def elapsed():
        return round(time.monotonic() - start, 5)

    def timed(destination, name, fn, *args, **kwargs):
        row = dict(start_s=elapsed())
        try:
            result = fn(*args, **kwargs)
            row.update(end_s=elapsed(), ok=True)
            return result
        except Exception as exc:
            failed.set()
            row.update(end_s=elapsed(), ok=False, error=type(exc).__name__)
            raise
        finally:
            router.write(destination / (name + ".json"), row)

    draws = deque()
    audio = []
    history = [story.OPENING]
    anchor = 0
    image = seed_image
    status = dict(model=model)
    try:
        with ThreadPoolExecutor(3) as pictures, ThreadPoolExecutor(2) as voices:
            for n in range(1, COUNT + 1):
                # Retire in publication order. Pin the newest published picture at plan start.
                if len(draws) == 3:
                    draws[0].result()
                while draws and draws[0].done():
                    image = draws.popleft().result()
                    anchor += 1
                if failed.is_set():
                    break
                folder = root / f"page-{n:02}"
                folder.mkdir(mode=0o700)
                router.write(folder / "reference.json", dict(anchor=anchor, sha=hashlib.sha256(image).hexdigest()))
                page = timed(folder, "plan", plan, folder, model, history, contract)
                if failed.is_set():
                    break
                history.append(page)
                audio.append(voices.submit(timed, folder, "voice", story.speak, n, page))
                request = media.image_request("Maple", page["illustration"], image)
                draws.append(pictures.submit(timed, folder, "draw", live.call, "draw", request, folder=folder))
            for thread in [*draws, *audio]:
                thread.result()
        status.update(complete=len(audio) == COUNT and not failed.is_set())
    except Exception as exc:
        status.update(complete=False, error=type(exc).__name__)
    status["wall_s"] = elapsed()
    router.write(root / "status.json", status)
    print(status, flush=True)


def run(contract):
    if (len(set(MODELS)) != len(MODELS) or not set(MODELS) <= set(writers.MODELS)
            or len(MODELS) * COUNT * media.RESERVE > Decimal("34.20")
            or writers.MAX_COST * 2 + live.RESERVE + Decimal("0.10") != media.RESERVE
            or shutil.which("ffprobe") is None):
        raise ValueError("Check models, budget and ffprobe")
    hero, opening, _, anchor = media.branches()[0]
    if hero != "Maple" or opening != story.OPENING:
        raise ValueError("Unexpected opening")
    template = contract(media.spec(hero, opening, IDEA))["request"]
    for model in MODELS:
        writers.request(template, model, craft=True)
    router.api_key()
    ROOT.mkdir(mode=0o700)
    old = story.ROOT
    try:
        # One model at a time. The speech helper writes relative to its bound root.
        for i, model in enumerate(MODELS, 1):
            story.ROOT = ROOT / f"run-{i:02}"
            window(story.ROOT, model, anchor, contract)
    finally:
        story.ROOT = old


if __name__ == "__main__":
    os.umask(0o077)
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--live", action="store_true", required=True)
    args.add_argument("--classpath", required=True)
    options = args.parse_args()
    bridge = writers.Contract(options.classpath)
    try:
        os.environ["OPENROUTER_API_KEY"] = sys.stdin.readline().strip()
        run(bridge)
    finally:
        bridge.close()
