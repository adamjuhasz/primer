"""Compare separate Light Lab 50% and 100% runs under matched lighting."""
import argparse
import csv
import json
from itertools import groupby
from pathlib import Path

if __package__:
    from . import ambient
else:
    import ambient

ORDER = "warm static dark room bright static bright room dark static".split()


def optical_blocks(text, settle_ms=ambient.SETTLE_MS):
    phases = []
    for _, group in groupby(ambient.samples(text), key=lambda r: r.block):
        rows = list(group)
        if len(phases) >= len(ORDER) or rows[0].mode != ORDER[len(phases)]:
            raise ValueError("expected Light Lab ten-block schedule")
        phases.append(rows)
    if len(phases) != len(ORDER):
        raise ValueError("incomplete Light Lab schedule")
    for rows in phases:
        mode = rows[0].mode
        if mode not in ambient.LIGHT:
            continue
        start = rows[0].ms + settle_ms
        readings = [r for r in rows if r.ms >= start and r.signal is not None]
        times = [start, *(r.ms for r in readings), rows[-1].ms]
        # Use the app's 3 s loss-of-signal watchdog as the coverage limit.
        if max(b - a for a, b in zip(times, times[1:])) > 3000:
            yield mode, None
        else:
            yield mode, [r.signal for r in readings]


def optics(texts, reports):
    medians = {mode: [r["modes"][mode]["signal_medians"] for r in reports] for mode in ambient.LIGHT}
    result = dict(repeat_medians_50_then_100=medians, hysteresis=None)
    by_mode = {mode: [] for mode in ambient.LIGHT}
    for text, report in zip(texts, reports):
        for mode, values in optical_blocks(text, report["settle_ms"]):
            if values is None:
                return dict(result, status="insufficient_coverage")
            by_mode[mode].extend(values)
    # A transition must remain stable after the backlight itself changes the reading.
    low = max(max(by_mode["dark"]), max(by_mode["room"]))
    high = min(by_mode["bright"])
    result.update(max_low=low, min_bright=high, full_minus_half_by_repeat={
        mode: [b - a for a, b in zip(*runs)] for mode, runs in medians.items()
    })
    gap = (high - low) / 3
    if not low < low + gap < high - gap < high:
        return dict(result, status="no_clear_gap")
    return dict(result, status="separated_in_these_runs",
                hysteresis=dict(dim_below=low + gap, brighten_above=high - gap))


def power(half, full):
    issues = [f"{name}: {issue}" for name, run in (("50%", half), ("100%", full)) for issue in run["issues"]]
    low, high = half["modes"], full["modes"]
    result = dict(issues=issues, static_mw_50_then_100=[low["static"]["mw"], high["static"]["mw"]],
                  continuous_meter_extra_mw={mode: [r[mode]["extra_mw"] for r in (low, high)]
                                             for mode in ambient.LIGHT})
    if issues:
        return dict(result, status="inconclusive")
    saving = high["static"]["mw"] - low["static"]["mw"]
    cost = high["bright"]["extra_mw"]
    if saving <= 0 or min(cost, low["room"]["extra_mw"], low["dark"]["extra_mw"]) < 0:
        return dict(result, status="inconclusive")
    # Versus fixed 100%, dimmed fraction f saves f*(saving-low_cost) - (1-f)*cost.
    # Report each low environment separately so no time split is silently assumed.
    scenarios = {}
    for mode in ("room", "dark"):
        net = saving - low[mode]["extra_mw"]
        scenarios[mode] = dict(net_mw_while_dimmed=net, can_save=net > 0,
                               break_even_dimmed_fraction=cost / (cost + net) if net > 0 else None)
    return dict(result, status="point_estimates_only", static_saving_mw=saving,
                bright_penalty_mw=cost, versus_fixed_full=scenarios)


def compare(half, full, settle_ms=ambient.SETTLE_MS):
    if half == full:
        raise ValueError("expected two different captures")
    reports = [ambient.analyze(half, settle_ms), ambient.analyze(full, settle_ms)]
    return dict(settle_ms=settle_ms, optics=optics((half, full), reports), power=power(*reports),
                limits=[
                    "Caller verifies run labels, matched light, placement and temperature. CSV omits display setting.",
                    "Relative signals only. Repeat shifts can include drift. Gap thirds are trial candidates only.",
                    "Whole-device continuous metering versus fixed 100% while awake. No startup or switching cost.",
                    "Only two repeats per level. No statistical confidence or duty-cycled battery-life estimate."
                ])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("half_csv", type=Path)
    parser.add_argument("full_csv", type=Path)
    parser.add_argument("--settle-ms", type=int, default=ambient.SETTLE_MS,
                        help="ignore 0–10000 ms of each phase, including static controls (default 3000)")
    args = parser.parse_args()
    try:
        data = []
        for path in (args.half_csv, args.full_csv):
            with path.open("rb") as stream:
                data.append(stream.read(ambient.LIMIT + 1).decode("ascii"))
        print(json.dumps(compare(*data, settle_ms=args.settle_ms), indent=2, allow_nan=False))
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
