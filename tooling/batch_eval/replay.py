"""Offline simulated seconds. Inputs are paired historical HTTP durations only."""

from itertools import permutations, cycle, islice
from statistics import mean

REFERENCE = (7.680502, 4.155532, 7.451530, 7.201374, 5.946390, 5.583826)
OPENING = (3.677685, 7.888457, 2.740694, 6.143807, 4.564398, 4.073890)


def schedule(samples, slots, grid=1, factor=1, audio=2, refill=False):
    """Return per-page visual and audio availability, in page order."""
    workers = [0] * slots
    visuals = []
    narration = []
    for start in ((0, 5) if refill else (0,)):
        stop = start + 5 if refill else 10
        release = max(visuals + narration) if start else 0
        for page in range(start, stop, grid):
            worker = workers.index(min(workers))
            elapsed = samples[page] * factor
            if grid > 1:
                elapsed += 0.1 * grid
            workers[worker] = max(release, workers[worker]) + elapsed
            visuals.extend([workers[worker]] * min(grid, stop - page))
        narration.extend(release + audio * i for i in range(1, stop - start + 1))
    return visuals, narration


def turn_gaps(visuals, narration, dwell):
    ready = list(map(max, visuals, narration))
    reading = ready[0]
    gaps = []
    for page in ready[1:]:
        due = reading + dwell
        gaps.append(max(0, page - due))
        reading = max(page, due)
    return gaps


def metrics(visuals, narration, dwell=5):
    ready = list(map(max, visuals, narration))
    gaps = turn_gaps(visuals, narration, dwell)
    return visuals[0], ready[0], max(ready), sum(gaps), sum(g > 0 for g in gaps), max(gaps)


def report():
    scenarios = {
        "Sequential": dict(slots=1),
        "Parallel": dict(slots=10),
        "Bounded": dict(slots=3),
        "2x2": dict(slots=3, grid=4, factor=2),
        "2x3": dict(slots=3, grid=6, factor=2),
        "Refill": dict(slots=3, refill=True),
        "Refill 2x3": dict(slots=3, grid=6, factor=2, refill=True),
        "2x3 slow": dict(slots=3, grid=6, factor=4),
        "Parallel slow audio": dict(slots=10, audio=4),
        "Refill fast turns": dict(slots=3, refill=True),
    }
    print("Simulated means | visual | first | all | wait | misses | worst gap")
    for name, options in scenarios.items():
        outcomes = []
        turns = []
        for order in permutations(range(6)):
            samples = [REFERENCE[i] for i in islice(cycle(order), 10)]
            if name == "Sequential":
                samples[0] = OPENING[order[0]]
            dwell = 2 if name == "Refill fast turns" else 5
            timeline = schedule(samples, **options)
            outcomes.append(metrics(*timeline, dwell))
            turns.append(turn_gaps(*timeline, dwell))
        print(name, *(f"{mean(column):.2f}" for column in zip(*outcomes)), sep=" | ")
        print("  Pages 2–10 waits:", *(f"{mean(column):.2f}" for column in zip(*turns)))


if __name__ == "__main__":
    report()
