"""Parse bounded synthetic traces or explicitly unit-tagged capture excerpts."""
import argparse
import json
import math
import re
from pathlib import Path

MAX_BYTES = 1024 * 1024
MAX_READING = 2**63 - 1


def percentiles(samples):
    if not samples or any(type(x) not in (float, int) or not 0 <= x <= MAX_READING
                          for x in samples):
        raise ValueError("expected nonempty finite nonnegative millisecond samples")
    ordered = sorted(samples)
    result = {"count": len(ordered)}
    for rank in (50, 95, 99):
        result[f"p{rank}_ms"] = ordered[math.ceil(rank * len(ordered) / 100) - 1]
    return result


def parse(data):
    if len(data) > MAX_BYTES or not data.isascii():
        raise ValueError("expected ASCII excerpt of at most 1 MiB")
    result = {}
    samples = []
    for line in data.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if match := re.fullmatch(r"transition_ms: (\d{1,19}(?:\.\d{1,12})?)", line):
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
        elif match := re.fullmatch(r"Estimated power use \(mAh\): (\d{1,19}(?:\.\d{1,12})?)", line):
            key, value = "estimated_mah", float(match[1])
        elif match := re.fullmatch(r"PM: suspend (entry|exit)(?: \(deep\))?", line):
            key = "suspend_" + match[1]
            result[key] = result.get(key, 0) + 1
            continue
        elif match := re.fullmatch(r"Charge counter: (\d{1,19}) uAh", line):
            key, value = "charge_uah", int(match[1])
        elif match := re.fullmatch(r"Current: (-?\d{1,19}) uA \(negative=discharge\)", line):
            key, value = "current_ua", int(match[1])
        else:
            raise ValueError("unrecognized excerpt or units")
        if key in result or type(value) in (int, float) and abs(value) > MAX_READING:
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
        raw = file.read(MAX_BYTES + 1)
    try:
        report = parse(raw.decode("ascii"))
    except ValueError:
        parser.error("invalid excerpt, unsupported units or unverified supply state")
    print(json.dumps(dict(kind="HOST_EXCERPT_UNVERIFIED", readings=report), allow_nan=False))
