"""Measure the accepted ten-page narration trials. Offline reports unless --live is explicit."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from decimal import Decimal
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import stat
import sys

from tooling.batch_eval import story
from tooling.story_eval import router, ten_pages

SOURCES = (ten_pages.VARIATION_ROOT, ten_pages.FINAL_ROOT, ten_pages.EXTENDED_ROOT, ten_pages.BOTH_ROOT)
RESERVE = Decimal("0.10")
BUDGET = Decimal("5.00")
RATE = Decimal("0.00004")
KLEIN = Decimal("0.008")
WORKERS = 8


def read(path, limit):
    if not path.is_file() or path.resolve() != path.absolute() or not 0 < path.stat().st_size <= limit:
        raise ValueError("Missing, linked or oversized receipt")
    return json.loads(path.read_bytes())


def accepted(source):
    """Only canonical pages from accepted Kotlin turns can supply a speech request."""
    if source not in SOURCES:
        raise ValueError("Unsupported source")
    jobs = {}
    for i, model in enumerate(ten_pages.roster(source, True), 1):
        for offset, name in ((0, "opening"), (10, "continuation")):
            path = source / f"run-{i:02}" / (name + ".json")
            if not path.exists():
                break
            row = read(path, 1_000_000)
            if row["model"] != model:
                raise ValueError("Unexpected writer")
            if row.get("rejected") or ten_pages.diagnosis(row, offset) != "accepted":
                break
            cost = Decimal(row["usd"])
            if (not cost.is_finite() or not 0 <= cost <= ten_pages.RESERVE or
                    len(row["pages"]) != 10 or len(row["speech"]) != 10):
                raise ValueError("Invalid accepted batch or price")
            for n, page in enumerate(row["pages"], 1):
                lines = page["lines"]
                if not lines or any(line["cue"] not in ten_pages.CUES or not re.fullmatch(
                        r"""[A-Za-z ,.!?'“”‘’"…—–:;-]+""", line["text"]) for line in lines):
                    raise ValueError("Invalid spoken lines")
                text = story.script(page)
                ten_pages.safe(text)
                if len(text) > 2048 or text != row["speech"][n-1]:
                    raise ValueError("Stored narration mismatch")
                jobs[f"{i:02}-{offset+n:02}"] = dict(model=model, number=offset+n, page=page,
                                                     writer_usd=cost / 10)
    if not 1 <= len(jobs) <= 360:
        raise ValueError("Expected 1–360 accepted pages")
    return jobs


def measurement(root, key, job):
    row = read(root / f"voice-{key}.json", 8192)
    page = job["page"]
    text = story.script(page)
    payload = dict(model="elevenlabs/eleven-v4-turbo", voice="sarah", input=text,
                   response_format="mp3", provider=dict(data_collection="deny"))
    estimate = Decimal(row["estimate"])
    if ("error" in row or row["sha"] != hashlib.sha256(json.dumps(payload).encode()).hexdigest()
            or Decimal(row["reserved"]) != RESERVE or not estimate.is_finite()
            or estimate != len(text) * RATE or not 0 < estimate <= RESERVE
            or not 0 < row["duration"] < 120 or not 0 <= row["seconds"] < math.inf):
        raise ValueError("Unverified voice receipt or price")
    return dict(model=job["model"], page=job["number"], lines=len(page["lines"]),
                words=sum(ten_pages.word_count(line["text"]) for line in page["lines"]),
                script_chars=len(text), duration_s=row["duration"], latency_s=row["seconds"],
                voice_est_usd=estimate, writer_usd=job["writer_usd"], klein_usd=KLEIN,
                page_est_usd=job["writer_usd"] + estimate + KLEIN)


def synthesize(root, jobs):
    if not shutil.which("ffprobe") or not 1 <= len(jobs) <= 360:
        raise ValueError("Check ffprobe and trial size")
    root.mkdir(mode=0o700, exist_ok=False)
    old = story.ROOT
    story.ROOT = root
    try:
        # Reserve a whole wave before submission. A failed wave admits no further calls.
        pending = list(jobs)
        spent = Decimal(0)
        with ThreadPoolExecutor(WORKERS) as pool:
            while pending:
                slots = min(WORKERS, int((BUDGET - spent) // RESERVE))
                if slots <= 0:
                    raise RuntimeError("Voice budget reached")
                wave, pending = pending[:slots], pending[slots:]
                futures = {key: pool.submit(story.speak, key, jobs[key]["page"]) for key in wave}
                for key, future in futures.items():
                    future.result()
                    spent += measurement(root, key, jobs[key])["voice_est_usd"]
    finally:
        story.ROOT = old


def summarize(rows):
    result = dict(pages=len(rows))
    for field in ("duration_s", "latency_s", "lines", "words", "script_chars", "voice_est_usd",
                  "writer_usd", "page_est_usd"):
        values = sorted(float(row[field]) for row in rows)
        result[field] = dict(mean=sum(values)/len(values), min=values[0], max=values[-1],
                             p90=values[math.ceil(.9 * len(values))-1])
    return result


def report(root, jobs):
    rows = [measurement(root, key, job) for key, job in jobs.items()]
    writers = {r["model"]: [] for r in rows}
    for row in rows:
        writers[row["model"]].append(row)
    with (root / "durations.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    total = sum(row["voice_est_usd"] for row in rows)
    router.write(root / "summary.json", dict(overall=summarize(rows), voice_est_usd=str(total),
                 models={model: summarize(group) for model, group in writers.items()}))
    print(root, len(rows), "pages, estimated Sarah USD", total)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path, choices=SOURCES)
    parser.add_argument("--live", action="store_true", help="Private stdin pipe, up to $5 reserved")
    args = parser.parse_args()
    jobs = accepted(args.source)
    root = args.source.with_name(args.source.name + "-voice")
    if args.live:
        if not stat.S_ISFIFO(os.fstat(sys.stdin.fileno()).st_mode):
            parser.error("Private pipe required")
        try:
            os.environ["OPENROUTER_API_KEY"] = sys.stdin.readline(256).strip()
            router.api_key()
            synthesize(root, jobs)
        finally:
            os.environ.pop("OPENROUTER_API_KEY", None)
    report(root, jobs)


if __name__ == "__main__":
    main()
