"""Compare scalar light readings and unplugged power with bracketing static controls."""
import argparse
import csv
import json
import math
import re
from collections import namedtuple
from itertools import groupby
from pathlib import Path
from statistics import mean, median

if __package__:
    from .swirl import LIMIT, counter_check, integrate
else:
    from swirl import LIMIT, counter_check, integrate

HEADER = "ms,block,mode,signal,ua,uah,mv,temp,plug,level,thermal"
Sample = namedtuple("Sample", HEADER.split(","))
LIGHT = ("dark", "room", "bright")
SETTLE_MS = 3000


def samples(text):
    if len(text) > LIMIT or not text.isascii():
        raise ValueError("expected at most 1 MiB of ASCII CSV")
    rows = csv.reader(text.splitlines(), strict=True)
    if next(rows, None) != HEADER.split(","):
        raise ValueError("incorrect CSV header")
    previous = None
    for i, fields in enumerate(rows, 2):
        if len(fields) != len(Sample._fields) or fields[2] not in ("warm", "static", *LIGHT):
            raise ValueError(f"invalid row or mode on line {i}")
        for j, field in enumerate(fields):
            if j == 2:
                continue
            if j == 3:
                if field == "":
                    fields[j] = None
                elif (fields[2] == "static" or len(field) > 32 or
                      not re.fullmatch(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", field)
                      or not math.isfinite(float(field))):
                    raise ValueError(f"invalid signal on line {i}")
                else:
                    fields[j] = float(field)
            elif j in (4, 5) and field in ("", "-2147483648", "-9223372036854775808"):
                fields[j] = None
            elif not re.fullmatch(r"-?[0-9]{1,19}", field):
                raise ValueError(f"expected integer on line {i}")
            else:
                fields[j] = int(field)
        if fields[5] in (-1, 0):
            fields[5] = None
        s = Sample(*fields)
        if s.plug or (s.ua is not None and (abs(s.ua) > 10_000_000 or (s.ua > 0 and s.mode != "warm"))):
            raise ValueError(f"expected unplugged discharge after warmup on line {i}")
        if not (0 <= s.ms < 2**63 and 2000 <= s.mv <= 5500 and -400 <= s.temp <= 900
                and 0 <= s.level <= 100 and 0 <= s.thermal <= 6
                and (s.uah is None or 0 < s.uah < 2**31)):
            raise ValueError(f"out-of-range reading on line {i}")
        if previous and (s.ms < previous.ms or (s.ms == previous.ms and s.block == previous.block)):
            raise ValueError(f"invalid timestamp on line {i}")
        previous = s
        yield s


def block(rows, issues, settle_ms=SETTLE_MS):
    first = rows[0]
    duration = rows[-1].ms - first.ms
    if any(r.mode != first.mode for r in rows) or not 17_000 <= duration <= 31_000:
        raise ValueError(f"expected one 18–30 s phase (±1 s) in block {first.block}")
    steady = [r for r in rows if r.ms - first.ms >= settle_ms]
    if len(steady) < 2:
        raise ValueError(f"insufficient settled samples in block {first.block}")
    seconds = (steady[-1].ms - steady[0].ms) / 1000
    signals = [r.signal for r in steady if r.signal is not None]
    signal = median(signals) if signals else None
    if signal is not None and not math.isfinite(signal):
        raise ValueError(f"signal overflow in block {first.block}")
    currents = [r.ua for r in steady if r.ua is not None]
    ma = mw = None
    if len(currents) != len(steady):
        issues.append(f"block {first.block}: {'partial' if currents else 'missing'} current")
    else:
        if min(currents) == max(currents):
            issues.append(f"block {first.block}: flat current")
        mah, mwh = integrate(steady)
        ma, mw = mah * 3600 / seconds, mwh * 3600 / seconds
    return dict(block=first.block, mode=first.mode, seconds=seconds, samples=len(steady),
                midpoint_ms=(steady[0].ms + steady[-1].ms) / 2, ma=ma, mw=mw,
                signal_samples=len(signals), median_signal=signal)


def analyze(text, settle_ms=SETTLE_MS):
    if type(settle_ms) is not int or not 0 <= settle_ms <= 10_000:
        raise ValueError("settling time must be 0–10000 ms")
    rows = list(samples(text))
    groups = []
    for number, group in groupby(rows, key=lambda s: s.block):
        if number != len(groups):
            raise ValueError("expected consecutive blocks starting at zero")
        groups.append(list(group))
    if groups and groups[0][0].mode == "warm":
        warm = groups.pop(0)
        if any(r.mode != "warm" for r in warm) or not 17_000 <= warm[-1].ms - warm[0].ms <= 31_000:
            raise ValueError("expected one 18–30 s warmup (±1 s)")
    modes = [g[0].mode for g in groups]
    if (modes[::4] != ["static"] * 3 or len(modes) != 9 or
            any(set(modes[i:i+3]) != set(LIGHT) for i in (1, 5))):
        raise ValueError("expected static, three light levels, static, three light levels, static")

    issues = []
    blocks = [block(g, issues, settle_ms) for g in groups]
    # Compare each settled phase with the static current/power interpolated at its midpoint.
    for i in (0, 4):
        left, right = blocks[i], blocks[i+4]
        for b in blocks[i+1:i+4]:
            fraction = (b["midpoint_ms"] - left["midpoint_ms"]) / (right["midpoint_ms"] - left["midpoint_ms"])
            for unit in ("ma", "mw"):
                baseline = None
                if left[unit] is not None and right[unit] is not None:
                    baseline = left[unit] + fraction * (right[unit] - left[unit])
                b["baseline_" + unit] = baseline
                b["extra_" + unit] = b[unit] - baseline if None not in (b[unit], baseline) else None

    summary = {}
    for mode in ("static", *LIGHT):
        runs = [b for b in blocks if b["mode"] == mode]
        fields = ("ma", "mw") if mode == "static" else ("ma", "mw", "extra_ma", "extra_mw")
        summary[mode] = {k: mean(b[k] for b in runs) if all(b[k] is not None for b in runs) else None
                         for k in fields}
        if mode in LIGHT:
            summary[mode]["signal_medians"] = [b["median_signal"] for b in runs]
    dark, room, bright = (summary[k]["signal_medians"] for k in LIGHT)
    if None in dark + room + bright:
        signal = "missing"
    elif max(dark) < min(room) and max(room) < min(bright):
        signal = "ordered"
    else:
        signal = "not_separated"

    # Check the counter across the continuous non-warm window, never per phase.
    measured = [r for g in groups for r in g]
    gap = max(b.ms - a.ms for a, b in zip(measured, measured[1:]))
    if gap > 1000:
        issues.append("sample gap exceeds one second")
    if max(r.thermal for r in measured) >= 3:
        issues.append("severe or higher thermal status")
    counter = (counter_check(measured) if all(r.ua is not None for r in measured)
               else dict(status="current_unavailable"))
    if counter["status"] != "consistent_within_20_percent":
        issues.append("counter: " + counter["status"])
    return dict(scope="Relative signal and whole-device gauge estimates, equal weight per settled phase",
                baseline="Time-interpolated bracketing screen-on static controls",
                settle_ms=settle_ms, signal=signal, issues=issues, max_gap_ms=gap, counter=counter,
                modes=summary, blocks=blocks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--settle-ms", type=int, default=SETTLE_MS,
                        help="ignore the first 0–10000 ms of each phase (default 3000)")
    args = parser.parse_args()
    try:
        with args.csv.open("rb") as stream:
            result = analyze(stream.read(LIMIT + 1).decode("ascii"), args.settle_ms)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))
