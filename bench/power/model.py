"""Hypothetical unplugged workload. All currents describe exclusive modes."""
import argparse
import csv
import json
import math
import sys
from pathlib import Path


def model(capacity=1000, usable=0.8, idle_ma=8, active_h=0.25, active_ma=250,
          sync_h=0, sync_ma=0, wake_h=0, wake_ma=0, charging_only=False):
    values = (capacity, usable, idle_ma, active_h, active_ma, sync_h, sync_ma, wake_h, wake_ma)
    if any(type(x) not in (float, int) or x < 0 or x > sys.float_info.max or not math.isfinite(x)
           for x in values):
        raise ValueError("expected finite nonnegative numbers")
    if capacity <= 0 or not 0 < usable <= 1 or type(charging_only) is not bool:
        raise ValueError("invalid capacity, usable fraction or sync mode")
    unplugged_sync = 0 if charging_only else sync_h
    hours = (active_h, unplugged_sync, wake_h)
    if any(h > 24 for h in hours) or math.fsum(hours) > 24:
        raise ValueError("unplugged hours exceed 24")
    idle_h = 24 - math.fsum(hours)
    modes = ((active_h, active_ma), (unplugged_sync, sync_ma), (wake_h, wake_ma))
    for duration, current in (*modes, (idle_h, idle_ma)):
        if duration and current and duration * current == 0:
            raise ValueError("model underflow")
    fixed = sum(duration * current for duration, current in modes)
    daily = fixed + idle_h * idle_ma
    available = capacity * usable
    days = available / daily if daily else None
    if available == 0 or days == 0:
        raise ValueError("model underflow")
    if not math.isfinite(daily) or days is not None and not math.isfinite(days):
        raise ValueError("model overflow")
    result = dict(kind="HOST_HYPOTHETICAL", capacity_mah=capacity, usable_fraction=usable,
                  usable_mah=available, idle_ma=idle_ma, idle_h=idle_h, active_h=active_h,
                  active_ma=active_ma, sync_h=unplugged_sync, sync_ma=sync_ma,
                  wake_h=wake_h, wake_ma=wake_ma, daily_mah=daily, days=days,
                  zero_draw=daily == 0)
    for target in (3, 5, 7):
        remaining = available / target - fixed
        ceiling = remaining / idle_h if idle_h and remaining >= 0 else None
        if ceiling is not None and not math.isfinite(ceiling):
            raise ValueError("model overflow")
        result[f"max_idle_ma_{target}d"] = ceiling
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--capacity", type=float, default=1000)
    parser.add_argument("--usable", type=float, default=0.8)
    parser.add_argument("--active-h", type=float, default=0.25)
    parser.add_argument("--active-ma", type=float, default=250)
    parser.add_argument("--sync-h", type=float, default=0)
    parser.add_argument("--sync-ma", type=float, default=0)
    parser.add_argument("--wake-h", type=float, default=0)
    parser.add_argument("--wake-ma", type=float, default=0)
    parser.add_argument("--charging-only", action="store_true")
    options = vars(parser.parse_args())
    output = options.pop("output")
    try:
        grid = [model(idle_ma=current, **options) for current in (28, 12, 8, 6, 4, 2, 0)]
        report = json.dumps(grid, indent=2, allow_nan=False)
    except ValueError as error:
        parser.error(str(error))
    output.mkdir(parents=True, exist_ok=True)
    (output / "battery.json").write_text(report + "\n")
    with (output / "battery.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=grid[0].keys())
        writer.writeheader()
        writer.writerows(grid)
    print(report)


if __name__ == "__main__":
    main()
