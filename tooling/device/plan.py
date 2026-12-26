"""Print-only stock inventory. No subprocess, transport or physical mode."""
import argparse
import re

PROBES = (
    ("shell getprop ro.product.model", "model"),
    ("shell getprop ro.build.fingerprint", "stock build"),
    ("shell getprop ro.build.version.security_patch", "security patch"),
    ("shell getprop ro.boot.verifiedbootstate", "verified boot state"),
    ("shell getprop ro.treble.enabled", "Treble"),
    ("shell getprop ro.product.cpu.abilist", "ABI"),
    ("shell uname -r", "kernel"),
    ("shell wm size", "panel geometry"),
    ("shell wm density", "density"),
    ("shell dumpsys battery", "gauge, charge state"),
    ("shell dumpsys power", "wakefulness, power state"),
    ("shell dumpsys batterystats", "estimated usage, private"),
    ("shell getevent -pl", "input capabilities, private"),
)


def mock_inventory(physical, serial, listing):
    """Validate synthetic data only. Return fixed argv vectors without executing."""
    if physical is not True or not re.fullmatch(r"[A-Za-z0-9]{6,40}", serial or ""):
        raise ValueError("physical mode and explicit serial required")
    lines = listing.strip().splitlines()
    if len(lines) != 2 or lines[0] != "List of devices attached":
        raise ValueError("expected one target")
    fields = lines[1].split()
    if fields[:2] != [serial, "device"] or "model:rabbit_r1" not in fields:
        raise ValueError("synthetic identity mismatch")
    if len([f for f in fields if f.startswith("model:")]) != 1 or not any(
        re.fullmatch(r"usb:[0-9.-]+", f) for f in fields
    ):
        raise ValueError("expected one USB R1")
    return [("adb", "-s", serial, *command.split()) for command, _ in PROBES]


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    print("DRY RUN ONLY. Later explicit owner approval required. Keep identifiers private.")
    print("adb devices -l    # verify exactly one authorized USB R1 against private record")
    for command, purpose in PROBES:
        print(f"adb -s <OWNER_SERIAL> {command}    # {purpose}")
