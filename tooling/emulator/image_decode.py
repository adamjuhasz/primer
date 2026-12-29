"""Stage pinned synthetic artwork or run the opt-in APK on the disposable speech AVD."""
import argparse
import hashlib
import os
from pathlib import Path
from zipfile import ZipFile

from guard import Device, ROOT

BUILD = ROOT / "android/illustrations/build"
ASSETS = BUILD / "image-decode-assets"
APK = BUILD / "outputs/apk/androidTest/debug/illustrations-debug-androidTest.apk"
SERIAL = "emulator-5618"
INPUTS = {
    "klein": ("Klein-2K", "4890a4efd653543b0c4abab0f1dea7b96860ce0aaa3d26e7632b121e008b9601",
              "klein-2k", "dcc6f068fa1792eb7477a674ef696cb8029c66975a3118d9853e791fed1a0217"),
    "muse": ("Muse-2-2K", "9e1e9912913c1fa7ed25d610e04a071068ec3f6303038382f8b5b302577eae58",
             "muse", "245e317c97ecd77bb4c027c7418ed836e0ef7f6474bc0b6106f72792a9ac589b"),
    "flux": ("FLUX-3.1-2K", "bc51613fa5195e350d7926ffb3a54b24f1ee218aed1893f88ab6575cb5743f88",
             "flux-31", "af76045e4a61f20d994de503192b909f986984dee7644f25e610ea689c07c477"),
    "minimax": ("MiniMax-H3-Fast-2K", "96ec3a18c0e24dc8e1d89be1b36c3d9c7c53bb63f31afc6645e42ead75e0a237",
                "minimax", "921ee85e6404230933e66dd7bd3d166cb4fb24a6ea56db79c62ffde7834ebd04"),
    "seedream": ("Seedream-5-Flash-2K", "373e44badb31fd146307ee37b9e7fc885c78594d066dbb6616125e87e093f8cc",
                 "seedream", "5dde28f71005ebb99684a57bbaae14b8279e2ef6e9ea33bdfe417e9e5833bbde"),
    "riverflow": ("Riverflow-2.7-Pro-2K", "354d52d25494b704e5851af43fb74e77bb1947e91455b2c0b3d39249b72cae33",
                  "riverflow", "b2edb4495c08878b61726ad9eace42b2b51caab4d96fcb3b3a77e9d6704078d4"),
}


def inputs():
    for name, (full, full_hash, sheet, sheet_hash) in INPUTS.items():
        yield f"{name}-page.jpg", ROOT / "bench/results/detail-eval" / f"{full}.jpg", full_hash
        yield f"{name}-sheet.jpg", ROOT / "bench/results/batch-highres" / f"{sheet}.image", sheet_hash


def validate(data, digest):
    if len(data) > 8 * 1024 * 1024 or hashlib.sha256(data).hexdigest() != digest:
        raise RuntimeError("Unexpected synthetic fixture")


def stage():
    files = {}
    for name, source, digest in inputs():
        if source.resolve(strict=True) != source or source.stat().st_size > 8 * 1024 * 1024:
            raise RuntimeError("Unexpected fixture path or size")
        data = source.read_bytes()
        validate(data, digest)
        files[name] = data
    ASSETS.mkdir(parents=True, exist_ok=True)
    if ASSETS.resolve() != ASSETS or any(p.name not in files or p.is_symlink() for p in ASSETS.iterdir()):
        raise RuntimeError("Unexpected staging directory")
    for name, data in files.items():
        (ASSETS / name).write_bytes(data)
    print(f"Staged {len(files)} pinned JPEGs for androidTest only")


def verify_apk():
    with ZipFile(APK) as archive:
        expected = {"assets/" + name: digest for name, _, digest in inputs()}
        assets = [item for item in archive.infolist() if item.filename.startswith("assets/")]
        if len(assets) != len(expected) or {item.filename for item in assets} != expected.keys():
            raise RuntimeError("Unexpected APK assets")
        for item in assets:
            if item.file_size > 8 * 1024 * 1024:
                raise RuntimeError("Oversized APK asset")
            validate(archive.read(item), expected[item.filename])
    print("Verified all pinned APK assets")


def run():
    if os.getenv("SERIAL") != SERIAL:
        raise SystemExit("Set SERIAL=emulator-5618")
    verify_apk()
    device = Device(SERIAL)
    install = device.run("install", "--no-incremental", "-r", "-t", str(APK), timeout=90).splitlines()
    if install not in ([b"Success"], [b"Performing Streamed Install", b"Success"]):
        raise SystemExit("Image benchmark APK installation failed")
    result = device.shell("am", "instrument", "-w", "-e", "class", "org.primer.illustrations.ImageDecodeTest",
                          "org.primer.illustrations.test/androidx.test.runner.AndroidJUnitRunner", timeout=180)
    print(result)
    if "OK (1 test)" not in result.splitlines() or "IMAGE_BENCH_COMPLETE" not in result:
        raise SystemExit("Image benchmark failed")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("action", choices=["stage", "verify", "run"])
    {"stage": stage, "verify": verify_apk, "run": run}[cli.parse_args().action]()
