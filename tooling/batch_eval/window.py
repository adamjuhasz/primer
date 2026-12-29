"""Offline timing replay of MapleBook.prepareWindow. All times are simulated seconds."""

from collections import deque
import json
from pathlib import Path
from random import Random
from statistics import mean

from replay import OPENING, REFERENCE

TIMINGS = json.loads(Path(__file__).with_name("timings.json").read_text())


def refill(start, count, slots, writer, images, audio, workers, head_start=0):
    """A full queue blocks the writer on its oldest future, even if a newer draw finished."""
    flights = deque()
    published = start
    planned = start - head_start
    for _ in range(count):
        if len(flights) == slots:
            planned = max(planned, flights.popleft())
        planned = max(start, planned + next(writer))
        draw = planned + next(images)
        flights.append(draw)
        published = max(published, draw)
        latency, duration = next(audio)
        lane = workers.index(min(workers))
        workers[lane] = max(planned, workers[lane]) + latency
        yield published, workers[lane], duration


def playback(slots, writer, images, audio, turns=30, head_start=0, rolling=True):
    """Page zero is already visible with its clip ready. Each explicit tap follows narration."""
    if head_start < 0:
        raise ValueError("Head start must be nonnegative")
    workers = [0, 0]
    drafts = deque()
    visible = finished = 0
    _, duration = next(audio)
    waits = []
    for page in range(turns):
        if page == 0 or (rolling and len(drafts) <= 5):
            start = max(visible, finished)
            drafts.extend(refill(start, 10 - len(drafts), slots, writer, images, audio, workers,
                                 head_start if page == 0 else 0))
            finished = drafts[-1][0]
            if page == 0:
                first = drafts[0][0]
                all_ready = max(finished, max(workers))
        tap = visible + duration
        picture, clip, duration = drafts.popleft()
        visible = max(tap + 1.44, picture) + 0.56
        visible = max(visible, clip)
        waits.append(max(0, visible - tap - 2))
    return (first, all_ready, waits[0], sum(waits),
            sum(wait > 1e-9 for wait in waits), visible + duration)


def report():
    print("Simulated means | first draft | ten ready | first wait | extra wait | misses | 30 turns + last clip")
    for slots, early in ((1, False), (2, False), (3, False), (10, False), (3, True)):
        rng = Random(28)
        openings = Random(29)
        outcomes = []
        for _ in range(1000):
            samples = [iter(rng.choices(values, k=40)) for values in
                       (TIMINGS["writer"], REFERENCE, TIMINGS["turbo"])]
            lead = openings.choice(OPENING) if early else 0
            outcomes.append(playback(slots, *samples, head_start=lead))
        label = "3 early" if early else slots
        print(label, *(f"{mean(column):.2f}" for column in zip(*outcomes)), sep=" | ")


def pip_replay(root):
    """Reuse measured durations, holding each request's latency fixed as its start moves."""
    opening = json.loads((root / "opening.json").read_text())
    rows = json.loads((root / "timeline.json").read_text())
    print("Pip | head start | first draft | ten ready | first wait | extra wait | misses | last clip")
    for lead in (0, 2, 4, opening["seconds"]):
        # Include the measured dispatch gaps between serial plans. No Pip plan
        # waited for an image slot, so successive completions isolate this lane.
        writer = iter(r["written"] - prior for r, prior in zip(
            rows, [0] + [r["written"] for r in rows[:-1]]))
        images = iter(r["picture"] - r["written"] for r in rows)
        clips = [(0, opening["duration"])] + [(r["audio"] - r["written"], r["duration"]) for r in rows]
        result = playback(3, writer, images, iter(clips), turns=10, head_start=lead, rolling=False)
        print("Pip", *(f"{x:.3f}" for x in (lead, *result)), sep=" | ")


if __name__ == "__main__":
    report()
    pip = Path("bench/results/batch-pip")
    if (pip / "timeline.json").exists():
        pip_replay(pip)
