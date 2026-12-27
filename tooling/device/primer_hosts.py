"""Manage one USB R1 from an already trusted computer during an approved session.

Run from tooling/device with python3 primer_hosts.py and these arguments:
  fingerprint /path/to/adbkey.pub
  --serial SERIAL list
  --serial SERIAL add /path/to/adbkey.pub --confirm SHA256
  --serial SERIAL revoke SHA256 --confirm SHA256
Verify the fingerprint independently with the owner of the public key.
After a timeout or disconnect, check list before considering another change.
"""
import argparse
import base64
import hashlib
import re
import subprocess
from pathlib import Path

HASH = r"[0-9a-f]{64}"


def public_key(path):
    if path.suffix != ".pub" or path.is_symlink() or not path.is_file():
        raise ValueError("expected a public .pub file")
    with path.open("rb") as source:
        data = source.read(4097)
    match = re.fullmatch(rb"([A-Za-z0-9+/]{699}=)(?: [ -~]+)?\r?\n?", data)
    if len(data) > 4096 or not match:
        raise ValueError("invalid ADB public key")
    field = match[1]
    raw = base64.b64decode(field, validate=True)
    modulus = int.from_bytes(raw[8:264], "little")
    if (len(raw) != 524 or base64.b64encode(raw) != field
            or raw[:4] != b"\x40\0\0\0" or raw[-4:] != b"\x01\0\x01\0"
            or modulus.bit_length() != 2048 or not modulus & 1
            or (int.from_bytes(raw[4:8], "little") * modulus + 1) % (1 << 32)
            or int.from_bytes(raw[264:520], "little") != pow(2, 4096, modulus)):
        raise ValueError("invalid ADB RSA key")
    return field.decode("ascii"), hashlib.sha256(raw).hexdigest()


def adb(*args):
    result = subprocess.run(["adb", *args], capture_output=True, timeout=10)
    if result.returncode or result.stderr or len(result.stdout) > 16384:
        raise ValueError("ADB command failed")
    return result.stdout.decode("ascii").splitlines()


def transport(serial):
    if not re.fullmatch(r"[A-Za-z0-9]{6,40}", serial or ""):
        raise ValueError("explicit R1 serial required")
    lines = adb("devices", "-l")
    if len(lines) != 3 or lines[0] != "List of devices attached" or lines[2]:
        raise ValueError("expected exactly one device")
    fields = lines[1].split()
    if fields[:2] != [serial, "device"]:
        raise ValueError("expected authorized USB R1")
    properties = {}
    for field in fields[2:]:
        key, sep, value = field.partition(":")
        if not sep or key in properties:
            raise ValueError("ambiguous device identity")
        properties[key] = value
    tid = properties.get("transport_id", "")
    if (properties.get("model") != "r1"
            or properties.get("product") != "haretic_r1"
            or properties.get("device") != "r1"
            or not re.fullmatch(r"[0-9]+(?:[.-][0-9]+)*X?", properties.get("usb", ""))
            or not re.fullmatch(r"[1-9][0-9]{0,18}", tid)):
        raise ValueError("expected USB R1 with transport ID")
    for name, expected in (("ro.product.device", "r1"),
                           ("ro.adb.secure", "1"),
                           ("ro.primer.usb_enrolled_only", "true")):
        if adb("-t", tid, "shell", "getprop", name) != [expected]:
            raise ValueError("R1 enrollment guard failed")
    return tid


def execute(args):
    action = args.action
    if action == "fingerprint":
        return [public_key(args.path)[1]]
    command = [action]
    if action != "list":
        field, digest = public_key(args.path) if action == "add" else (args.digest, args.digest)
        if not re.fullmatch(HASH, digest) or args.confirm != digest:
            raise ValueError("exact SHA256 confirmation required")
        command.append(field)
    tid = transport(args.serial)
    lines = adb("-t", tid, "shell", "cmd", "adb", "primer-hosts", *command)
    success = {"add": "added", "revoke": "revoked"}
    if action == "list":
        if not lines or any(not re.fullmatch(r"(builtin|enrolled) " + HASH, line)
                            for line in lines):
            raise ValueError("invalid host list")
    elif lines != [f"{success[action]} {digest}"]:
        raise ValueError("unconfirmed change")
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--serial")
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("list")
    actions.add_parser("fingerprint").add_argument("path", type=Path)
    for action in ("add", "revoke"):
        mutation = actions.add_parser(action, allow_abbrev=False)
        mutation.add_argument("--confirm", required=True)
        mutation.add_argument("path" if action == "add" else "digest",
                              type=Path if action == "add" else str)
    try:
        for line in execute(parser.parse_args()):
            print(line)
    except (ValueError, OSError, subprocess.SubprocessError):
        parser.error("request failed. Check target, public key and confirmation. "
                     "If a change was attempted, verify list before retrying.")


if __name__ == "__main__":
    main()
