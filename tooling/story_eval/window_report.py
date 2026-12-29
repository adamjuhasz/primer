"""Reconcile the live window receipts. Public CSV replay never needs provider access."""
import argparse
import hashlib
from decimal import Decimal
from pathlib import Path
from statistics import mean

from tooling.story_eval import writer_pacing, writer_report, writer_window
from tooling.story_eval.media_trial import receipt, PINS
from tooling.story_eval.writer_timing import SPEECH_USD

ZERO = Decimal("0")
BILLS = ("writer_usd", "image_usd", "speech_estimate_usd", "unresolved_usd")


def audit(directory):
    status = receipt(directory / "status.json")
    model = status["model"]
    images = {0: PINS["batch-story/draw-0.jpg"]}
    rows = []
    for page in sorted(directory.glob("page-*")):
        n = int(page.name.split("-")[1])
        if n != len(rows) + 1 or n > 10:
            raise ValueError("Unexpected page sequence")
        ref = receipt(page / "reference.json")
        if ref["anchor"] < n - 3 or ref["sha"] != images[ref["anchor"]]:
            raise ValueError("Incorrect reference")
        plans = [receipt(path) for path in sorted(page.glob("writer-*.json"))]
        if not 1 <= len(plans) <= 2 or any(p["model"] != model for p in plans):
            raise ValueError("Writer mismatch")
        last = plans[-1]
        draw, voice = receipt(page / "call-draw.json"), receipt(directory / f"voice-{n}.json")
        if "image" in draw:
            images[n] = hashlib.sha256((page / "draw.jpg").read_bytes()).hexdigest()
            if images[n] != draw["image"]:
                raise ValueError("Drawing hash mismatch")
        if "estimate" in voice and Decimal(voice["estimate"]) != SPEECH_USD * len(last["speech"]):
            raise ValueError("Unexpected speech charge")
        money = writer_report.paid(page, "writer-*.json")
        reserved = money["uncertain"]
        for row, key in ((draw, "cost"), (voice, "estimate")):
            if row and key not in row:
                reserved += Decimal(row["reserved"])
        row = dict(model=model, page=n, anchor=ref["anchor"], attempts=len(plans),
                   writer_usd=money["reported"], image_usd=Decimal(draw.get("cost", "0")),
                   speech_estimate_usd=Decimal(voice.get("estimate", "0")), unresolved_usd=reserved,
                   duration_s=voice.get("duration"), illustration=last.get("page", {}).get("illustration"),
                   speech=last.get("speech"))
        ok = bool(row["duration_s"] and row["speech"] and n in images)
        for task in ("plan", "draw", "voice"):
            event = receipt(page / f"{task}.json")
            row[task + "_start_s"] = event.get("start_s")
            row[task + "_end_s"] = event.get("end_s")
            ok = ok and bool(event.get("ok"))
        row["complete"] = int(ok)
        rows.append(row)
    if bool(status["complete"]) != (len(rows) == 10 and all(r["complete"] for r in rows)):
        raise ValueError("Completion mismatch")
    return rows


def summarize(rows):
    if not rows or len({r["model"] for r in rows}) != 1:
        raise ValueError("Expected one model")
    usable = [r for r in rows if int(r["complete"])]
    bills = {key: sum(Decimal(str(r[key])) for r in rows) for key in BILLS}
    spent = sum(bills.values()) - bills["unresolved_usd"]
    stats = dict(model=rows[0]["model"], pages=len(usable), calls=sum(int(r["attempts"]) for r in rows),
                 **bills, per_page_usd=spent / len(usable) if usable else None)
    stats.update(writer_mean_s=None, first_s=None, five_s=None, ten_s=None,
                 waits=None, total_extra_s=None, max_extra_s=None, finish_s=None,
                 head_start_s=None, waits_with_two_ready=None, extra_with_two_ready_s=None)
    if len(usable) == len(rows) == 10:
        replay = writer_pacing.replay(rows)
        turns = replay.pop("turns")
        stats.update(replay, writer_mean_s=mean(float(r["plan_end_s"])-float(r["plan_start_s"]) for r in rows),
                     first_s=turns[0]["ready_s"], five_s=turns[4]["ready_s"], ten_s=turns[-1]["ready_s"])
        # A two-page lead represents the first tap once two future pages already exist.
        lead = writer_pacing.replay(rows, opening_s=turns[1]["ready_s"])
        stats.update(waits_with_two_ready=lead["waits"], extra_with_two_ready_s=lead["total_extra_s"])
    return stats


def report(source, output):
    if source.is_file():
        rows = writer_report.read(source)
    else:
        rows = [r for path in sorted(source.glob("run-*")) if (path / "status.json").exists()
                for r in audit(path)]
    if not rows:
        raise ValueError("No finished runs")
    table = [summarize([r for r in rows if r["model"] == m]) for m in dict.fromkeys(r["model"] for r in rows)]
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not source.is_file():
        writer_report.save(output / "window-pages.csv", rows)
    writer_report.save(output / "windows.csv", table)
    print(len(rows), "pages")
    print({k: sum(r[k] for r in table) for k in BILLS})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path, default=writer_window.ROOT)
    cli.add_argument("--output", type=Path, default=writer_report.OUT)
    args = cli.parse_args()
    report(args.source, args.output)
