"""Offline writer comparison. Measured pages and projected media timings stay separate."""
import argparse
from collections import defaultdict, deque
import csv
from dataclasses import dataclass
from decimal import Decimal
from itertools import product
from math import ceil, isfinite
from pathlib import Path
from statistics import mean, median
import sys

EVIDENCE = Path(__file__).resolve().parents[2] / "docs/evidence"
KLEIN = "black-forest-labs/flux-3-image-klein"
SPEECH_USD = Decimal("0.00004")


@dataclass(frozen=True)
class Page:
    story: str
    page: int
    ok: bool
    seconds: float
    usd: Decimal
    attempts: int
    chars: int


def read_pages(stream):
    models = defaultdict(list)
    seen = set()
    for row in csv.DictReader(stream):
        model, story, number = row["model"], row["story"], int(row["page"])
        key = model, story, number
        if not model or not story or number < 1 or key in seen or row["ok"] not in ("0", "1"):
            raise ValueError("Invalid or duplicate page")
        seen.add(key)
        page = Page(story, number, row["ok"] == "1", float(row["seconds"]),
                    Decimal(row["usd"]), int(row["attempts"]), int(row["speech_chars"]))
        if (not isfinite(page.seconds) or page.seconds < 0 or not page.usd.is_finite()
                or page.usd < 0 or page.attempts < 1 or page.chars < 0):
            raise ValueError("Invalid writer receipt")
        models[model].append(page)
    if not models:
        raise ValueError("No writer receipts")
    return models


def media(path=EVIDENCE):
    with (path / "illustrations-20261229.csv").open() as file:
        images = [r for r in csv.DictReader(file) if r["model"] == KLEIN and r["resolution"] == "768"]
    with (path / "spoon-voices-20261228.csv").open() as file:
        voices = [float(r["total_ms"]) / 1000 for r in csv.DictReader(file)
                  if r["model"] == "Eleven v4 Turbo"]
    if not images or not voices:
        raise ValueError("Missing measured media samples")
    return ([float(r["seconds"]) for r in images], voices,
            mean(Decimal(r["cost_usd"]) for r in images))


def ready_time(writers, images, voices, slots=3):
    """The serial writer waits for the oldest outstanding draw before the next plan."""
    drawings = deque()
    audio = [0, 0]
    written = 0
    for index, writer in enumerate(writers):
        if len(drawings) == slots:
            written = max(written, drawings.popleft())
        written += writer
        drawings.append(written + images[index % len(images)])
        lane = audio.index(min(audio))
        audio[lane] = max(written, audio[lane]) + voices[index % len(voices)]
    return max(*drawings, *audio)


def windows(pages):
    """Use nonoverlapping ten-page runs from one story, never crossing a failure or gap."""
    group = []
    for page in sorted(pages, key=lambda p: (p.story, p.page)):
        if group and (page.story != group[-1].story or page.page != group[-1].page + 1):
            group.clear()
        if not page.ok:
            group.clear()
            continue
        group.append(page)
        if len(group) == 10:
            yield [p.seconds for p in group]
            group.clear()


def summary(model, pages, images, voices, image_usd):
    accepted = [page for page in pages if page.ok]
    times = sorted(page.seconds for page in accepted)
    result = dict(model=model, pages=len(pages), accepted=len(times),
                  attempts=sum(p.attempts for p in pages), writer_usd=sum(p.usd for p in pages))
    if not times:
        return result
    writer_cost = result["writer_usd"] / len(times)
    speech = SPEECH_USD * sum(p.chars for p in accepted) / len(times)
    # All measured image and audio pairs, independent of the candidate writer.
    overlaps = [max(image, voice) for image, voice in product(images, voices)]
    runs = list(windows(pages))
    result.update(writer_p50_s=median(times), writer_p90_s=times[ceil(.9 * len(times))-1],
                  writer_mean_s=mean(times), writer_usd_per_page=writer_cost,
                  image_usd_per_page=image_usd, speech_usd_per_page=speech,
                  total_usd_per_page=writer_cost + image_usd + speech,
                  page_ready_s=mean(times) + mean(overlaps), windows=len(runs))
    if runs:
        result["ten_writer_s"] = mean(sum(run) for run in runs)
        # Rotate the observed sequences through all starting offsets for each run.
        result["ten_ready_s"] = mean(
            ready_time(run, images[i:] + images[:i], voices[j:] + voices[:j])
            for run in runs for i, j in product(range(len(images)), range(len(voices))))
    return result


COLUMNS = ("model", "pages", "accepted", "attempts", "writer_usd", "writer_p50_s",
           "writer_p90_s", "writer_mean_s", "writer_usd_per_page", "image_usd_per_page",
           "speech_usd_per_page", "total_usd_per_page", "page_ready_s", "windows",
           "ten_writer_s", "ten_ready_s")


def render(rows, output, fmt):
    if fmt == "csv":
        writer = csv.DictWriter(output, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        return
    print("| " + " | ".join(COLUMNS) + " |", file=output)
    print("| " + " | ".join(["---"] + ["---:"] * (len(COLUMNS)-1)) + " |", file=output)
    for row in rows:
        def show(value):
            if isinstance(value, Decimal):
                return f"{value:.8f}"
            if isinstance(value, float):
                return f"{value:.3f}"
            return str(value).replace("|", "\\|")
        print("| " + " | ".join(show(row.get(key, "—")) for key in COLUMNS) + " |", file=output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pages", type=Path)
    parser.add_argument("--format", choices=["csv", "markdown"], default="markdown")
    args = parser.parse_args()
    with args.pages.open() as stream:
        models = read_pages(stream)
    samples = media()
    rows = [summary(model, pages, *samples) for model, pages in sorted(models.items())]
    render(rows, sys.stdout, args.format)


if __name__ == "__main__":
    main()
