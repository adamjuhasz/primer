"""Exercise the demo guest with each shared pack vector in an isolated VM."""
import os
from pathlib import Path
import select
import struct
import subprocess
import tempfile
import time

from build import OUT, verify_iso

PIXELS = 480 * 640
FALLBACK = bytes([215, 231, 240, 255]) * PIXELS


def extract(root):
    """Copy only the demo executable and public key from ISO9660 extents."""
    image = (OUT / "root.iso").read_bytes()
    block = 2048
    pos = struct.unpack_from("<I", image, 16 * block + 158)[0] * block
    while image[pos] and image[pos+33:pos+33+image[pos+32]] != b"READER":
        pos += image[pos]
    if not image[pos]:
        raise ValueError("missing reader directory")
    pos = struct.unpack_from("<I", image, pos+2)[0] * block
    found = set()
    while pos < len(image) and image[pos]:
        length = image[pos]
        record = image[pos:pos + length]
        name = record[33:33 + record[32]]
        if name in (b"INIT", b"KEY"):
            sector, size = struct.unpack_from("<I4xI", record, 2)
            start = sector * block
            if name in found or not 0 < size <= 32 << 20 or start + size > len(image):
                raise ValueError("invalid source extent")
            (root / name.decode().lower()).write_bytes(image[start:start + size])
            found.add(name)
        pos += length
    if found != {b"INIT", b"KEY"} or (root / "key").read_bytes() != Path("contracts/TEST.der").read_bytes():
        raise ValueError("missing init or incorrect TEST key")
    (root / "init").chmod(0o755)


def read_frame(pipe):
    deadline = time.monotonic() + 15
    data = bytearray()
    size = 16 + PIXELS * 4
    while len(data) < size:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([pipe], [], [], remaining)[0]:
            raise TimeoutError("VM boot frame timed out")
        chunk = os.read(pipe.fileno(), size - len(data))
        if not chunk:
            raise EOFError("VM closed before complete frame")
        data.extend(chunk)
    return data


def boot(vector, source, launcher):
    with tempfile.TemporaryDirectory(dir=OUT) as stage:
        work = Path(stage).resolve()
        root = work / "root"
        (root / "dev").mkdir(parents=True)
        reader = root / "reader"
        reader.mkdir()
        for name in ("init", "key"):
            os.link(source / name, reader / name)
        (reader / "book").write_bytes(vector.read_bytes())
        image = work / OUT / "root.iso"
        image.parent.mkdir(parents=True)
        subprocess.run(["hdiutil", "makehybrid", "-o", image, "-iso", root],
                       check=True, timeout=20, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
        verify_iso(image, root)
        with subprocess.Popen([launcher], cwd=work, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE) as vm:
            try:
                data = read_frame(vm.stdout)
                positive = vector.name == "positive.primer"
                expected = (b"PRM1", 0, 0 if positive else 2, 1 if positive else 2, PIXELS * 4)
                header = struct.unpack_from("<4sHHII", data)
                if header != expected:
                    raise ValueError(f"expected {expected}, got {header}")
                frame = data[16:]
                if positive:
                    if frame[3::4] != b"\xff" * PIXELS or frame == frame[:4] * PIXELS:
                        raise ValueError("expected opaque illustrated page")
                elif frame != FALLBACK:
                    raise ValueError("incorrect fallback pixels")
            finally:
                vm.kill()
                vm.wait(timeout=5)


def main():
    vectors = sorted(Path("contracts/vectors").glob("*.primer"))
    if len(vectors) != 46 or not any(v.name == "positive.primer" for v in vectors):
        raise SystemExit("expected 45 negatives and one positive")
    launcher = (OUT / "vz").resolve(strict=True)
    failures = 0
    with tempfile.TemporaryDirectory(dir=OUT) as stage:
        source = Path(stage).resolve()
        extract(source)
        for vector in vectors:
            try:
                boot(vector, source, launcher)
            except (OSError, ValueError, EOFError, subprocess.SubprocessError) as error:
                print("FAIL", vector.name, error, flush=True)
                failures += 1
            else:
                print("PASS", vector.name, flush=True)
    print(f"{len(vectors) - failures}/{len(vectors)} VM boots passed")
    return int(failures != 0)


if __name__ == "__main__":
    raise SystemExit(main())
