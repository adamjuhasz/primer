"""Offline validation for the private PrimerOS 194123 development installer.

Check actual installer input against the target files. Reject sparse holes in
any authenticated logical image, even if those bytes are supposed to be zero.
No hardware interface is loaded. A conventional install would still touch LK.
"""
import hashlib
import struct
from zipfile import ZipFile

from rehearse_recovery import LOCAL, RELEASE, TARGET, SimulatedStorage, pinned_installer, require, sha

STAGED = LOCAL / "do/staging/primeros-20261227-194123-dev-clean-only.tar.xz"
TARGET_SHA = "0126971432937981e8c35e3509c58e62d05315c1d2d2e2b0ba25ed4c34514149"
SUPER_SHA = "e8cf0551b625ac6e57d11586bdac5ec5834c60523e4d8902fbdd74d2fefc35fe"
SUPER_SIZE = 8792064000
PARTS = ("system", "system_ext", "product", "vendor")


def digest(data):
    return hashlib.sha256(data).digest()


def verify_checksum(data, start):
    require(len(data) >= start + 32)
    require(digest(data[:start] + bytes(32) + data[start + 32:]) == data[start:start + 32])


def extents(prefix):
    """Validate the geometry and liblp v10.0 tables in this specific A/B image."""
    geometry = prefix[4096:8192]
    require(geometry == prefix[8192:12288])
    require(struct.unpack_from("<II", geometry) == (0x616C4467, 52))
    verify_checksum(geometry[:52], 8)
    require(struct.unpack_from("<III", geometry, 40) == (65536, 3, 4096))
    copies = [prefix[12288 + i * 65536:12288 + (i + 1) * 65536] for i in range(6)]
    require(len(set(copies)) == 1 and len(copies[0]) == 65536)
    header, data = copies[0][:128], copies[0][128:]
    require(struct.unpack_from("<IHHI", header) == (0x414C5030, 10, 0, 128))
    verify_checksum(header, 12)
    require(struct.unpack_from("<I", header, 44)[0] == 720)
    require(digest(data[:720]) == header[48:80])
    require(struct.unpack_from("<12I", header, 80) ==
            (0, 8, 52, 416, 4, 24, 512, 3, 48, 656, 1, 64))
    require(struct.unpack_from("<QIIQ36sI", data, 656) ==
            (2048, 1048576, 0, SUPER_SIZE, b"super".ljust(36, b"\0"), 0))
    for index, slot in enumerate(("a", "b"), 1):
        name, flags, limit = struct.unpack_from("<36sIQ", data, 512 + index * 48)
        require(name.rstrip(b"\0").decode() == "r1_dynamic_partitions_" + slot)
        require(flags == 0 and limit == 1 << 32)
    result = []
    previous = 1048576
    for i, name in enumerate(PARTS):
        for j, slot in enumerate(("a", "b")):
            part, flags, first, count, group = struct.unpack_from("<36s4I", data, (2 * i + j) * 52)
            require(part.rstrip(b"\0").decode() == name + "_" + slot)
            require((flags, first, count, group) == (1, i + j, 1 - j, 1 + j))
        sectors, kind, start, source = struct.unpack_from("<QIQI", data, 416 + 24 * i)
        lo, hi = start * 512, (start + sectors) * 512
        require(kind == source == 0 and previous <= lo < hi <= SUPER_SIZE)
        require(lo % 1048576 == 0)
        result.append((name, lo, hi))
        previous = hi
    require(sum(hi - lo for _, lo, hi in result) <= 1 << 32)
    return result


def verify_super(api, pkg, target):
    with pkg.open("super") as stream:
        require(api.sparse.header(stream)[:2] == (4096, SUPER_SIZE))
        stream.seek(0)
        runs = api.sparse.runs(stream)
        prefix = bytearray()
        while len(prefix) < 405504:
            offset, data = next(runs)
            require(offset == len(prefix))
            prefix.extend(data)
        require(len(prefix) == 405504)
        for name, start, end in extents(bytes(prefix)):
            pos = start
            with target.open("IMAGES/" + name + ".img") as source:
                while pos < end:
                    offset, data = next(runs)
                    require(offset == pos and 0 < len(data) <= end - pos)
                    require(source.read(len(data)) == data)
                    pos += len(data)
                require(not source.read(1))
            print("PASS", name, end - start, "bytes")
        require(next(runs, None) is None and not stream.read(1))


def verify_inputs(api, pkg):
    require(sha(STAGED) == "971942b8b33e44370a1efa1478243c335136f8334690c9d0b548e3e54933208a")
    require(sha(TARGET) == TARGET_SHA)
    require(sha(RELEASE) == "4b45e42a83d2e534eff1d27bb004bf392ef88c1e56768c0f7f6189c57e86b545")
    official = api.package.Package(str(RELEASE))
    require(pkg.checked() and not (pkg.root or pkg.gapps or pkg.aosp))
    for key, _, _ in api.package.IMAGES:
        with pkg.open(key) as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        require(actual == pkg.manifest["images"][key]["sha256"])
        if key in ("lk", "logo", "dtbo"):
            require(actual == official.manifest["images"][key]["sha256"])
        if key == "super":
            require(actual == SUPER_SHA)
    with ZipFile(TARGET) as target:
        for name in ("boot", "vbmeta"):
            require(pkg.read(name) == target.read("IMAGES/" + name + ".img"))
        _, hashes = api.flow.avb_parse(pkg.read("vbmeta"))
        for key in ("boot", "dtbo"):
            size, algorithm, salt, expected = hashes[key]
            require(algorithm == "sha256" and size <= pkg.size(key))
            require(digest(salt + pkg.read(key)[:size]) == expected)
        verify_super(api, pkg, target)


def simulate(api, pkg):
    parts = dict(api.flow.PLACE, userdata=(api.r1.USERDATA_START, 64 << 20))
    sim = SimulatedStorage(parts, api.r1)
    session = api.flow.Session(sim, api.flow.Reporter())
    session.info = api.flow.Info(identity={"user_size": 125000000000}, parts=parts,
                                 slot="a", lock="unlocked", lk={"a": "haretic", "b": "haretic"})
    session.install(pkg, "clean")
    require(session.done == session.total and sim.pending is None)
    require(sim.counts["userdata"] == 64 << 20)
    require({"lk_a", "lk_b", "metadata", "super"} <= set(sim.order))
    print("PASS simulated clean install,", len(sim.counts), "partitions")
    print("BLOCK physical use of standard installer. It writes both bootloaders and erases data.")



def simulate_preservation(api, pkg, storage=None):
    """Exercise the pinned flow on a fixture with a matching Haretic base."""
    from clean_policy import CHANGES, Observation, review

    parts = dict(api.flow.PLACE, userdata=(api.r1.USERDATA_START, 64 << 20))
    official = api.package.Package(str(RELEASE))

    class Fixture(SimulatedStorage):
        def read(self, area, at, n):
            if self.pending is None:
                for key, names in (("lk", ("lk_a", "lk_b")), ("dtbo", ("dtbo_a", "dtbo_b")),
                                   ("logo", ("logo",))):
                    for name in names:
                        start, size = self.parts[name]
                        if start <= at and at + n <= start + size:
                            pos = at - start
                            return official.read(key)[pos:pos + n].ljust(n, b"\0")
            return super().read(area, at, n)

    class Restricted(api.flow.Session):
        def install_plan(self, package, mode):
            require(mode == "clean" and self.info.slot == "a")
            plan = super().install_plan(package, mode)
            observed = []
            for _, name, src, length in plan:
                same = None
                if name not in CHANGES:
                    offset, size = parts[name]
                    if isinstance(src, tuple) and src[0] == "lk":
                        expected = src[1]
                    elif isinstance(src, tuple) and src[0] == "copy":
                        start, count = parts[src[1]]
                        expected = self.dev.read("user", start, min(count, size))
                    elif callable(src):
                        expected = bytes(length or size)
                    else:
                        expected = src if length == "image" else src.ljust(size, b"\0")
                    same = self.dev.read("user", offset, len(expected)) == expected
                observed.append(Observation(name, same))
            accepted = review(observed)
            return [step for step in plan if step[1] in accepted]

    sim = Fixture(parts, api.r1) if storage is None else storage
    session = Restricted(sim, api.flow.Reporter())
    session.info = api.flow.Info(identity={"user_size": 125000000000}, parts=parts,
                                 slot="a", lock="unlocked", lk={"a": "haretic", "b": "haretic"})
    session.install(pkg, "clean")
    require(session.done == session.total and sim.pending is None)
    require(set(sim.order) == CHANGES and sim.order[-2:] == ["boot_a", "para"])
    print("PASS synthetic matching Haretic fixture only,", sim.order)


if __name__ == "__main__":
    installer = pinned_installer()
    package = installer.package.Package(str(STAGED))
    verify_inputs(installer, package)
    simulate(installer, package)
    simulate_preservation(installer, package)
