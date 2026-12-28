#!/usr/bin/env python3
"""Offline target-files checks for the connected USB maintenance profile."""
import argparse
import base64
import re
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

KEYS = "PRODUCT/etc/security/adb_keys"
LINKS = ("ROOT/adb_keys", "BOOT/RAMDISK/adb_keys")
LIMIT = 65536
PROPERTIES = {
    "ro.build.type": "user",
    "ro.debuggable": "0",
    "ro.secure": "1",
    "ro.adb.secure": "1",
    "ro.primer.usb_enrolled_only": "true",
    "persist.sys.usb.config": "adb",
}


def keys(data):
    result = set()
    for line in data.split(b"\n"):
        fields = line.strip(b" \t\r").split()
        if not fields:
            continue
        token = fields[0]
        raw = base64.b64decode(token, validate=True)
        if (len(raw) != 524 or raw[:4] != b"\x40\0\0\0"
                or raw[-4:] not in (b"\x01\0\x01\0", b"\x03\0\0\0")
                or base64.b64encode(raw) != token or raw in result):
            raise ValueError("invalid ADB public key")
        result.add(raw)
    if not result:
        raise ValueError("empty ADB key list")
    return result


def audit(archive, public_keys):
    entries = archive.infolist()
    files = {item.filename: item for item in entries}
    if len(files) != len(entries):
        return ["duplicate archive entries"]

    def regular(name):
        item = files.get(name)
        return item and item.file_size and not stat.S_ISLNK(item.external_attr >> 16)

    def read(name, limit=LIMIT):
        if files[name].file_size > limit:
            raise ValueError("oversized metadata")
        return archive.read(name)

    errors = []
    for name in ("SYSTEM/bin/sh", "SYSTEM/priv-app/Shell/Shell.apk"):
        if not regular(name):
            errors.append("missing " + name)
    apex = [name for name in files if re.fullmatch(
        r"SYSTEM/apex/com\.android\.adbd(?:@\d+)?\.c?apex", name)]
    if len(apex) != 1 or not regular(apex[0]):
        errors.append("expected one com.android.adbd APEX")
    if any(re.search(r"(?:^|/)(?:Settings|Development|DevTools|DeveloperSettings|"
                     r"LineageParts|SettingsIntelligence)\.apk$", name, re.I)
           for name in files):
        errors.append("settings or developer UI present")

    seen = set()
    for name in files:
        if not name.endswith((".prop", "/prop.default")) or not regular(name):
            continue
        # Recovery carries a separate copy of the system properties.
        recovery = name.startswith(("BOOT/", "RECOVERY/"))
        local = set() if recovery else seen
        for line in read(name, 1024 * 1024).decode().splitlines():
            key, _, value = line.partition("=")
            key, value = key.strip(), value.strip()
            if key in PROPERTIES:
                if key == "ro.adb.secure" and key in local:
                    errors.append("duplicate ro.adb.secure")
                local.add(key)
                if value != PROPERTIES[key]:
                    errors.append("unsafe " + key)
            if (key in ("service.adb.listen_addrs", "persist.adb.tls_server.enable",
                        "service.adb.root", "persist.sys.root_access", "persist.adb.tradeinmode",
                        "ro.force.debuggable")
                    and value not in ("", "0")) or (
                    key.endswith("adb.tcp.port") and value not in ("", "-1")) or (
                    key == "ro.adb.secure.recovery" and value != "1"):
                errors.append("unsafe ADB endpoint or privilege")
    for key in sorted(PROPERTIES.keys() - seen):
        errors.append("missing " + key)

    if any(name.endswith("/adb_keys") and name not in (*LINKS, KEYS)
           for name in files):
        errors.append("unexpected adb_keys location")
    if any(name not in files or not stat.S_ISLNK(files[name].external_attr >> 16)
           or read(name) != b"/product/etc/security/adb_keys" for name in LINKS):
        errors.append("missing or incorrect adb_keys links")
    if not regular(KEYS) or keys(read(KEYS)) != public_keys:
        errors.append("embedded ADB public keys differ from allowlist")
    return errors


def check_homes(homes, launcher):
    expected = [("org.primer.book", "org.primer.book.BookActivity", "0")]
    if launcher:
        expected.append(("com.android.launcher3", "com.android.launcher3.uioverrides.QuickstepLauncher", "(type 0x10)0xfffffff6"))
    if sorted(homes) != sorted(expected):
        raise ValueError("unexpected enabled HOME or priority")


def inspect_runtime_payloads(archive, host_management=False, launcher=False):
    """Inspect compiled Android manifest filters and the actual services.jar DEX."""
    from inspect_apks import FALSE, TRUE, manifest
    from inspect_connected import SERVICES, dex_markers, nested

    markers = {"ro.primer.usb_enrolled_only"}
    if host_management:
        markers.update({"primer-hosts", "primerHosts", "builtin ", "enrolled ", "added ", "revoked "})
    with nested(archive, SERVICES) as services:
        if dex_markers(services, markers) != markers:
            raise ValueError("missing compiled enrollment policy")
    homes = []
    shell = []
    layouts = []
    count = 0
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "package.apk"
        for item in archive.infolist():
            if not item.filename.endswith(".apk"):
                continue
            if item.file_size > 256 << 20:
                raise ValueError("oversize APK")
            path.write_bytes(archive.read(item))
            root = manifest(path)
            package = root.get("package")
            count += 1
            if package == "com.android.launcher3":
                if (not launcher or item.filename != "SYSTEM_EXT/priv-app/Launcher3QuickStep/Launcher3QuickStep.apk"
                        or root.find("application").get("android:debuggable") not in (None, FALSE)):
                    raise ValueError("unexpected Launcher3 package or debug flag")
                app = root.find("application")
                services = [e for e in app.findall("service") if
                            e.get("android:name") == "com.android.quickstep.TouchInteractionService"]
                if (len(services) != 1 or services[0].get("android:permission") !=
                        "android.permission.STATUS_BAR_SERVICE" or not any(
                            e.get("android:name") == "com.android.quickstep.RecentsActivity"
                            for e in app.findall("activity"))):
                    raise ValueError("missing or unexpected Quickstep integration")
            if package == "com.rabbit.r1.overlay.launcher":
                overlay = root.find("overlay")
                if (overlay is None or overlay.get("android:targetPackage") != "com.android.launcher3"
                        or overlay.get("android:isStatic") != TRUE):
                    raise ValueError("unexpected LauncherR1 overlay")
                layouts.append(item.filename)
            if package == "com.android.settings":
                raise ValueError("Settings package present")
            if package == "com.android.shell":
                shell.append(item.filename)
            for activity in root.findall("./application/*"):
                if activity.tag not in ("activity", "activity-alias"):
                    continue
                if package == "com.android.shell" and activity.get("android:exported") != FALSE:
                    raise ValueError("unexpected exported Shell activity")
                if activity.get("android:enabled") == FALSE:
                    continue
                filters = {entry.get("android:name") for entry in activity.findall("intent-filter/*")}
                if filters & {"android.settings.APPLICATION_DEVELOPMENT_SETTINGS",
                              "android.settings.SETTINGS"}:
                    raise ValueError("Settings entry point present")
                for intent in activity.findall("intent-filter"):
                    categories = {e.get("android:name") for e in intent.findall("category")}
                    if "android.intent.category.HOME" not in categories:
                        continue
                    if (activity.get("android:exported") != TRUE
                            or "android.intent.category.DEFAULT" not in categories
                            or "android.intent.action.MAIN" not in
                            {e.get("android:name") for e in intent.findall("action")}):
                        raise ValueError("invalid HOME activity")
                    homes.append((package, activity.get("android:name"), intent.get("android:priority", "0")))
    check_homes(homes, launcher)
    if layouts != (["VENDOR/overlay/LauncherR1.apk"] if launcher else []):
        raise ValueError("missing or unexpected LauncherR1 layout")
    if shell != ["SYSTEM/priv-app/Shell/Shell.apk"]:
        raise ValueError("wrong Shell package")
    print(f"PASS {count} APK manifests, Primer HOME and enrollment policy DEX marker")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--pub", type=Path, action="append", required=True)
    parser.add_argument("--host-management", action="store_true",
                        help="Also require the post-install trusted host commands")
    parser.add_argument("--launcher", action="store_true", help="Require lower-priority Haretic Quickstep for slide exit")
    args = parser.parse_args()
    try:
        expected = set()
        for path in args.pub:
            if path.suffix != ".pub":
                raise ValueError
            with path.open("rb") as stream:
                data = stream.read(LIMIT + 1)
            if len(data) > LIMIT:
                raise ValueError
            public = keys(data)
            if len(public) != 1 or expected & public:
                raise ValueError
            expected.update(public)
        with zipfile.ZipFile(args.archive) as archive:
            errors = audit(archive, expected)
            if not errors:
                inspect_runtime_payloads(archive, args.host_management, args.launcher)
    except (OSError, ValueError, RuntimeError, KeyError, zipfile.BadZipFile,
            subprocess.SubprocessError) as exc:
        errors = [str(exc) or "invalid or unreadable archive or public key"]
    if errors:
        print("FAIL USB audit", *errors, sep="\n", file=sys.stderr)
        return 1
    print("PASS offline USB profile and exact public key allowlist")
    return 0


if __name__ == "__main__":
    sys.exit(main())
