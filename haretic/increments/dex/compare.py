"""Offline HOST services.jar comparison. A scoped change still requires review."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import zipfile

REFERENCE = "61196c18bab505acc9c6110e880c4824796c09286c5e28e0322dfa373e8c9434"
STOCK_FRAMEWORK = "172da30d27147acb765bf7712824e803c73c9ecea0e67aedaf47c72a91819140"
TARGETS = {
    "baseline": (),
    "button": ("policy/PhoneWindowManager",),
    "watchdog": ("wm/ActivityTaskManagerService", "wm/PrimerWatchdog", "wm/RebootGuard"),
}
PREFIX = "Lcom/android/server/"
SDK = Path(os.environ.get("ANDROID_HOME", ".local/sdk"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    require(path.is_file() and 0 < path.stat().st_size <= 128 << 20, f"bad size {path}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def entries(path):
    dex, resources = {}, {}
    with zipfile.ZipFile(path) as archive:
        files = archive.infolist()
        require(len(files) <= 4096 and sum(f.file_size for f in files) <= 128 << 20,
                "oversized JAR contents")
        for f in files:
            name = f.filename
            require(name not in resources and name not in dex, "duplicate JAR member")
            data = archive.read(f)
            dest = resources
            if name.lower().endswith(".dex"):
                require(data[:8] == b"dex\n039\0", f"unexpected DEX format {name}")
                dest = dex
            dest[name] = hashlib.sha256(data).hexdigest()
    require(set(dex) == {"classes.dex", "classes2.dex", "classes3.dex"}, "unexpected DEX set")
    return dex, resources


def run(*command):
    result = subprocess.run(command, capture_output=True, timeout=120)
    require(result.returncode == 0 and not result.stderr,
            f"{command[0]} exit {result.returncode}: {result.stderr[:1024].decode(errors='replace')}")
    return result.stdout.decode().split("\n")


def inventory(path, names):
    records = {}
    for line in run("java", "-Xmx768m", "-cp", SDK / "cmdline-tools/latest/lib/apkanalyzer-classpath.jar",
                    Path(__file__).with_name("Inventory.java"), path, *sorted(names)):
        if not line:
            continue
        key, value = line.split("\t")
        require(key not in records and re.fullmatch("[0-9a-f]{64}", value), f"bad record {key}")
        records[key] = value
    require(all(PREFIX + name + ";" in records for name in
                ("policy/PhoneWindowManager", "wm/ActivityTaskManagerService")), "incomplete services")
    return records


def framework(path):
    resources = {}
    for line in run(SDK / "build-tools/35.0.0/aapt2", "dump", "resources", "--no-values", path):
        if line in ("", "Binary APK", "Package name=android id=01") or line.startswith("  type "):
            continue
        match = re.fullmatch(r"    resource (0x01[\da-f]{6}) (\S+/\S+.*)", line)
        require(match and match[1] not in resources, f"unexpected resource line {line[:120]}")
        resources[match[1]] = match[2]
    require(len(resources) > 10000 and any(" PUBLIC" not in v for v in resources.values()),
            "incomplete framework resource table")
    return resources


def changes(before, after):
    return {k: [before.get(k), after.get(k)] for k in sorted(before.keys() | after.keys())
            if before.get(k) != after.get(k)}


def scope(stage, delta):
    owners = {k.partition("->")[0] for k in delta}
    expected = {PREFIX + name for name in TARGETS[stage]}
    outside = sorted(c for c in owners if not any(c == e + ";" or c.startswith(e + "$")
                                                for e in expected))
    missing = sorted(e + ";" for e in expected if e + ";" not in owners)
    return outside, missing


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("--reference", type=Path, default=Path(".local/increments/reference-services.jar"))
    parser.add_argument("--button", type=Path)
    parser.add_argument("--watchdog", type=Path)
    parser.add_argument("--framework", nargs=2, type=Path, metavar=("STOCK_APK", "BUILD_APK"))
    args = parser.parse_args()
    require(not args.watchdog or args.button, "watchdog needs button predecessor")
    report = {"kind": "HOST", "jars": {}, "comparisons": {}, "blocked": [], "review": []}
    if args.framework:
        stock, build = args.framework
        hashes = [digest(stock), digest(build)]
        require(hashes[0] == STOCK_FRAMEWORK, "wrong archived framework")
        old, new = framework(stock), framework(build)
        require(hashes == [digest(stock), digest(build)], "framework changed during analysis")
        report["framework"] = {"sha256": hashes, "counts": [len(old), len(new)],
                               "changes": changes(old, new)}
        if report["framework"]["changes"]:
            report["blocked"].append("framework ID/name or visibility changed")
    else:
        report["blocked"].append("missing stock/build framework-res.apk pair")
    for stage in ("reference", *TARGETS):
        path = getattr(args, stage)
        if not path:
            continue
        sha = digest(path)
        require(stage != "reference" or sha == REFERENCE, "wrong archived reference")
        dex, resources = entries(path)
        records = inventory(path, dex)
        require(digest(path) == sha, "JAR changed during analysis")
        classes = sum("->" not in k for k in records)
        report["jars"][stage] = {"sha256": sha, "dex": dex, "classes": classes,
                                 "methods": len(records) - classes, "resources": len(resources)}
        if stage != "reference":
            delta = changes(previous, records)
            outside, missing = scope(stage, delta)
            packaged = changes(previous_resources, resources)
            report["comparisons"][stage] = {"changes": delta, "resources": packaged,
                                            "outside": outside, "missing": missing}
            if outside or missing or packaged:
                report["blocked"].append(stage + " unexpected changes or missing targets")
            if dex != previous_dex:
                report["review"].append(stage + " DEX bytes changed")
        previous, previous_resources, previous_dex = records, resources, dex
    report["status"] = "BLOCKED" if report["blocked"] else "REVIEW" if report["review"] else "MATCH"
    print(json.dumps(report, indent=2))
    return int(report["status"] != "MATCH")


if __name__ == "__main__":
    raise SystemExit(main())
