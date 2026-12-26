"""Parse bounded synthetic traces or explicitly unit-tagged capture excerpts."""
import argparse
import json
import math
import re
from pathlib import Path


def percentiles(samples):
    if not samples or any(type(x) not in (float, int) or not math.isfinite(x) or x < 0
                          for x in samples):
        raise ValueError("expected nonempty finite nonnegative millisecond samples")
    ordered = sorted(samples)
    result = {"count": len(ordered)}
    for rank in (50, 95, 99):
        result[f"p{rank}_ms"] = ordered[math.ceil(rank * len(ordered) / 100) - 1]
    return result


def parse(data):
    result = {}
    samples = []
    for line in data.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if match := re.fullmatch(r"transition_ms: (\d+(?:\.\d+)?)", line):
            samples.append(float(match[1]))
            continue
        if match := re.fullmatch(r"(AC|USB|Wireless|Dock) powered: (true|false)", line):
            key, value = match[1], match[2] == "true"
        elif match := re.fullmatch(r"level: (\d{1,3})", line):
            key, value = "level", int(match[1])
            if value > 100:
                raise ValueError("invalid battery level")
        elif match := re.fullmatch(r"mWakefulness=(Awake|Asleep|Dozing|Dreaming)", line):
            key, value = "wakefulness", match[1]
        elif match := re.fullmatch(r"Estimated power use \(mAh\): (\d+(?:\.\d+)?)", line):
            key, value = "estimated_mah", float(match[1])
        elif match := re.fullmatch(r"PM: suspend (entry|exit)(?: \(deep\))?", line):
            key = "suspend_" + match[1]
            result[key] = result.get(key, 0) + 1
            continue
        elif match := re.fullmatch(r"Charge counter: (\d+) uAh", line):
            key, value = "charge_uah", int(match[1])
        elif match := re.fullmatch(r"Current: (-?\d+) uA \(negative=discharge\)", line):
            key, value = "current_ua", int(match[1])
        else:
            raise ValueError("unrecognized excerpt or units")
        if key in result or type(value) is float and not math.isfinite(value):
            raise ValueError("duplicate or invalid reading")
        result[key] = value
    if "current_ua" in result:
        if any(result.get(source) is not False for source in ("AC", "USB", "Wireless", "Dock")):
            raise ValueError("unplugged state required")
        if result["current_ua"] > 0:
            raise ValueError("charging current excluded")
    if samples:
        result["transition"] = percentiles(samples)
    if not result:
        raise ValueError("empty excerpt")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("excerpt", type=Path)
    args = parser.parse_args()
    with args.excerpt.open("rb") as file:
        raw = file.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        parser.error("excerpt exceeds 1 MiB")
    report = parse(raw.decode("utf-8"))
    print(json.dumps(dict(kind="HOST_EXCERPT_UNVERIFIED", readings=report), allow_nan=False))
