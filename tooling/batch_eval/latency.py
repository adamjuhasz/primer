"""Offline sensitivity analysis. All outcomes are projections using recorded HTTP times."""
from collections import defaultdict
import csv
from itertools import cycle, permutations
import json
from pathlib import Path
from statistics import mean

from window import playback

EVIDENCE = Path(__file__).resolve().parents[2] / "docs/evidence"


def trace():
    first = json.loads((EVIDENCE / 'illustrations-pip-opening.json').read_text())
    rows = json.loads((EVIDENCE / 'illustrations-pip.json').read_text())
    # The measured Pip writer did not have to wait on an occupied slot.
    writing = [r['written'] - r['start'] for r in rows]
    voices = [(0, first['duration'])] + [(r['audio'] - r['written'], r['duration']) for r in rows]
    return first['seconds'], writing, voices


def routes():
    matched = defaultdict(list)
    singles = {}
    with (EVIDENCE / 'illustrations-20261229.csv').open() as source:
        for row in csv.DictReader(source):
            key = row['model'].split('/')[-1], row['resolution']
            value = float(row['seconds'])
            if row['scene'] == 'Umbrella on a mossy log':
                singles[key] = [value]
            else:
                matched[key].append(value)
    return singles | matched


def uncached(writing, voices, images):
    # All writer slots crossed with all measured picture times. Skip opening audio.
    return mean(max(2, w + image + .56, w + audio)
                for w, (audio, _) in zip(writing, voices[1:]) for image in images)


def estimate(values, inputs):
    lead, writing, voices = inputs
    outcomes = [playback(3, iter(writing), cycle(order), iter(voices), turns=len(writing),
                         head_start=lead, rolling=False) for order in permutations(values)]
    first, ready, gap, extra, _, end = map(mean, zip(*outcomes))
    return uncached(writing, voices, values), first, ready, gap, extra, end


def first_sheet_delay(http_and_crop, inputs):
    # Optimistic: the first plan overlaps the opening image, the remaining
    # three are serial, and all four clips are ready when the plate arrives.
    lead, writing, voices = inputs
    planned = max(0, writing[0] - lead) + sum(writing[1:4])
    return max(2, planned + http_and_crop - voices[0][1] + .56)


if __name__ == '__main__':
    timing = trace()
    print("Simulated s | n | uncached | draft one | ten ready | excess first | total excess | through final clip")
    for key, values in sorted(routes().items(), key=lambda item: mean(item[1])):
        print(' '.join(key), len(values), *(f'{x:.2f}' for x in estimate(values, timing)), sep=' | ')
    print('First turn using Muse 2K sheet (s)', round(first_sheet_delay(9.014 + .120, timing), 2))
