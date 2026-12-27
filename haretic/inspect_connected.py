"""Inspect a connected engineering build locally. Never a release or flash approval."""
import argparse
import hashlib
import io
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import zipfile

from audit_image import PRIMER, PROPS, TOOLS, metadata, properties, require

SERVICES = "SYSTEM/framework/services.jar"
SDK = Path(__file__).resolve().parents[1] / ".local/sdk/build-tools/35.0.0"
OVERLAYS = {
    "FrameworksResR1": {
        "bool/config_defaultEmergencyGestureEnabled": 0,
        "bool/config_r1SideButtonInput": 0,
        "bool/config_showNavigationBar": 0,
        "integer/config_shortPressOnPowerBehavior": 0,
        "integer/config_doublePressOnPowerBehavior": 0,
        "integer/config_triplePressOnPowerBehavior": 0,
        "integer/config_longPressOnPowerBehavior": 1,
    },
    "SystemUIR1": {
        "bool/config_restrictPowerMenuActions": 0xffffffff,
        "bool/config_powerMenuPinnedApps": 0,
        "bool/config_powerMenuWheelNavigation": 0,
        "bool/config_wheelTaskbar": 0,
    },
}


def checked(archive, limit):
    names = archive.namelist()
    require(len(names) == len(set(names)), "duplicate ZIP entries")
    require(sum(i.file_size for i in archive.infolist()) <= limit, "oversized archive")
    for name in names:
        require(not set(name.rstrip("/").split("/")) & {"", ".", ".."}
                and "\\" not in name and name.isprintable(), "invalid ZIP path")
    require(archive.testzip() is None, "ZIP CRC failure")


def nested(archive, path):
    require(0 < archive.getinfo(path).file_size <= 128 << 20, "invalid nested size")
    return zipfile.ZipFile(io.BytesIO(archive.read(path)))


def dex_markers(archive, markers):
    dex = [name for name in archive.namelist() if re.fullmatch(r"classes\d*\.dex", name)]
    require("classes.dex" in dex, "missing classes.dex")
    found = set()
    for name in dex:
        data = archive.read(name)
        require(data.startswith(b"dex\n"), "invalid DEX header")
        found.update(marker for marker in markers if marker.encode() in data)
    return found


def check_overlays(archive, tools, missing):
    with tempfile.TemporaryDirectory() as folder:
        for name, values in OVERLAYS.items():
            member = "VENDOR/overlay/" + name + ".apk"
            path = Path(folder) / (name + ".apk")
            path.write_bytes(metadata(archive, member))
            resources = subprocess.check_output(
                [tools / "aapt", "dump", "--values", "resources", path], text=True, timeout=60)
            for field, expected in values.items():
                kind = "0x12" if field.startswith("bool/") else "0x10"
                matches = re.findall(r":" + re.escape(field) + r": t=(0x\w+) d=(0x\w+)", resources)
                if matches != [(kind, f"0x{expected:08x}")]:
                    missing.add(name + " " + field)


def warnings(archive):
    seen = set()
    for name in archive.namelist():
        leaf = name.rsplit("/", 1)[-1].lower()
        if leaf in TOOLS or re.fullmatch(r"com.android.adbd(?:@\d+)?\.c?apex", leaf):
            print("WARNING tool", name)
        if leaf not in {"build.prop", "prop.default", "default.prop"}:
            continue
        if stat.S_ISLNK(archive.getinfo(name).external_attr >> 16):
            print("WARNING property symlink", name)
            continue
        keys = set()
        for key, value in properties(archive, name):
            if key in keys and key in PROPS:
                print("WARNING duplicate property", name, key)
            keys.add(key)
            if name in {"SYSTEM/build.prop", "SYSTEM/etc/build.prop"}:
                seen.add(key)
            if (key in PROPS and value != PROPS[key]
                    or key.endswith(".build.tags") and value != "release-keys"
                    or key.endswith(".build.type") and value != "user"
                    or key.endswith("usb.config") and "adb" in value.lower()
                    or key.endswith("adb.tcp.port") and value not in {"", "-1"}
                    or key in {"service.adb.root", "persist.sys.root_access"} and value != "0"):
                print("WARNING property", name, key)
    for key in sorted(PROPS.keys() - seen):
        print("WARNING missing system property", key)
    certs = metadata(archive, "META/apkcerts.txt").decode().splitlines()
    primer = [line for line in certs if 'name="PrimerBook.apk"' in line]
    require(len(primer) == 1 and 'certificate="' in primer[0], "missing or ambiguous APK certificate")
    if re.search(r"testkey|debugkey|/security/|\.android/debug", primer[0], re.I):
        print("WARNING PrimerBook development certificate metadata")
    misc = dict(properties(archive, "META/misc_info.txt"))
    if misc.get("avb_enable") != "true":
        print("WARNING AVB not enabled")
    if any(re.search(r"testkey|debugkey|/security/", value, re.I) for value in misc.values()):
        print("WARNING development signing metadata")
    vbmeta = metadata(archive, "IMAGES/vbmeta.img")
    require(len(vbmeta) >= 256 and vbmeta.startswith(b"AVB0"), "invalid vbmeta header")
    if int.from_bytes(vbmeta[120:124], "big") or not int.from_bytes(vbmeta[28:32], "big"):
        print("WARNING vbmeta flags or unsigned header")


def inspect(archive, tools, expected_apk, *, require_power_hold=False):
    checked(archive, 16 << 30)
    print("Target-files ZIP CRC verified")
    warnings(archive)
    require([n for n in archive.namelist() if n.lower().endswith("/primerbook.apk")]
            == [PRIMER], "missing or ambiguous PrimerBook APK")
    with nested(archive, PRIMER) as apk, tempfile.TemporaryDirectory() as directory:
        checked(apk, 256 << 20)
        path = Path(directory) / "PrimerBook.apk"
        path.write_bytes(archive.read(PRIMER))
        print("APK SHA256", hashlib.sha256(path.read_bytes()).hexdigest())
        if expected_apk:
            require(path.read_bytes() == expected_apk.read_bytes(), "APK differs from signed input")

        def run(tool, *args):
            return subprocess.check_output([tools / tool, *args], text=True, timeout=60)

        badging = run("aapt", "dump", "badging", path)
        package = re.search(r"^package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'",
                            badging, re.M)
        require(package, "invalid APK identity")
        print("Package, version code and name", *package.groups())
        permissions = re.findall(r"^uses-permission: name='([^']+)'", badging, re.M)
        print("Permissions", permissions)
        for flag in ("testOnly", "application-debuggable"):
            if flag in badging:
                print("WARNING", flag)
        cert = run("apksigner", "verify", "--print-certs", path)
        fingerprints = re.findall(r"certificate SHA-256 digest: ([a-fA-F0-9]{64})", cert)
        require(len(fingerprints) == 1, "ambiguous signer")
        print("Verified APK signer SHA256", fingerprints[0])
        resources = run("aapt", "dump", "resources", path)
        markers = {"ConnectedApplication", "openrouter.ai/api/v1", ".SIDE_CLICK"}
        missing = markers - dex_markers(apk, markers)
        if "org.primer.book:raw/firefly:" not in resources:
            missing.add("Firefly resource")
        if permissions != ["android.permission.INTERNET"]:
            missing.add("expected INTERNET-only permissions")
        if package.groups() != ("org.primer.book", "1", "0.1.0-dev-connected-os"):
            missing.add("connectedOs identity")
    with nested(archive, SERVICES) as services:
        checked(services, 256 << 20)
        relay = {"ro.primer.side_click", "org.primer.book.SIDE_CLICK", "notifyPrimerSideClick",
                 "PrimerWatchdog", "Primer UI heartbeat timeout", "RebootGuard", "schedulePing"}
        if require_power_hold:
            relay.update({"trackPrimerPowerHold", "mPrimerPowerOff", "mPrimerPowerLock"})
        missing.update("services.jar " + marker for marker in relay - dex_markers(services, relay))
    check_overlays(archive, tools, missing)
    settings = [value for name in archive.namelist() if name.endswith("/build.prop")
                for key, value in properties(archive, name) if key == "ro.primer.side_click"]
    if settings != ["true"]:
        missing.add("unique ro.primer.side_click=true")
    require(not missing, "missing or unexpected " + ", ".join(sorted(missing)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target_files", type=Path)
    parser.add_argument("--tools", type=Path, default=SDK)
    parser.add_argument("--expected-apk", type=Path, help="Exact signed preprocessed input")
    parser.add_argument("--require-power-hold", action="store_true",
                        help="Reject older services.jar builds without the shutdown handler")
    args = parser.parse_args()
    try:
        with zipfile.ZipFile(args.target_files) as archive:
            inspect(archive, args.tools, args.expected_apk, require_power_hold=args.require_power_hold)
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError,
            zipfile.BadZipFile) as error:
        sys.exit(f"FAIL: {error}")
    print("Connected engineering markers present. Warnings remain advisory. "
          "Runtime, image contents, AVB trust and release safety unverified.")


if __name__ == "__main__":
    main()
