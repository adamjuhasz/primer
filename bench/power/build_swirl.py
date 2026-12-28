"""Prepare a one-off connectedLab battery benchmark. No device operations."""
from pathlib import Path
import argparse
import hashlib
import shutil
import struct
import subprocess
from zipfile import ZipFile


BENCH = Path(__file__).resolve().parent
ROOT = BENCH.parents[1]
PACKAGE = Path("java/org/primer/book")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("start", type=Path)
    parser.add_argument("end", type=Path)
    parser.add_argument("output", type=Path, help="New folder under .local, never an existing checkout")
    args = parser.parse_args()
    output = args.output.resolve()
    if (ROOT / ".local").resolve() not in output.parents or output.exists():
        parser.error("choose a fresh folder under .local")
    # Only local, trusted, nonpersonal fixture pictures.
    pages = [p.read_bytes() for p in (args.start, args.end)]
    for data in pages:
        if (len(data) > 2_000_000 or data[:16] != b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR"
                or data[16:24] != struct.pack(">II", 480, 640)):
            parser.error("expected a 480 by 640 PNG up to 2 MB")
    if pages[0] == pages[1]:
        parser.error("choose two different illustrations")
    output.mkdir(mode=0o700, parents=True)
    android = output / "android"
    shutil.copytree(ROOT / "android", android,
                    ignore=shutil.ignore_patterns("build", ".gradle", ".kotlin", "local.properties"))
    for name in ("Primer-Boot.png", "Primer-Icon.png", "contracts/TEST.der", "fixtures/packs/demo.primer"):
        (output / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, output / name)

    # Apply only to this disposable copy. Never add the overlay to an app source set in the repo.
    subprocess.run(["patch", "-p1", "-F", "0", "-f", "-i", str(BENCH / "connectedLab.diff")],
                   cwd=output, check=True)
    src = android / "app/src"
    lab = src / "connectedLab"
    shutil.copyfile(BENCH / "SwirlTrial.kt", lab / PACKAGE / "SwirlTrial.kt")
    shutil.copyfile(src / "androidTest" / PACKAGE / "LegacyPixelCloud.kt", lab / PACKAGE / "LegacyPixelCloud.kt")
    (lab / "assets").mkdir(exist_ok=True)
    for file, data in zip(("start.png", "end.png"), pages):
        (lab / "assets" / file).write_bytes(data)
    subprocess.run([str(ROOT / "android/gradlew"), "--offline", "-p", str(android),
                    ":app:assembleConnectedLab"], cwd=ROOT, check=True)
    path = Path("app/build/outputs/apk/connectedLab/app-connectedLab.apk")
    apk = android / path
    with ZipFile(ROOT / "android" / path) as normal, ZipFile(apk) as trial:
        if (set(trial.namelist()) != set(normal.namelist()) | {"assets/start.png", "assets/end.png"}
                or any(trial.read(n) != normal.read(n) for n in normal.namelist() if n != "classes.dex")):
            raise ValueError("unexpected package differences, verify source version and regular lab APK")
    print(apk, hashlib.sha256(apk.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
