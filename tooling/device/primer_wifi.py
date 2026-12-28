"""Mac-side network setup for one authenticated PrimerOS R1 after installation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
import sys
import time

PROFILE = Path.home() / "Library/Application Support/PrimerOS/install.json"
SERVICE = "org.primer.install.wifi"
ADB = Path(__file__).resolve().parents[2] / ".local/sdk/platform-tools/adb"


class SetupError(Exception):
    """Only static, non-sensitive messages should be shown on the terminal."""


def require(ok, reason):
    if not ok:
        raise SetupError(reason)


def unique(items):
    require(len(dict(items)) == len(items), "Duplicate profile field")
    return dict(items)


def profile(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        meta = os.fstat(f.fileno())
        require(stat.S_ISREG(meta.st_mode) and meta.st_uid == os.getuid()
                and meta.st_nlink == 1 and not meta.st_mode & 0o077,
                "Use an owner-only regular file (chmod 600)")
        raw = f.read(4097)
    require(len(raw) <= 4096, "Oversized install profile")
    try:
        data = json.loads(raw, object_pairs_hook=unique)
    except (ValueError, RecursionError):
        raise SetupError("Invalid install profile JSON") from None
    require(type(data) is dict and set(data) == {"ssid", "security", "serial_sha256", "vbmeta_sha256"}
            and all(type(v) is str for v in data.values()), "Unexpected fields in install profile")
    for k in ("serial_sha256", "vbmeta_sha256"):
        require(re.fullmatch("[a-f0-9]{64}", data[k]), "Invalid device or image digest")
    ssid = data["ssid"]
    require(ssid.isprintable() and 1 <= len(ssid.encode()) <= 32, "Invalid SSID")
    require(data["security"] in ("wpa2", "wpa3"), "Choose wpa2 or wpa3")
    return data


def set_password(config):
    require(sys.stdin.isatty(), "Set the password from an interactive Mac terminal")
    # -w must remain last. macOS prompts on the controlling TTY with echo off.
    result = subprocess.run(["/usr/bin/security", "add-generic-password", "-U",
                             "-s", SERVICE, "-a", config["ssid"], "-w"], timeout=120)
    require(result.returncode == 0, "Could not save the installer credential")


def keychain(config, *, metadata_only=False):
    args = ["/usr/bin/security", "find-generic-password", "-s", SERVICE, "-a", config["ssid"]]
    if not metadata_only:
        args.append("-w")
    p = subprocess.run(args, capture_output=True, timeout=120)
    require(p.returncode == 0, "Matching Wi-Fi entry missing or Keychain access denied")
    if not metadata_only:
        return p.stdout.removesuffix(b"\n").decode()


def command(config, password):
    require(password.isprintable() and 8 <= len(password.encode()) <= 63, "Invalid Wi-Fi passphrase")
    return (shlex.join(["cmd", "wifi", "connect-network", config["ssid"],
                        config["security"], password]) + "\n").encode()


def adb(*args, payload=None):
    require(not any(os.environ.get(n) for n in ("ANDROID_SERIAL", "ADB_SERVER_SOCKET",
                "ANDROID_ADB_SERVER_ADDRESS", "ANDROID_ADB_SERVER_PORT", "ADB_TRACE")),
            "Unexpected ADB override or tracing")
    p = subprocess.run([str(ADB), *args], input=payload, capture_output=True, timeout=35)
    require(p.returncode == 0, "ADB operation failed")
    # Never relay output from the command carrying the credential.
    return "" if payload is not None else p.stdout.decode().strip()


def target(config):
    rows = adb("devices", "-l").splitlines()
    require(rows and rows[0] == "List of devices attached", "Unexpected ADB response")
    if len(rows) == 1:
        return None
    require(len(rows) == 2, "Ambiguous ADB targets")
    fields = rows[1].split()
    require(len(fields) >= 3 and hashlib.sha256(fields[0].encode()).hexdigest() == config["serial_sha256"],
            "Different device connected")
    if fields[1] == "offline":
        return None
    require(fields[1] == "device", "Device is not authorized")
    attrs = unique([part.partition(":")[::2] for part in fields[2:]])
    tid = attrs.get("transport_id", "")
    require(re.fullmatch(r"[1-9]\d{0,18}", tid)
            and re.fullmatch(r"[0-9]+(?:[.-][0-9]+)*X?", attrs.get("usb", ""))
            and attrs.get("device") == "r1" and attrs.get("product") == "haretic_r1",
            "Expected a physical USB R1")
    return tid


def shell(tid, *args):
    return adb("-t", tid, "shell", *args)


def verified(config, wait, *, haretic=False):
    deadline = time.monotonic() + wait
    while True:
        tid = target(config)
        if tid and shell(tid, "getprop", "sys.boot_completed") == "1" and (
                not haretic or shell(tid, "getprop", "init.svc.bootanim") == "stopped"):
            break
        require(time.monotonic() < deadline, "Waiting for the configured R1 to finish booting")
        time.sleep(2)
    boot_id = None
    if haretic:
        boot_id = shell(tid, "cat", "/proc/sys/kernel/random/boot_id")
        require(re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", boot_id),
                "Missing or invalid boot identity")
        serial = shell(tid, "getprop", "ro.boot.serialno")
        require(serial and hashlib.sha256(serial.encode()).hexdigest() == config["serial_sha256"],
                "Boot serial mismatch")
        suffix = shell(tid, "getprop", "ro.boot.slot_suffix")
        slot = shell(tid, "getprop", "ro.boot.slot")
        require((suffix or slot) and suffix in ("", "_a") and slot in ("", "a"),
                "Expected slot A")
        require(shell(tid, "getprop", "ro.boot.verifiedbootstate") == "orange",
                "Unexpected verified boot state")
        policy = ("ro.haretic.version", "haretic-20261222-1654-nightly")
    else:
        policy = ("ro.primer.usb_enrolled_only", "true")
    for name, expected in (("ro.adb.secure", "1"), ("ro.kernel.qemu", ""),
                           ("ro.product.device", "r1"), policy,
                           ("ro.boot.vbmeta.digest", config["vbmeta_sha256"])):
        value = shell(tid, "getprop", name)
        require(value == expected or (name == "ro.kernel.qemu" and value == "0"),
                "Device or PrimerOS build verification failed")
    require(shell(tid, "id", "-u") == "2000" and shell(tid, "am", "get-current-user") == "0",
            "Expected an unprivileged USB shell and primary Android user")
    if haretic:
        require(shell(tid, "cat", "/proc/sys/kernel/random/boot_id") == boot_id,
                "Boot changed during verification")
        return tid, boot_id
    return tid, None


def connected(tid, config):
    status = shell(tid, "cmd", "wifi", "status")
    if f'Wifi is connected to "{config["ssid"]}"' not in status.splitlines():
        return False
    return any(re.search(r"\bWIFI\b", line) and re.search(r"\bVALIDATED\b", line)
               and re.search(r"\bINTERNET\b", line)
               for line in shell(tid, "dumpsys", "connectivity").splitlines())


def apply(config, wait=0, *, haretic=False):
    identity = verified(config, wait, haretic=haretic)
    tid, _ = identity
    if connected(tid, config):
        return "Already connected and validated"
    status = shell(tid, "cmd", "wifi", "status")
    if "Wifi is disabled" in status.splitlines():
        require(verified(config, 0, haretic=haretic) == identity,
                "USB connection or boot changed before Wi-Fi setup")
        shell(tid, "cmd", "wifi", "set-wifi-enabled", "enabled")
        for _ in range(15):
            time.sleep(1)
            status = shell(tid, "cmd", "wifi", "status")
            if "Wifi is enabled" in status.splitlines():
                break
    require("Wifi is enabled" in status.splitlines(), "Wi-Fi is unavailable")
    payload = command(config, keychain(config))
    # The user may have spent time approving a macOS prompt. Recheck before sending.
    require(verified(config, 0, haretic=haretic) == identity,
            "USB transport or boot changed during Keychain access")
    adb("-t", tid, "shell", "-T", "sh", "-s", payload=payload)
    del payload
    for _ in range(24):
        require(target(config) == tid and (not haretic or
                shell(tid, "cat", "/proc/sys/kernel/random/boot_id") == identity[1]),
                "USB connection or boot changed")
        if connected(tid, config):
            return "Connected to the configured network with validated Internet"
        time.sleep(2)
    raise SetupError("Wi-Fi not validated. Check the network and retry setup without reflashing")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--profile", type=Path, default=PROFILE)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--set-password", action="store_true", help="Save or replace the dedicated Keychain item")
    mode.add_argument("--check", action="store_true", help="Check profile and Keychain metadata only")
    mode.add_argument("--apply", action="store_true", help="Configure the verified USB R1")
    mode.add_argument("--apply-haretic-increment", action="store_true",
                      help="Configure a pinned Haretic incremental build retaining upstream USB policy")
    parser.add_argument("--wait-for-boot", action="store_true", help="Wait up to five minutes")
    args = parser.parse_args()
    try:
        config = profile(args.profile)
        if args.set_password:
            set_password(config)
            print("Saved installer credential in Keychain")
        elif args.check:
            keychain(config, metadata_only=True)
            print("Private profile and matching Keychain entry found")
        else:
            print(apply(config, 300 if args.wait_for_boot else 0, haretic=args.apply_haretic_increment))
    except SetupError as exc:
        sys.exit(str(exc))
    except (OSError, subprocess.SubprocessError, UnicodeError):
        sys.exit("Setup unavailable. Check the private profile, Keychain and USB connection")


if __name__ == "__main__":
    main()
