"""HOST only. Compare the first Primer base package to the pinned bvN nightly.

Requires the checked local nightly, pinned installer sources and AOSP avbtool.
Never loads a hardware driver. The development AVB test key is public.
"""
import argparse
from collections import Counter
from contextlib import nullcontext
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

from check_clean_install import (LOCAL, RELEASE, SUPER_SIZE, SimulatedStorage, check_primer_verity,
                                 digest, extents, pinned_installer, require, sha, simulate)

STOCK_SHA = "4b45e42a83d2e534eff1d27bb004bf392ef88c1e56768c0f7f6189c57e86b545"
VERSION = "haretic-20261228-0300-primerbase"
AVB = LOCAL / "increments/host/android/external/avb"
PREFIX = 405504


def descriptors(blob):
    # This specific AVB 1.0 SHA256_RSA4096 profile has a 576-byte auth block.
    require(len(blob) == 65536 and blob[:4] == b"AVB0")
    require(struct.unpack_from(">IIQQI", blob, 4) == (1, 0, 576, 4288, 2))
    require(struct.unpack_from(">10Q", blob, 32) ==
            (0, 32, 32, 512, 3200, 1032, 4232, 0, 0, 3200))
    require(not any(blob[5120:]))
    at = 832
    while at < 4032:
        tag, length = struct.unpack_from(">QQ", blob, at)
        at += 16
        require(length % 8 == 0 and at + length <= 4032)
        yield tag, blob[at:at + length]
        at += length


def expected_descriptor(tag, body, old_version):
    if tag == 1:
        # Packed AvbHashtreeDescriptor body: clear only roots, offset and size.
        return body[:36] + bytes(20) + body[56:]
    if tag == 0 and body[16:].startswith(b"com.haretic.version\0"):
        require(old_version.encode() in body)
        value = struct.pack(">QQ", 19, len(VERSION)) + b"com.haretic.version\0" + VERSION.encode() + b"\0"
        return value.ljust(len(body), b"\0")
    return body


def compare_vbmeta(api, stock, candidate):
    old, new = stock.read("vbmeta"), candidate.read("vbmeta")
    expected = Counter((tag, expected_descriptor(tag, body, stock.version))
                       for tag, body in descriptors(old))
    require(Counter(descriptors(new)) == expected)
    require(new[112:128] == bytes(16) and new[4032:5064] == old[4032:5064])
    props, hashes = api.flow.avb_parse(new)
    require(props["com.haretic.version"] == candidate.version == VERSION)
    require(props["com.haretic.style"] == "haretic" and props["com.haretic.gapps"] == "false")
    for name in ("boot", "dtbo"):
        length, algorithm, salt, expected_hash = hashes[name]
        require(algorithm == "sha256" and 0 < length <= candidate.size(name))
        require(digest(salt + candidate.read(name)[:length]) == expected_hash)
    check_primer_verity(candidate.read("boot"), new)


def ranges(blob):
    result = {}
    for tag, body in descriptors(blob):
        if tag == 1:
            size, offset, tree = struct.unpack_from(">QQQ", body, 4)
            length, = struct.unpack_from(">I", body, 88)
            name = body[164:164 + length].decode("ascii")
            require(name not in result and size == offset and tree > 0)
            result[name] = (size, tree)
    return result


def blocks(runs, start, end):
    """A skipped zero block would retain unverified old bytes on disk."""
    while start < end:
        offset, data = next(runs, (None, None))
        require(offset == start and 0 < len(data) <= end - start)
        yield data
        start += len(data)


def inspect_super(api, pkg, output=None):
    lengths = ranges(pkg.read("vbmeta"))
    summaries = {}
    with pkg.open("super") as stream:
        block, total, count, stride = api.sparse.header(stream)
        require((block, total, stride) == (4096, SUPER_SIZE, 12) and 0 < count <= SUPER_SIZE // block)
        stream.seek(0)
        runs = api.sparse.runs(stream)
        prefix = b"".join(blocks(runs, 0, PREFIX))
        for name, start, end in extents(prefix):
            size, tree = lengths[name]
            require(size + tree <= end - start)
            payload_hash, tree_hash = hashlib.sha256(), hashlib.sha256()
            pos = 0
            with (output / (name + ".img")).open("xb") if output else nullcontext() as dest:
                for data in blocks(runs, start, end):
                    if dest:
                        dest.write(data)
                    chunk = memoryview(data)
                    payload_hash.update(chunk[:max(0, size - pos)])
                    tree_hash.update(chunk[max(0, size - pos):max(0, size + tree - pos)])
                    pos += len(data)
            summaries[name] = (size, payload_hash.hexdigest(), tree_hash.hexdigest())
        require(next(runs, None) is None and not stream.read(1))
    return prefix, summaries


def verify_images(folder):
    tool = AVB / "avbtool.py"
    key = AVB / "test/data/testkey_rsa4096.pem"
    require(sha(tool) == "aa080bb3dd613cbbcaea410a8cff62225811fc79a4af05613a63ec3acec7ab92")
    require(sha(key) == "6a224754880a57ab9cbd308267cd157d94cf05a1c8cb851aec4090e045d24121")
    subprocess.run([sys.executable, "-I", tool, "verify_image", "--image", folder / "vbmeta.img",
                    "--key", key], check=True, timeout=300)


def update(api, stock, pkg):
    installed = dict(version=stock.version, aosp=False, gapps=False, root=False)
    require(not api.flow.update_problems(installed, pkg))
    parts = dict(api.flow.PLACE, userdata=(api.r1.USERDATA_START, 64 << 20))
    sim = SimulatedStorage(parts, api.r1)
    session = api.flow.Session(sim, api.flow.Reporter())
    session.info = api.flow.Info(identity={"user_size": 125000000000}, parts=parts, slot="a",
                                 lock="unlocked", lk={"a": "haretic", "b": "haretic"}, installed=installed)
    session.install(pkg, "update")
    require(session.done == session.total and sim.pending is None)
    require(not {"userdata", "metadata", "md_udc"}.intersection(sim.counts))
    require({"super", "vbmeta_a", "boot_a", "lk_a", "lk_b"} <= sim.counts.keys())
    return sim


def compare_operations(api, stock, pkg):
    for mode in ("update", "clean"):
        a, b = [update(api, stock, target) if mode == "update" else simulate(api, target)
                for target in (stock, pkg)]
        require(a.order == b.order and a.counts == b.counts)
        print("PASS HOST simulated", mode, "same order and byte counts", b.order)
    print("Simulation only. Update skips userdata and metadata. Clean erases them. Both write both LK copies.")


def checked_stock(api):
    require(sha(RELEASE) == STOCK_SHA)
    stock = api.package.Package(str(RELEASE))
    require(stock.checked())
    for key, _, _ in api.package.IMAGES:
        with stock.open(key) as stream:
            require(hashlib.file_digest(stream, "sha256").hexdigest() == stock.manifest["images"][key]["sha256"])
    return stock


def validate(archive, expected):
    require(archive.is_file() and archive.name == VERSION + "-r1_bvN.tar.xz")
    require(0 < archive.stat().st_size <= 3 << 30 and sha(archive) == expected)
    api = pinned_installer()
    stock = checked_stock(api)
    with TemporaryDirectory() as tmp:
        candidate = api.package.Package(str(archive), unpack_root=tmp)
        require(candidate.version == VERSION and 0 < candidate.size("super") <= 3 << 30)
        require(set(candidate.manifest["images"]) == set(stock.manifest["images"]))
        for flag in ("root", "aosp", "gapps"):
            require(candidate.manifest[flag] is False)
        for key in ("boot", "logo", "lk", "dtbo"):
            require(candidate.manifest["images"][key] == stock.manifest["images"][key])
        require(candidate.verify(progress=lambda done, total: require(done <= total)))
        compare_vbmeta(api, stock, candidate)
        folder = Path(candidate.folder)
        reference = inspect_super(api, stock)
        require(inspect_super(api, candidate, folder) == reference)
        for name, (size, payload, tree) in reference[1].items():
            print("PASS HOST", name, size, "payload SHA256", payload, "tree SHA256", tree)
        verify_images(folder)
        compare_operations(api, stock, candidate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    validate(args.archive, args.sha256)
