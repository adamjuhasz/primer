"""Compare eight balanced pairs of unplugged, 20-second swirl trials."""
import argparse
import csv
import json
import math
import re
import statistics
from collections import namedtuple
from itertools import groupby
from pathlib import Path

HEADER = "ms,block,mode,frames,ua,uah,mv,temp,plug,level,thermal"
Sample = namedtuple("Sample", HEADER.split(","))
LIMIT = 1024 * 1024
PAIRS = 8
T95 = 2.364624251  # two-sided Student t, 7 degrees of freedom


def samples(text):
    if not text.isascii() or len(text) > LIMIT:
        raise ValueError("expected at most 1 MiB of ASCII CSV")
    rows = csv.reader(text.splitlines(), strict=True)
    if next(rows, None) != HEADER.split(","):
        raise ValueError("incorrect CSV header")
    previous = None
    for i, fields in enumerate(rows, 2):
        if len(fields) != len(Sample._fields) or fields[2] not in ("warm", "static", "old", "new"):
            raise ValueError(f"invalid row or mode on line {i}")
        if fields[5] in ("", "-1", "0", "-2147483648", "-9223372036854775808"):
            fields[5] = None
        for j, field in enumerate(fields):
            if j != 2 and field is not None:
                if not re.fullmatch(r"-?[0-9]{1,19}", field):
                    raise ValueError(f"expected integer on line {i}")
                fields[j] = int(field)
        s = Sample(*fields)
        if s.plug != 0 or abs(s.ua) > 10_000_000 or (s.ua > 0 and s.mode != "warm"):
            raise ValueError(f"expected unplugged, nonpositive discharge µA after warmup on line {i}")
        if not (0 <= s.ms < 2**63 and 0 <= s.frames < 2**31 and 2000 <= s.mv <= 5500
                and -400 <= s.temp <= 900 and 0 <= s.level <= 100 and 0 <= s.thermal <= 6
                and (s.uah is None or 0 < s.uah < 2**31)):
            raise ValueError(f"out-of-range reading on line {i}")
        if previous and s.ms < previous.ms:
            raise ValueError(f"time reversal on line {i}")
        previous = s
        yield s


def integrate(rows):
    # Integrate measured current and instantaneous power separately, including jitter.
    charge = energy = 0
    for a, b in zip(rows, rows[1:]):
        dt = b.ms - a.ms
        charge -= (a.ua + b.ua) * dt
        energy -= (a.ua * a.mv + b.ua * b.mv) * dt
    return charge / 7.2e9, energy / 7.2e12  # mAh, mWh


def block(rows):
    start, end = rows[0], rows[-1]
    duration = end.ms - start.ms
    active = start.mode in ("old", "new")
    if len(rows) < 2 or any(a.ms >= b.ms or a.frames > b.frames or a.mode != b.mode
                            for a, b in zip(rows, rows[1:])):
        raise ValueError(f"invalid sample sequence in block {start.block}")
    if abs(duration - 20_000) > 1000 or (active and end.frames == start.frames):
        raise ValueError(f"incomplete animation in block {start.block}")
    mah, mwh = integrate(rows)
    hours = duration / 3_600_000
    return dict(block=start.block, mode=start.mode, ms=duration, samples=len(rows),
                frames=end.frames - start.frames, ma=mah / hours, mw=mwh / hours,
                mah=mah, mwh=mwh, current_changes=sum(a.ua != b.ua for a, b in zip(rows, rows[1:])))


def counter_check(rows):
    # Compare endpoints over the same full window. Never scale the primary estimate
    # to fit the gauge or allocate a delayed charge update to a particular renderer.
    readings = [r.uah for r in rows if r.uah is not None]
    changes = [a - b for a, b in zip(readings, readings[1:]) if a != b]
    report = dict(valid_samples=len(readings), changes=len(changes),
                  min_observed_step_uah=min(map(abs, changes), default=None))
    if len(readings) != len(rows):
        return dict(report, status="missing" if not readings else "partial")
    if not changes:
        return dict(report, status="flat")
    mah, _ = integrate(rows)
    delta = (readings[0] - readings[-1]) / 1000
    report.update(counter_drop_mah=delta, integrated_mah=mah,
                  counter_to_integrated=delta / mah if mah else None)
    if min(changes) < 0:
        status = "nonmonotonic"
    elif len(changes) < 2 * PAIRS:
        status = "coarse_or_stale"
    elif not mah or abs(delta - mah) > 0.2 * mah:
        status = "disagreement_over_20_percent"
    else:
        status = "consistent_within_20_percent"
    return dict(report, status=status)


def paired(values):
    mean = statistics.mean(values)
    margin = T95 * statistics.stdev(values) / math.sqrt(PAIRS)
    return dict(mean=mean, ci95=[mean - margin, mean + margin], pairs=values)


def analyze(text):
    rows = list(samples(text))
    blocks = []
    for number, group in groupby(rows, key=lambda s: s.block):
        if number != len(blocks):
            raise ValueError("expected consecutive blocks starting at zero")
        blocks.append(block(list(group)))
    measured = [b for b in blocks if b["mode"] != "warm"]
    if (len(measured) != 2 * PAIRS + 2 or blocks[-len(measured):] != measured
            or measured[0]["mode"] != "static" or measured[-1]["mode"] != "static"):
        raise ValueError("expected optional warmup, static, eight pairs, static")
    trials = measured[1:-1]
    order = [b["mode"] for b in trials]
    orientations = list(zip(order[::2], order[1::2]))
    if any(orientations.count(pair) != PAIRS // 2 for pair in (("old", "new"), ("new", "old"))):
        raise ValueError("expected four old/new and four new/old pairs")
    # Exclude USB cutover lag from both the estimates and the counter cross-check.
    rows = [r for r in rows if r.mode != "warm"]

    summary = {}
    for mode in ("static", "old", "new"):
        runs = [b for b in measured if b["mode"] == mode]
        seconds = sum(b["ms"] for b in runs) / 1000
        mah = sum(b["mah"] for b in runs)
        mwh = sum(b["mwh"] for b in runs)
        summary[mode] = dict(seconds=seconds, mah=mah, mwh=mwh, ma=mah * 3600 / seconds,
                             mw=mwh * 3600 / seconds, frames=sum(b["frames"] for b in runs))
        if mode != "static":
            summary[mode].update(mah_per_turn=mah * 2 / seconds, mwh_per_turn=mwh * 2 / seconds,
                                 fps=summary[mode]["frames"] / seconds)
    # Each pair has equal statistical weight. Normalize each block to a 2 s turn.
    pairs = [{b["mode"]: b for b in trials[i:i + 2]} for i in range(0, len(trials), 2)]
    savings = {}
    for metric, field in (("ma", "mah_per_turn"), ("mw", "mwh_per_turn")):
        savings[field] = paired([(p["old"][metric] - p["new"][metric]) / 1800 for p in pairs])
    old = summary["old"]["mah_per_turn"]
    savings["percent_of_old_charge"] = 100 * (1 - summary["new"]["mah_per_turn"] / old) if old else None
    old_energy = summary["old"]["mwh_per_turn"]
    savings["percent_of_old_energy"] = (
        100 * (1 - summary["new"]["mwh_per_turn"] / old_energy) if old_energy else None)
    issues = []
    gap = max(b.ms - a.ms for a, b in zip(rows, rows[1:]))
    if gap > 1000:
        issues.append("sample gap exceeds one second")
    if any(b["current_changes"] == 0 for b in trials):
        issues.append("unchanged current throughout an animation block")
    if max(r.thermal for r in rows) >= 3:
        issues.append("severe or higher thermal status")
    counter = counter_check(rows)
    if counter["status"] == "disagreement_over_20_percent":
        issues.append("counter and current differ by more than 20%")
    intervals = [savings[k]["ci95"] for k in ("mah_per_turn", "mwh_per_turn")]
    verdict = "inconclusive"
    if all(low > 0 for low, high in intervals):
        verdict = "lower_new"
    elif all(high < 0 for low, high in intervals):
        verdict = "higher_new"
    else:
        issues.append("paired charge and energy intervals do not establish the same direction")
    return dict(scope="Whole-device gauge estimate, 2 s turns, no baseline subtraction",
                inference="Paired t intervals, df=7, within this run only. Gauge error excluded.",
                calibration="Assumes negative discharge µA and mV. Counter cross-check only, no rescaling.",
                result="inconclusive" if issues else verdict, issues=issues,
                modes=summary, old_minus_new=savings, counter=counter, max_gap_ms=gap,
                level_percent=[rows[0].level, rows[-1].level],
                temperature_c=[min(r.temp for r in rows) / 10, max(r.temp for r in rows) / 10],
                max_thermal=max(r.thermal for r in rows), blocks=blocks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    try:
        with args.csv.open("rb") as stream:
            result = analyze(stream.read(LIMIT + 1).decode("ascii"))
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))
