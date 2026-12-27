"""Build a disposable virtual book appliance on an Apple Silicon Mac."""
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

OUT = Path(".local/minimal")
KERNEL = Path("/Applications/Docker.app/Contents/Resources/linuxkit/kernel")
PIN = "6747bf2ef8eebe6d5b0c45278b55b8f91524e671597a4553523b8ece6af5d9bb"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(*args, **kwargs):
    subprocess.run(args, check=True, timeout=120, **kwargs)


def verify_iso(image, root):
    """Check ISO9660 entries and exact content before publishing the image."""
    data = image.read_bytes()
    block = 2048

    def offset(pos):
        return struct.unpack_from("<I", data, pos)[0]

    def directory(sector):
        pos = sector * block
        result = {}
        while data[pos]:
            length, name_len = data[pos], data[pos + 32]
            name = data[pos + 33:pos + 33 + name_len]
            if name in result or length < 33 + name_len:
                raise ValueError("invalid directory record")
            result[name] = (offset(pos + 2), offset(pos + 10))
            pos += length
        return result

    files = directory(offset(16 * block + 158))
    links = {b"\0", b"\1"}
    if set(files) != links | {b"READER", b"DEV"} or set(directory(files[b"DEV"][0])) != links:
        raise ValueError("unexpected root filesystem entry")
    files = directory(files[b"READER"][0])
    if set(files) != links | {b"INIT", b"BOOK", b"KEY"}:
        raise ValueError("unexpected reader filesystem entry")
    for name in ("init", "book", "key"):
        sector, size = files[name.upper().encode()]
        if data[sector * block:sector * block + size] != (root / "reader" / name).read_bytes():
            raise ValueError("ISO mismatch " + name)


def build(test):
    if digest(KERNEL) != PIN:
        raise SystemExit("Local VM kernel changed. Review kernel and config before updating pin.")
    print("Virtual kernel SHA-256", PIN, flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, GOOS="linux", GOARCH="arm64", CGO_ENABLED="0",
               GOTOOLCHAIN="local", GOPROXY="off", GOFLAGS="", GOWORK="off")
    run("go", "version")
    run("swiftc", "--version")
    with tempfile.TemporaryDirectory(dir=OUT) as stage:
        work = Path(stage).resolve()
        run("swiftc", "minimal/host/main.swift", "-o", work / "vz")
        run("codesign", "-s", "-", "--entitlements", "minimal/host/virtualization.plist",
            "-f", work / "vz")
        run("swiftc", "minimal/host/Frontend.swift", "minimal/host/Viewer.swift", "-o", work / "viewer")
        root = work / "root"
        (root / "dev").mkdir(parents=True)
        reader = root / "reader"
        reader.mkdir()
        shutil.copyfile("contracts/TEST.der", reader / "key")
        shutil.copyfile("fixtures/packs/demo.primer", reader / "book")

        def iso(name):
            image = work / (name + ".iso")
            run("hdiutil", "makehybrid", "-o", image, "-iso", root)
            verify_iso(image, root)
            print(name, "init", digest(reader / "init"), "ISO", digest(image), flush=True)
            image.replace(OUT / image.name)

        def compile_guest(tags):
            run("go", "build", "-trimpath", "-buildvcs=false", "-tags=" + tags,
                "-o", reader / "init", "./guest", cwd="minimal", env=env)

        compile_guest("")
        iso("root")
        if test:
            shutil.copyfile("contracts/vectors/changed.primer", reader / "book")
            iso("corrupt")
            shutil.copyfile("fixtures/packs/demo.primer", reader / "book")
            compile_guest("fault")
            iso("fault")
        for exe in ["vz", "viewer"]:
            (work / exe).replace(OUT / exe)


if __name__ == "__main__":
    build(sys.argv[1:] == ["--test"])
