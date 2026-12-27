"""Create a locally signed macOS app from the existing minimal VM build."""
import plistlib
import shutil
import subprocess
import tempfile
from pathlib import Path


def package(build: Path) -> Path:
    sources = [build / name for name in ("viewer", "vz", "root.iso")]
    for source in sources:
        if not source.is_file() or source.is_symlink():
            raise SystemExit(f"Expected a regular build artifact at {source}")

    folder = Path(tempfile.mkdtemp(prefix="package-", dir=build))
    app = folder / "PrimerOS VM.app"
    contents = app / "Contents"
    viewer = contents / "MacOS/viewer"
    helper = contents / "Helpers/vz"
    image = contents / "Resources/.local/minimal/root.iso"
    for source, target in zip(sources, (viewer, helper, image)):
        target.parent.mkdir(parents=True)
        shutil.copyfile(source, target)
        target.chmod(0o444 if target == image else 0o755)

    info = {
        "CFBundleIdentifier": "local.primeros.vm",
        "CFBundleName": "PrimerOS VM",
        "CFBundleExecutable": viewer.name,
        "CFBundlePackageType": "APPL",
        "CFBundleVersion": "1",
        "CFBundleShortVersionString": "0.1",
        "NSPrincipalClass": "NSApplication",
    }
    (contents / "Info.plist").write_bytes(plistlib.dumps(info))
    entitlement = Path(__file__).with_name("host") / "virtualization.plist"
    sign = ["/usr/bin/codesign", "--force", "--sign", "-", "--timestamp=none"]
    subprocess.run([*sign, "--entitlements", entitlement, helper], check=True)
    subprocess.run([*sign, app], check=True)
    subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", app], check=True)
    return app


if __name__ == "__main__":
    print(package(Path(".local/minimal").resolve()))
