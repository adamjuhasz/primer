"""Exploratory time sensitivity for the 20-second R1 light phases.

This never exports a runtime threshold. Sensor adaptation and the operator's
timing are confounded, and windows in one trace are not independent trials.
"""
import argparse
import csv
from itertools import groupby
import json
import math
from pathlib import Path
from statistics import median

if __package__:
    from . import ambient, ambient_compare
else:
    import ambient
    import ambient_compare


def spans(text):
    """Time since first gauge row in each phase, leaving missing readings out."""
    for _, rows in groupby(ambient.samples(text), lambda r: r.block):
        block = list(rows)
        if block[0].mode not in ambient.LIGHT:
            continue
        times = [(row.ms - block[0].ms, row.signal) for row in block if row.signal is not None]
        if not 19_000 <= block[-1].ms - block[0].ms <= 20_500:
            raise ValueError("requires 20 s light phases")
        yield block[0].mode, times


def bounds(runs, settle):
    low = []
    high = []
    for run in runs:
        for label, samples in run:
            values = [v for ms, v in samples if settle <= ms < 20_000]
            if not values:
                raise ValueError("no usable samples in a light phase")
            (high if label == "bright" else low).extend(values)
    return dict(low_count=len(low), bright_count=len(high), low_max=max(low),
                bright_min=min(high), separated=max(low) < min(high))


def held_out(train, test, width):
    """Fit to one screen setting. Score non-overlapping windows on the other."""
    medians = [(mode, median(y for t, y in series if 3000 <= t < 20_000))
               for mode, series in train]
    low = max(y for label, y in medians if label != "bright")
    high = min(y for label, y in medians if label == "bright")
    if not 0 < low < high:
        return None
    split = math.sqrt(low) * math.sqrt(high)
    counts = dict(false_bright=0, missed_bright=0, low_windows=0, bright_windows=0)
    for mode, series in test:
        bright = mode == "bright"
        for start in range(3000, 20_001 - width, width):
            window = [v for t, v in series if start <= t < start + width]
            if len(window) < 2:
                raise ValueError("insufficient coverage for window comparison")
            counts["bright_windows" if bright else "low_windows"] += 1
            if (median(window) >= split) != bright:
                counts["missed_bright" if bright else "false_bright"] += 1
    return counts


def evaluate(half, full):
    comparison = ambient_compare.compare(half, full)
    if comparison["optics"]["status"] == "insufficient_coverage":
        raise ValueError("incomplete optical readings")
    runs = [list(spans(text)) for text in (half, full)]
    results = {}
    for seconds in (1, 2, 3, 5):
        folds = [held_out(runs[i], runs[1-i], seconds * 1000) for i in (0, 1)]
        if None in folds:
            return dict(status="training_medians_not_separated")
        results[str(seconds)] = {key: sum(fold[key] for fold in folds) for key in folds[0]}
    return dict(status="exploratory", raw_after_seconds={
        str(t): bounds(runs, t * 1000) for t in (3, 5, 8, 10)
    }, window_seconds=results, note=(
        "3 s settling before scoring. Fit one screen setting, test the other, then reverse. "
        "The last 10 s are a retrospective check. No timing ground truth or short camera bursts."
    ))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("half_csv", type=Path)
    parser.add_argument("full_csv", type=Path)
    args = parser.parse_args()
    try:
        traces = []
        for path in (args.half_csv, args.full_csv):
            with path.open("rb") as stream:
                traces.append(stream.read(ambient.LIMIT + 1).decode("ascii"))
        print(json.dumps(evaluate(*traces), indent=2, allow_nan=False))
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
