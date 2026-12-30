"""Read or change the supervised R1 side-button preset over authenticated USB."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import re
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import primer_wifi as usb

KEY = "primer_side_button_layout"
PRESETS = ("hold_to_talk", "click_hold_to_talk")
BOOK = "org.primer.book"
ACTION = BOOK + ".SIDE_KEY_V3"
ADMIN = BOOK + "/org.primer.policy.PrimerAdmin"
POLICY = "mPrimerSideButtonLayout="
# Keep other global settings on the device. A final marker protects trailing
# spaces from primer_wifi.adb's strip() and distinguishes an absent row.
READ_LAYOUT = ("set -o pipefail; settings list global | "
               "sed -n '/^primer_side_button_layout=/p' && echo END")


def require(ok, message):
    if not ok:
        raise usb.SetupError(message)


def load_layout(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as source:
        require(stat.S_ISREG(os.fstat(source.fileno()).st_mode), "Expected a regular layout file")
        raw = source.read(257)
    require(len(raw) <= 256, "Layout file exceeds 256 bytes")
    try:
        data = json.loads(raw, object_pairs_hook=usb.unique)
    except (ValueError, RecursionError):
        raise usb.SetupError("Invalid layout JSON") from None
    require(type(data) is dict and set(data) == {"layout"} and data["layout"] in PRESETS,
            "Expected exactly one supported layout")
    return data["layout"]


def registered_reader(dump, pid):
    # A broadcast history entry or a resolver table entry cannot prove a live
    # receiver. Match the action within the foreground reader's ReceiverList.
    section = re.search(r"(?ms)^ *Registered Receivers: *\n(.*?)(?=^ *\S[^\n]*: *$|^\S|\Z)", dump)
    if not section:
        return False
    records = re.split(r"(?m)^\s*\* ReceiverList\{", section.group(1))[1:]
    matches = [record for record in records
               if re.search(r'(?m)^\s*Action: "' + re.escape(ACTION) + r'"\s*$', record)]
    return len(matches) == 1 and bool(re.search(
        rf"\b{pid} {re.escape(BOOK)}:reader/\d+/u0(?:\s|\}})", matches[0].splitlines()[0]))


def verify(args):
    config = {"serial_sha256": hashlib.sha256(args.serial.encode("ascii")).hexdigest(),
              "vbmeta_sha256": args.vbmeta_sha256}
    require(usb.target(config) == args.transport, "Wrong USB transport")
    identity = usb.verified(config, 0, haretic=True)
    require(identity[0] == args.transport, "USB transport changed")
    tid = args.transport
    owners = usb.shell(tid, "dpm", "list-owners")
    require(re.fullmatch(r"(?:1 owner:\n)?User +0: admin=" + re.escape(ADMIN) +
                         r",DeviceOwner(?:,Affiliated)?", owners), "Expected sole Primer device owner")
    state = usb.shell(tid, "dumpsys", "activity", "activities")
    locks = re.findall(r"mLockTaskModeState=(\w+)", state)
    resumed = [s for s in state.splitlines() if "ResumedActivity:" in s]
    focus = [s for s in usb.shell(tid, "dumpsys", "window", "displays").splitlines()
             if "mCurrentFocus=" in s]
    require(locks == ["LOCKED"] and len(resumed) == len(focus) == 1
            and re.search(r"\bu0 org\.primer\.book/\.BookActivity(?:\s|})", resumed[0])
            and re.search(r"\bu0 org\.primer\.book/org\.primer\.book\.BookActivity}", focus[0]),
            "Expected locked, focused Primer reader")
    require("mWakefulness=Awake" in usb.shell(tid, "dumpsys", "power").split(),
            "Expected awake reader")
    pid = usb.shell(tid, "pidof", BOOK + ":reader")
    require(re.fullmatch("[1-9][0-9]*", pid) and registered_reader(
        usb.shell(tid, "dumpsys", "activity", "broadcasts", BOOK), pid),
        "Expected one live Primer V3 receiver")
    return identity, pid


def read(tid):
    rows = usb.shell(tid, READ_LAYOUT).splitlines()
    if rows == ["END"]:
        return None
    require(len(rows) == 2 and rows[1] == "END" and rows[0].startswith(KEY + "="),
            "Invalid stored layout")
    value = rows[0][len(KEY) + 1:]
    require(value in PRESETS, "Invalid stored layout")
    return value


def effective(tid):
    lines = usb.shell(tid, "dumpsys", "window", "policy").splitlines()
    values = [line.lstrip()[len(POLICY):] for line in lines if line.lstrip().startswith(POLICY)]
    require(len(values) == 1 and values[0] in PRESETS, "Missing or invalid firmware layout")
    return values[0]


def checked_layout(tid):
    value = read(tid)
    require(effective(tid) == (value or PRESETS[0]), "Stored and firmware layouts disagree")
    return value


def confirm(tid, expected):
    require(read(tid) == expected, "Readback mismatch")
    for attempt in range(10):
        if effective(tid) == (expected or PRESETS[0]):
            require(read(tid) == expected, "Layout changed during verification")
            return
        if attempt < 9:
            time.sleep(0.2)
    raise usb.SetupError("Firmware observer did not apply layout")


def describe(value):
    return value or PRESETS[0] + " (default)"


def execute(args):
    require(re.fullmatch("[1-9][0-9]{0,18}", args.transport)
            and re.fullmatch("[A-Za-z0-9]{6,40}", args.serial)
            and re.fullmatch("[a-f0-9]{64}", args.vbmeta_sha256), "Invalid target identity")
    require(args.action in ("show", "set", "reset"), "Invalid layout command")
    after = None
    if args.action == "set":
        after = load_layout(args.config) if args.config else args.preset
        require(after in PRESETS, "Invalid layout command")
    identity = verify(args)
    tid = args.transport
    before = checked_layout(tid)
    if args.action == "show":
        return describe(before)
    if before == after:
        return describe(before) + " (unchanged)"
    require(verify(args) == identity and checked_layout(tid) == before, "Reader or layout changed before write")
    rollback = "reset" if before is None else "set " + before
    print("Previous layout:", describe(before), flush=True)
    print("To restore it, use the same verified target with:", rollback, flush=True)
    try:
        if after is None:
            usb.shell(tid, "settings", "delete", "global", KEY)
        else:
            usb.shell(tid, "settings", "put", "global", KEY, after)
        require(verify(args) == identity, "Reader changed during write")
        confirm(tid, after)
    except (usb.SetupError, OSError, subprocess.SubprocessError, UnicodeError):
        raise usb.SetupError("Write unconfirmed. Check show before any further change.") from None
    return describe(after) + " (verified)"


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--transport", required=True)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--vbmeta-sha256", required=True)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("show")
    choice = actions.add_parser("set").add_mutually_exclusive_group(required=True)
    choice.add_argument("preset", nargs="?", choices=PRESETS)
    choice.add_argument("--config", type=Path)
    actions.add_parser("reset")
    try:
        print(execute(parser.parse_args()))
    except usb.SetupError as error:
        sys.exit(str(error))
    except (OSError, subprocess.SubprocessError, UnicodeError):
        sys.exit("ADB verification failed")


if __name__ == "__main__":
    main()
