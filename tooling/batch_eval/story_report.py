"""Offline summary and tap replay from the one-off live synthetic run."""
from decimal import Decimal
import json
from pathlib import Path

ROOT = Path("bench/results/batch-story")


def timeline(opening, rows):
    visible = published = 0
    duration = opening["duration"]
    for row in rows:
        published = max(published, row["picture"])
        tap = visible + duration
        visible = max(tap + 1.44, published) + 0.56
        start = max(visible, row["audio"])
        wait = max(0, start - tap - 2)
        yield dict(row, published=published, tap=tap, visible=visible, wait=wait)
        visible = start
        duration = row["duration"]


def recover_prefix(root):
    """For interrupted runs, approximate completion by durable receipt modification times."""
    zero = (root / "opening.json").stat().st_mtime
    rows = []
    for i in range(1, 11):
        paths = (root / "writer" / f"call-page-{i}.json", root / f"call-draw-{i}.json",
                 root / f"voice-{i}.json")
        if not all(p.exists() for p in paths):
            break
        writer, picture, audio = [json.loads(p.read_text()) for p in paths]
        if "image" not in picture or "duration" not in audio or "output" not in writer:
            break
        written, draw, clip = [p.stat().st_mtime - zero for p in paths]
        start = written - writer["seconds"]
        anchor = sum(row["picture"] <= start for row in rows)
        rows.append(dict(page=i, anchor=anchor, start=start, written=written, audio=clip,
                         picture=draw, duration=audio["duration"]))
    return rows


def report():
    def load(path):
        return json.loads(path.read_text())

    opening = load(ROOT / "opening.json")
    if (ROOT / "timeline.json").exists():
        source = load(ROOT / "timeline.json")
    else:
        print("Interrupted run. Completion times approximate from receipt timestamps.")
        source = recover_prefix(ROOT)
    rows = list(timeline(opening, source))
    if not rows:
        return
    print("Opening", opening)
    print("draft anchor writer-start written audio picture published clip tap displayed extra-wait")
    for row in rows:
        print(row["page"], row["anchor"], *(f"{row[k]:.3f}" for k in
              ("start", "written", "audio", "picture", "published", "duration", "tap", "visible", "wait")))
    print("Complete prefix ready", max(max(r["published"], r["audio"]) for r in rows))
    print("Total wait", sum(r["wait"] for r in rows))
    print("Last clip ends", max(rows[-1]["visible"], rows[-1]["audio"]) + rows[-1]["duration"])
    for category, pattern in (("writer", "writer/call-page-*.json"), ("outline", "writer/call-outline.json"),
                              ("draw", "call-draw-*.json"), ("audio", "voice-*.json")):
        receipts = [load(p) for p in ROOT.glob(pattern)]
        receipts = [r for r in receipts if "seconds" in r and "error" not in r]
        if receipts:
            print(category, len(receipts), sum(r["seconds"] for r in receipts),
                  sum(Decimal(r["estimate" if category == "audio" else "cost"]) for r in receipts))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--pip", action="store_true")
    if parser.parse_args().pip:
        ROOT = ROOT.with_name("batch-pip")
    report()
