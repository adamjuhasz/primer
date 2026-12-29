"""Analyze an unplugged 50% Light Lab run with one two-second request every five minutes.

The primary window is fixed before looking at the data. It starts one second
before the scheduled marker, includes camera startup, and ends ten seconds
after the scheduled close. Subtract four symmetric, camera-off windows of the
same length within each cycle. No samples are discarded as startup transients.
"""
import argparse
from bisect import bisect_right
import csv
import json
import math
from pathlib import Path
import re
from statistics import mean, median, stdev

if __package__:
    from .ambient import HEADER, Sample
    from .swirl import counter_check
else:
    from ambient import HEADER, Sample
    from swirl import counter_check

LIMIT = 2 * 1024 * 1024
WARM = 30_000
CYCLE = 300_000
COUNT = 5
END = WARM + CYCLE * COUNT
ON = 2_000
MARKERS = (30_000, 90_000, 150_000, 210_000, 270_000)
EVENTS = ("request", "opened", "first", "close", "closed")
PRIMARY = (-1000, ON + 10_000)
T95 = 2.776445105  # Two-sided Student t with four degrees of freedom.


def _rows(text, header, limit):
    if len(text) > limit or not text.isascii():
        raise ValueError("expected bounded ASCII CSV")
    rows = csv.reader(text.splitlines(), strict=True)
    fields = header.split(",")
    if next(rows, None) != fields:
        raise ValueError("incorrect CSV header")
    for line, values in enumerate(rows, 2):
        if len(values) != len(fields):
            raise ValueError(f"incorrect columns on line {line}")
        yield values


def _integer(value):
    if not re.fullmatch(r"-?[0-9]{1,19}", value):
        raise ValueError("expected bounded integer")
    return int(value)


def _schedule(ms):
    if ms < WARM:
        return 0, "warm"
    cycle, offset = divmod(ms - WARM, CYCLE)
    for marker in MARKERS:
        if marker <= offset < marker + ON:
            return cycle + 1, "burst" if marker == MARKERS[2] else "sham"
    return min(COUNT, cycle + 1), "idle"


def _samples(text):
    previous = None
    for fields in _rows(text, HEADER, LIMIT):
        ms, block, mode, signal, ua, uah, mv, temp, plug, level, thermal = fields
        ms, block = _integer(ms), _integer(block)
        if not 0 <= ms <= END + 1000 or (block, mode) != _schedule(ms):
            raise ValueError("unexpected burst schedule")
        if previous is None:
            if ms != 0:
                raise ValueError("missing warmup")
        elif previous >= END or not 0 < ms - previous <= 2000:
            raise ValueError("invalid sample interval or extra samples")
        previous = ms
        if signal and (mode != "burst" or len(signal) > 32 or
                       not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?", signal)
                       or not math.isfinite(float(signal))):
            raise ValueError("invalid or unexpected light signal")
        counter = None if uah in ("", "-1", "0", "-2147483648", "-9223372036854775808") else _integer(uah)
        r = Sample(ms, block, mode, float(signal) if signal else None, _integer(ua), counter,
                   *map(_integer, (mv, temp, plug, level, thermal)))
        if r.plug != 0 or abs(r.ua) > 10_000_000 or (block and r.ua > 0):
            raise ValueError("expected unplugged discharge after warmup")
        if not (3000 <= r.mv <= 4800 and 50 <= r.temp <= 405 and 30 <= r.level <= 100
                and 0 <= r.thermal <= 1 and (r.uah is None or 0 < r.uah < 2**31)):
            raise ValueError("unsafe or invalid gauge reading")
        yield r
    if previous is None or previous < END:
        raise ValueError("incomplete five-cycle capture")


def _events(text, samples):
    events = list(_rows(text, "ms,block,event", 16_384))
    if len(events) != COUNT * len(EVENTS):
        raise ValueError("expected five complete open/close sequences")
    result = []
    for cycle in range(COUNT):
        t = WARM + cycle * CYCLE + MARKERS[2]
        entry = {}
        for i, name in enumerate(EVENTS):
            ms, block, event = events[cycle * len(EVENTS) + i]
            if _integer(block) != cycle + 1 or event != name:
                raise ValueError("unexpected event order")
            entry[name] = _integer(ms)
        req, opened, first, close, closed = entry.values()
        if not (t <= req <= opened <= first < close <= closed <= t + PRIMARY[1]
                and req < t + 1000 and abs(close - t - ON) <= 1000):
            raise ValueError("bad timing or shutdown outside primary window")
        light = [r for r in samples if r.block == cycle + 1 and r.signal is not None]
        if (not light or abs(light[0].ms - first) > 200 or light[0].ms < opened
                or light[-1].ms > close):
            raise ValueError(f"light readings and camera events disagree in cycle {cycle + 1}")
        result.append(dict(request_ms=req, schedule_lag_ms=req - t, opened_ms=opened - req,
                           first_signal_ms=first - req, request_until_close_ms=close - req,
                           close_until_closed_ms=closed - close, signal_count=len(light)))
    return result


class Trace:
    """Integrate linearly interpolated instantaneous power and current on exact time boundaries."""

    def __init__(self, rows):
        self.times = [r.ms for r in rows]
        self.ma = [-r.ua / 1000 for r in rows]
        self.mw = [-r.ua * r.mv / 1e6 for r in rows]

    def window(self, start, end, hold=None):
        if not self.times[0] <= start < end <= self.times[-1]:
            raise ValueError("incomplete integration window")
        mj = mas = 0.0
        gap = 0
        i = bisect_right(self.times, start) - 1
        while self.times[i] < end:
            a, b = self.times[i:i+2]
            left, right = max(a, start), min(b, end)
            gap = max(gap, b - a)
            dt = (right - left) / 1000
            # Linear interpolation averaged over this possibly clipped interval.
            f = (left + right - 2 * a) / (2 * (b - a)) if hold is None else hold
            mj += dt * ((1 - f) * self.mw[i] + f * self.mw[i + 1])
            mas += dt * ((1 - f) * self.ma[i] + f * self.ma[i + 1])
            i += 1
        return dict(mj=mj, mas=mas, max_gap_ms=gap)


def _contrast(trace, start, window, hold=None):
    # Symmetry cancels linear power drift. Inner minus outer shams provide
    # an instrument/background check without an actual camera event.
    points = [trace.window(start + m + window[0], start + m + window[1], hold) for m in MARKERS]
    a, b, active, c, d = points
    controls = (a, b, c, d)
    return dict(extra_mj=active["mj"] - mean(p["mj"] for p in controls),
                extra_mas=active["mas"] - mean(p["mas"] for p in controls),
                active_mj=active["mj"], sham_mj=[p["mj"] for p in controls],
                placebo_mj=(b["mj"] + c["mj"] - a["mj"] - d["mj"]) / 2,
                active_max_gap_ms=active["max_gap_ms"],
                sham_max_gap_ms=max(p["max_gap_ms"] for p in controls))


def _stats(values):
    center = mean(values)
    spread = stdev(values)
    margin = T95 * spread / math.sqrt(COUNT)
    return dict(mean=center, median=median(values), sd=spread, range=[min(values), max(values)],
                ci95=[center - margin, center + margin])


def _phases(trace, start, event):
    """Partition the primary integral using each cycle's actual request and close times.

    These are clock intervals, not attribution to specific hardware or a
    measurement of ISP startup. Gauge response can spill across boundaries.
    """
    request = event["schedule_lag_ms"]
    first = request + event["first_signal_ms"]
    close = request + event["request_until_close_ms"]
    times = (PRIMARY[0], request, first, close, PRIMARY[1])
    names = ("before_request", "until_first_reading", "reading_to_close", "after_close")
    return {name: _contrast(trace, start, (a, b))["extra_mj"] if b > a else 0.0
            for name, a, b in zip(names, times, times[1:])}


def analyze(gauge_csv, events_csv):
    rows = list(_samples(gauge_csv))
    events = _events(events_csv, rows)
    trace = Trace(rows)
    measured = [r for r in rows if WARM <= r.ms <= END]
    counter = counter_check(measured)
    counter["increases"] = sum(b.uah > a.uah for a, b in zip(measured, measured[1:])
                               if a.uah is not None and b.uah is not None)
    whole = trace.window(WARM, END)
    seconds = CYCLE / 1000
    cycles = []
    for index, event in enumerate(events):
        start = WARM + index * CYCLE
        total = trace.window(start, start + CYCLE)
        primary = _contrast(trace, start, PRIMARY)
        cycles.append(dict(block=index + 1, **event, **primary, cycle_mw=total["mj"] / seconds,
                           phase_mj=_phases(trace, start, event),
                           cycle_mah=total["mas"] / 3600, extra_mw=primary["extra_mj"] / seconds,
                           extra_mah_per_hour=primary["extra_mas"] / seconds,
                           tail_5s_mj=_contrast(trace, start, (-1000, ON + 5000))["extra_mj"],
                           tail_20s_mj=_contrast(trace, start, (-1000, ON + 20_000))["extra_mj"],
                           late_mj=_contrast(trace, start, (PRIMARY[1], ON + 20_000))["extra_mj"],
                           pre_mj=_contrast(trace, start, (-14_000, -1000))["extra_mj"],
                           left_hold_mj=_contrast(trace, start, PRIMARY, 0)["extra_mj"],
                           right_hold_mj=_contrast(trace, start, PRIMARY, 1)["extra_mj"]))
    metrics = {k: _stats([r[k] for r in cycles]) for k in (
        "extra_mj", "extra_mw", "extra_mah_per_hour", "placebo_mj", "pre_mj",
        "tail_5s_mj", "tail_20s_mj", "late_mj", "left_hold_mj", "right_hold_mj")}
    timing = [b["request_ms"] - a["request_ms"] for a, b in zip(cycles, cycles[1:])]
    issues = []
    if whole["max_gap_ms"] > 350:
        issues.append("sample gaps >350 ms may hide brief peaks")
    if any(max(r["active_max_gap_ms"], r["sham_max_gap_ms"]) > 350 for r in cycles):
        issues.append("gaps >350 ms intersect primary measurement windows")
    if any(abs(r["request_until_close_ms"] - ON) > 250 for r in cycles):
        issues.append("request duration differs from 2 s by more than 250 ms")
    if any(abs(ms - CYCLE) > 250 for ms in timing):
        issues.append("request spacing differs from 300 s by more than 250 ms")
    if counter["status"] != "consistent_within_20_percent":
        issues.append("charge counter " + counter["status"])
    if len({r.ua for r in measured}) == 1:
        issues.append("flat current after warmup")
    if metrics["extra_mj"]["ci95"][0] <= 0:
        issues.append("within-run interval does not resolve a positive increment")
    if any(abs(metrics[k]["mean"]) >= abs(metrics["extra_mj"]["mean"])
           for k in ("pre_mj", "placebo_mj", "late_mj")):
        issues.append("control or late-window contrast at least as large as primary estimate")
    phase_mean = {k: mean(c["phase_mj"][k] for c in cycles) for k in cycles[0]["phase_mj"]}
    return dict(scope="Five 300 s cycles after 30 s warmup. Whole-device signed gauge estimates.",
                mean_phase_mj=phase_mean,
                method="Main window -1 to +12 s at each planned marker minus four symmetric shams. "
                       "Sensitivity tails end 5 and 20 s after planned close. No outliers removed.",
                limitations="Exploratory t intervals across five cycles (df=4) assume independent cycles. "
                            "They exclude calibration uncertainty, sampling aliasing and missed peaks. "
                            "The two hold methods test sensitivity to interpolation. Phase energies "
                            "are time-aligned to software events and include fuel-gauge lag.",
                samples=len(rows), issues=issues, request_spacing_ms=timing,
                temperature_c=[min(r.temp for r in rows) / 10, max(r.temp for r in rows) / 10],
                level_percent=[rows[0].level, rows[-1].level], max_thermal=max(r.thermal for r in rows),
                max_gap_ms=whole["max_gap_ms"], counter=counter,
                measured_mah=whole["mas"] / 3600, measured_mwh=whole["mj"] / 3600,
                measured_mean_mw=whole["mj"] / (COUNT * seconds), metrics=metrics, cycles=cycles)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gauge_csv", type=Path)
    parser.add_argument("events_csv", type=Path)
    args = parser.parse_args()
    try:
        with args.gauge_csv.open("rb") as gauge, args.events_csv.open("rb") as events:
            report = analyze(gauge.read(LIMIT + 1).decode("ascii"), events.read(16_385).decode("ascii"))
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
