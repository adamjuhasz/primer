"""Static target-files inventory gate. No extraction, APK parsing or signature verification."""
import argparse
from pathlib import Path
import re
import shlex
import struct
import sys
import zipfile

from preflight import MODULES as REQUIRED_MODULES

PRIMER = "PRODUCT/app/PrimerBook/PrimerBook.apk"
PARTITIONS = ("SYSTEM", "SYSTEM_EXT", "PRODUCT", "VENDOR")
BLOCKED = re.compile(
    r"launcher|quickstep|trebuchet|browser|chrome|cromite|webdesk|^settings$|"
    r"^r1|^lineageparts|^lineageupdater|^updater$|^camera\d*$|^dialer$|"
    r"^webview$|^opencamera$|^aurorastore$|^droidify$|^htmlviewer$|^latinime$|^quicksearchbox$|magisk|supersu|kernel[su]|diagnostic|"
    r"^bugreport|^shell$|^terminal$|^developer|^adb|^debug|^test|^factory", re.I)
TOOLS = {"su", "sud", "sudo", "adbd", "adb", "adb_keys", "adbkey", "adbkey.pub",
         "debug_ramdisk", "debugfs", "gdbserver", "lldb-server", "tcpdump",
         "r1-expdb", "r1-usbemu-io",
         "strace", "simpleperf", "frida-server", "busybox", "sshd", "dropbear",
         "telnetd", "r1-wheeld", "r1-tunneld", "r1-selftest.sh", "r1-ktweaks.sh",
         "r1-usbemu.sh", "r1-bootperf.sh", "rooted", "userdebug_plat_sepolicy.cil"}
# Names from the pinned kernel build. Exclude its diagnostic modem probe.
MODULES = set("""
pvrsrvkm.ko snd-soc-aw87390.ko snd-soc-aw88395-lib.ko mtk_btif_drv.ko
wmt_drv.ko wmt_chrdev_wifi.ko wlan_drv_gen4m.ko btmtk_wmt.ko gps_drv.ko
mtk-ccci.ko pstore_zone.ko pstore_blk.ko crc8.ko
""".split())
PROPS = {"ro.build.type": "user", "ro.build.tags": "release-keys",
         "ro.debuggable": "0", "ro.secure": "1", "ro.adb.secure": "1"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def metadata(archive, name):
    info = archive.getinfo(name)
    require(0 < info.file_size <= 4 * 1024 * 1024, f"invalid size: {name}")
    return archive.read(info)


def properties(archive, name):
    for line in metadata(archive, name).decode().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            key, sep, value = line.partition("=")
            require(sep and key.strip(), f"invalid property in {name}")
            yield key.strip(), value.strip()


def audit(archive, allowed):
    names = archive.namelist()
    require(len(names) == len(set(names)), "duplicate ZIP entries")
    files = {name for name in names if not name.endswith("/")}
    require(PRIMER in allowed, "PrimerBook missing from policy")
    modules = set()
    apps = set()
    seen = set()
    for name in files:
        parts = name.split("/")
        require(not set(parts) & {"", ".", ".."} and "\\" not in name, "invalid ZIP path")
        leaf = parts[-1].lower()
        require("debug_ramdisk" not in name.lower() and leaf not in TOOLS and not re.search(
            r"magisk|kernelsu|supersu|frida|r1-(?:smoke|selftest|tunnel|usbemu)|"
            r"debug_ramdisk|testkey|adb_keys|^init[.]adb[.]", leaf), f"blocked path: {name}")
        if re.search(r"\.ko(?:\.(?:gz|xz|zst))?$", leaf):
            require(leaf in MODULES and parts[0] in {"VENDOR", "VENDOR_DLKM"}
                    and leaf not in modules and archive.getinfo(name).file_size > 0,
                    f"unexpected kernel module: {name}")
            modules.add(leaf)
        if leaf.endswith((".apk", ".apex", ".capex", ".apk.gz")):
            require(not re.fullmatch(r"com\.android\.(?:adbd|webapp|webview\.bootstrap)(?:@\d+)?\.c?apex", leaf),
                    f"blocked platform module: {name}")
            require(not any(BLOCKED.search(part.split(".")[0]) for part in parts[1:]),
                    f"blocked package: {name}")
            require(archive.getinfo(name).file_size > 0, f"empty package: {name}")
            apps.add(name)
        if leaf in {"build.prop", "default.prop", "prop.default"}:
            for key, value in properties(archive, name):
                if key in {"service.adb.listen_addrs", "persist.adb.tcp.port", "service.adb.tcp.port"}:
                    require(value in {"", "-1"}, f"{name}: ADB listener configured")
                if key in PROPS:
                    require(value == PROPS[key], f"{name}: unsafe {key}")
                    if name in {"SYSTEM/build.prop", "SYSTEM/etc/build.prop"}:
                        seen.add(key)
                if key.endswith(".build.type"):
                    require(value == "user", f"{name}: unsafe build type")
                if key.endswith(".build.tags"):
                    require(value == "release-keys", f"{name}: unsafe build tags")
                require(not re.search(r"test-keys|dev-keys|userdebug|:eng/", value),
                        f"{name}: development build")
                if key in {"persist.sys.usb.config", "sys.usb.config", "ro.boot.usbconfig"}:
                    require("adb" not in value.lower(), f"{name}: ADB enabled")
                if key in {"service.adb.root", "persist.sys.root_access", "ro.allow.mock.location"}:
                    require(value == "0", f"{name}: unsafe {key}")
    require(modules.issuperset(REQUIRED_MODULES),
            f"missing kernel modules: {sorted(set(REQUIRED_MODULES) - modules)}")
    require(apps == allowed, f"package inventory mismatch: {sorted(apps ^ allowed)}")
    require(seen == PROPS.keys(), f"missing system properties: {sorted(PROPS.keys() - seen)}")
    for partition in PARTITIONS:
        require(any(f"{partition}/{path}" in files for path in ("build.prop", "etc/build.prop")),
                f"missing {partition} build properties")
    misc = {}
    for key, value in properties(archive, "META/misc_info.txt"):
        require(key not in misc, f"duplicate metadata: {key}")
        misc[key] = value
        require(not re.search(r"testkey|test-keys|dev-keys|debugkey|userdebug", value, re.I),
                f"development metadata: {key}")
        if key.startswith("avb_") and key.endswith("_args"):
            require(not any(arg.startswith("--flags") for arg in shlex.split(value)),
                    f"explicit AVB flags: {key}")
    require(misc.get("avb_enable") == "true", "AVB not enabled")
    certs = metadata(archive, "META/apkcerts.txt").decode()
    require(not re.search(r"testkey|debugkey|/security/|\.android/debug", certs, re.I),
            "development certificates")
    primer = [line for line in certs.splitlines() if 'name="PrimerBook.apk"' in line]
    require(len(primer) == 1 and re.search(r'certificate="[^"]+"', primer[0]),
            "missing or ambiguous PrimerBook certificate metadata")
    vbmeta = [name for name in files if re.fullmatch(r"IMAGES/vbmeta\w*\.img", name)]
    require("IMAGES/vbmeta.img" in vbmeta, "missing vbmeta image")
    for name in vbmeta:
        data = metadata(archive, name)
        require(len(data) >= 256 and data[:4] == b"AVB0", f"invalid {name}")
        auth, aux, algo = struct.unpack_from(">QQI", data, 12)
        flags = struct.unpack_from(">I", data, 120)[0]
        require(flags == 0 and algo in range(1, 7) and auth and aux
                and 256 + auth + aux <= len(data), f"unsafe {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target_files", type=Path)
    parser.add_argument("--allow-apps", type=Path, required=True,
                        help="Reviewed exact APK/APEX paths, one per line")
    args = parser.parse_args()
    try:
        allowed = {line.strip() for line in args.allow_apps.read_text().splitlines()
                   if line.strip() and not line.lstrip().startswith("#")}
        with zipfile.ZipFile(args.target_files) as archive:
            audit(archive, allowed)
    except (OSError, ValueError, KeyError, RuntimeError, zipfile.BadZipFile) as error:
        sys.exit(f"FAIL: {error}")
    print("PASS: static inventory only. Launcher manifests, embedded payloads, signatures, "
          "runtime policy and flash safety are unverified.")


if __name__ == "__main__":
    main()
