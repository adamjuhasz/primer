"""Inspect or configure PrimerLink V4 gestures on one supervised USB R1."""
import json
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import button_layout as layout
from button_layout import require, usb

CONTRACT = Path(__file__).resolve().parents[2] / "contracts/primerlink-v4.json"
SPEC = layout.load_json(CONTRACT, 16384)
ORDER = SPEC["wireOrder"]
BOUNDS = SPEC["bounds"]
DEFAULTS = SPEC["defaultPolicy"]
DEFAULT = SPEC["defaultWire"]
KEY = "primer_side_button_policy"
ACTION = "org.primer.book.SIDE_KEY_V4"
POLICY = "mPrimerSideButtonPolicy="
PRESETS = {"hold_to_talk": {"speechPress": 1, "powerPress": 2},
           "click_hold_to_talk": {"speechPress": 2, "powerPress": 1}}
# Check both views. 'get' alone conflates absence and the literal string null.
# 'list' alone could truncate a malformed value at a newline. The END marker
# protects trailing spaces against the USB transport's strip().
READ = ("set -o pipefail; settings list global | sed -n '/^primer_side_button_policy=/p' "
        "&& settings get global primer_side_button_policy && echo END")
OBSERVER = "dumpsys window policy && echo END"


def validate_fields(fields):
    require(type(fields) is dict and fields and fields.keys() <= BOUNDS.keys(),
            "Expected a nonempty object of known gesture fields")
    for key, value in fields.items():
        low, high = BOUNDS[key]
        require(type(value) is int and low <= value <= high,
                f"{key} must be an integer between {low} and {high}")


def encode(p):
    validate_fields(p)
    require(p.keys() == BOUNDS.keys(), "Incomplete gesture policy")
    require(p["clickMs"] < p["firstSampleMs"] < p["veryLongMs"],
            "Expected clickMs < firstSampleMs < veryLongMs")
    require(p["dispatchMs"] <= p["deliveryMs"], "dispatchMs exceeds deliveryMs")
    require(p["confirmGuardMs"] < p["confirmLimitMs"], "confirmLimitMs must exceed confirmGuardMs")
    require(p["confirmExpiryMs"] > p["confirmLimitMs"] + p["deliveryMs"],
            "confirmExpiryMs must exceed confirmLimitMs plus deliveryMs")
    require(p["leaseMs"] > max(p["firstSampleMs"], p["sampleMs"]) + p["deliveryMs"],
            "leaseMs must cover the longer sample interval plus deliveryMs with time to spare")
    require(p["speechPress"] != p["powerPress"], "Speech and shutdown need different presses")
    require(not p["sleepClicks"] or not p["consumeClicks"],
            "Enable either sleepClicks or consumeClicks, never both")
    last_hold = max(p["speechPress"], p["powerPress"])
    for name in ("sleepClicks", "consumeClicks"):
        require(not p[name] or p[name] >= last_hold, f"{name} would prevent a configured hold")
    wire = ",".join(str(p[name]) for name in ORDER)
    require(len(wire) <= 100 and re.fullmatch(r"(?:0|[1-9][0-9]*)(?:,(?:0|[1-9][0-9]*)){16}", wire),
            "Invalid gesture wire format")
    return wire


def decode(wire):
    require(len(wire) <= 100 and re.fullmatch(r"[0-9]+(?:,[0-9]+){16}", wire),
            "Invalid gesture wire format")
    policy = dict(zip(ORDER, map(int, wire.split(",")), strict=True))
    require(encode(policy) == wire, "Noncanonical gesture wire format")
    return policy


def read(tid):
    lines = usb.shell(tid, READ).split("\n")
    if lines == ["null", "END"]:
        return None
    require(len(lines) == 3 and lines[-1] == "END" and lines[0] == KEY + "=" + lines[1],
            "Invalid stored gesture policy")
    decode(lines[1])
    return lines[1]


def effective(tid):
    lines = usb.shell(tid, OBSERVER).split("\n")
    values = [line.lstrip()[len(POLICY):] for line in lines if line.lstrip().startswith(POLICY)]
    require(lines[-1] == "END" and len(values) == 1, "Missing or ambiguous V4 firmware policy")
    decode(values[0])
    return values[0]


def checked_policy(tid):
    before = read(tid)
    require(effective(tid) == (before or DEFAULT), "Stored and firmware policies disagree")
    return before


def describe(value):
    return json.dumps(decode(value or DEFAULT))


def execute(args):
    layout.validate_target(args)
    require(SPEC["version"] == 4 and SPEC["setting"] == KEY and SPEC["action"] == ACTION
            and len(ORDER) == len(BOUNDS) == 17 and set(ORDER) == BOUNDS.keys()
            and encode(DEFAULTS) == DEFAULT, "Unexpected V4 gesture contract")
    require(args.action in ("show", "set", "reset"), "Invalid gesture command")
    changes = None
    if args.action == "set":
        require((args.config is None) != (args.preset is None), "Expected one preset or config")
        changes = layout.load_json(args.config, 4096) if args.config else PRESETS.get(args.preset)
        validate_fields(changes)

    tid = args.transport
    identity = layout.verify(args, ACTION)
    before = checked_policy(tid)
    if args.action == "show":
        return describe(before)
    after = encode({**decode(before or DEFAULT), **changes}) if changes else None
    if before == after:
        return describe(before) + " (unchanged)"
    require(layout.verify(args, ACTION) == identity and checked_policy(tid) == before,
            "Reader or gesture policy changed before write")
    if before is None:
        print("Previous policy was absent. Restore it with reset.", flush=True)
    else:
        print("Restore with set --config using this previous policy", describe(before), flush=True)
    try:
        if after is None:
            usb.shell(tid, "settings", "delete", "global", KEY)
        else:
            usb.shell(tid, "settings", "put", "global", KEY, after)
        require(layout.verify(args, ACTION) == identity, "Reader changed during write")
        layout.confirm_setting(tid, after, read, effective, DEFAULT)
    except (usb.SetupError, OSError, subprocess.SubprocessError, UnicodeError):
        raise usb.SetupError("Write unconfirmed. Check show before any further change.") from None
    return describe(after) + " (verified)"


if __name__ == "__main__":
    layout.cli(__doc__, execute)
