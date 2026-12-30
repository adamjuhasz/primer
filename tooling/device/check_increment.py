"""HOST only. Compare a reviewed Primer update to the pinned bvN nightly.

Requires the checked local nightly, pinned installer sources and AOSP avbtool.
Never loads a hardware driver. The development AVB test key is public.
"""
import argparse
from collections import Counter
from contextlib import nullcontext
import hashlib
import re
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from check_clean_install import (LOCAL, RELEASE, SUPER_SIZE, SimulatedStorage, check_primer_verity,
                                 digest, extents, pinned_installer, require, sha, simulate)
from haretic.increments.base import (ARTWORK, HOLD_SYSTEM, KEY_SYSTEM, LINK_SYSTEM, PRIOR_SYSTEMS,
                                    VERSION, VERSIONS, VOICE_SYSTEM)

STOCK_SHA = "4b45e42a83d2e534eff1d27bb004bf392ef88c1e56768c0f7f6189c57e86b545"
AVB = LOCAL / "increments/host/android/external/avb"
PREFIX = 405504
RESTORED = "haretic-20261228-0900-restored"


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


def reviewed(stage, system_sha256):
    require(stage in VERSIONS)
    if stage == 1:
        require(system_sha256 is None)
        return {}
    require(re.fullmatch("[0-9a-f]{64}", system_sha256 or ""))
    result = {"system": system_sha256}
    if stage >= 4:
        require(system_sha256 not in PRIOR_SYSTEMS)
    if stage >= 5:
        require(system_sha256 not in (VOICE_SYSTEM, KEY_SYSTEM))
    if stage >= 6:
        require(system_sha256 != LINK_SYSTEM)
    if stage >= 7:
        require(system_sha256 != HOLD_SYSTEM)
    if stage >= 3:
        result["product"] = ARTWORK
    return result


def expected_descriptor(tag, body, old_version, version=VERSION):
    if tag == 1:
        # Packed AvbHashtreeDescriptor body: clear only roots, offset and size.
        return body[:36] + bytes(20) + body[56:]
    if tag == 0 and body[16:].startswith(b"com.haretic.version\0"):
        require(old_version.encode() in body)
        value = struct.pack(">QQ", 19, len(version)) + b"com.haretic.version\0" + version.encode() + b"\0"
        require(len(value) <= len(body))
        return value.ljust(len(body), b"\0")
    return body


def adjusted_tree(tag, body, changed):
    """Only size, tree placement, salt and root may vary on rebuilt EROFS.

    inspect_super pins the reviewed payload and avbtool verifies the resulting
    tree and signature. All other descriptor fields must match the baseline.
    """
    if tag != 1 or not changed:
        return body
    length, salt, root = struct.unpack_from(">III", body, 88)
    begin = 164 + length
    require(0 < length <= 10 and salt == 32 and root == 20 and begin + salt + root <= len(body))
    if body[164:begin].decode("ascii") not in changed:
        return body
    size, offset, tree = struct.unpack_from(">QQQ", body, 4)
    require(size == offset and size > 0 and tree > 0 and size % 4096 == tree % 4096 == 0)
    require(any(body[begin:begin + salt]) and any(body[begin + salt:begin + salt + root]))
    return body[:4] + bytes(24) + body[28:begin] + bytes(salt + root) + body[begin + salt + root:]


def compare_vbmeta(api, stock, candidate, stage=1, system_sha256=None):
    changed = reviewed(stage, system_sha256)
    version = VERSIONS[stage]
    old, new = stock.read("vbmeta"), candidate.read("vbmeta")
    expected = Counter((tag, adjusted_tree(tag, expected_descriptor(tag, body, stock.version, version), changed))
                       for tag, body in descriptors(old))
    require(Counter((tag, adjusted_tree(tag, body, changed)) for tag, body in descriptors(new)) == expected)
    require(new[112:128] == bytes(16) and new[4032:5064] == old[4032:5064])
    props, hashes = api.flow.avb_parse(new)
    require(props["com.haretic.version"] == candidate.version == version)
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


def compare_operations(api, stock, pkg, stage=1):
    for mode in ("update", "clean"):
        a, b = [update(api, stock, target) if mode == "update" else simulate(api, target)
                for target in (stock, pkg)]
        require(a.order == b.order and a.counts == b.counts)
        if stage >= 4 and mode == "update":
            previous = RESTORED if stage == 4 else VERSIONS[stage - 1]
            upgraded = update(api, SimpleNamespace(version=previous), pkg)
            require(upgraded.order == b.order and upgraded.counts == b.counts)
            print("PASS HOST simulated update from", previous, "to", pkg.version)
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


def compare_filesystems(reference, actual, changed):
    require(reference[0] == actual[0] and reference[1].keys() == actual[1].keys())
    require(changed.keys() <= actual[1].keys())
    for name, summary in actual[1].items():
        if name in changed:
            require(summary[1] == changed[name] and summary[1] != reference[1][name][1])
            require(summary[2] != reference[1][name][2])
        else:
            require(summary == reference[1][name])


def validate(archive, expected, stage=1, system_sha256=None):
    changed = reviewed(stage, system_sha256)
    version = VERSIONS[stage]
    require(archive.is_file() and archive.name == version + "-r1_bvN.tar.xz")
    require(0 < archive.stat().st_size <= 3 << 30 and sha(archive) == expected)
    api = pinned_installer()
    stock = checked_stock(api)
    with TemporaryDirectory() as tmp:
        candidate = api.package.Package(str(archive), unpack_root=tmp)
        require(candidate.version == version and 0 < candidate.size("super") <= 3 << 30)
        require(set(candidate.manifest["images"]) == set(stock.manifest["images"]))
        for flag in ("root", "aosp", "gapps"):
            require(candidate.manifest[flag] is False)
        for key in ("boot", "logo", "lk", "dtbo"):
            require(candidate.manifest["images"][key] == stock.manifest["images"][key])
        require(candidate.verify(progress=lambda done, total: require(done <= total)))
        compare_vbmeta(api, stock, candidate, stage, system_sha256)
        if stage > 1:
            require(not api.flow.update_problems(dict(version=VERSIONS[stage - 1], aosp=False,
                                                       gapps=False, root=False), candidate))
        folder = Path(candidate.folder)
        reference = inspect_super(api, stock)
        actual = inspect_super(api, candidate, folder)
        compare_filesystems(reference, actual, changed)
        for name, (size, payload, tree) in actual[1].items():
            print("PASS HOST", name, size, "payload SHA256", payload, "tree SHA256", tree)
        verify_images(folder)
        compare_operations(api, stock, candidate, stage)
    require(sha(archive) == expected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--stage", type=int, choices=VERSIONS, default=1)
    parser.add_argument("--system-sha256")
    args = parser.parse_args()
    validate(args.archive, args.sha256, args.stage, args.system_sha256)
