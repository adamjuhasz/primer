"""Offline-only R1 rehearsal. Needs local artifacts documented in INSTALL_VALIDATION.md.

Load pinned installer functions without importing a device driver. Use a one-block
readback simulator. No partition bytes are saved, no USB or network access.
"""
import hashlib
from pathlib import Path
import sys
import tarfile
from types import ModuleType

LOCAL = Path(__file__).resolve().parents[2] / ".local"
REVIEW = LOCAL / "install-review"
RELEASE = REVIEW / "mac-1.0.1/haretic-20261222-1654-nightly-r1_bvN.tar.xz"
TARGET = LOCAL / "do/hosts/build-20261227-194123-target_files.zip"
# haretic/installer c2789ca83119308fe85ca81d7c760f3f9dc59316
PINS = {
    "r1": "9531f2e6f2c950f55143098c235dc5a773c2e6e596ea92cd40dbd142c973c3d2",
    "sparse": "ac5e2ff45f487f5b061a627cb1e2fa3918c7a4053647aff769350d06f89d8b56",
    "package": "53605b7182c36b017221cbe6496a7a653670c68074e435713b2ea5e7362e5ba0",
    "flow": "6985d18ac96f57330f5976d3eee5b4ac7636b6c3ffa0387039be2f3e8f92674e",
}


def require(ok):
    if not ok:
        raise ValueError("rehearsal invariant failed")


def pinned_installer():
    pkg = ModuleType("_offline_installer")
    pkg.__path__ = []
    sys.modules[pkg.__name__] = pkg

    def module(name):
        mod = ModuleType(pkg.__name__ + "." + name)
        mod.__package__ = pkg.__name__
        sys.modules[mod.__name__] = mod
        setattr(pkg, name, mod)
        return mod

    stub = module("device")
    stub.Cancelled = type("Cancelled", (Exception,), {})
    stub.PIECE = 8 << 20
    for name, pin in PINS.items():
        path = (LOCAL / "do/rollout/sparse.py" if name == "sparse"
                else REVIEW / f"stable-{name}.py")
        data = path.read_bytes()
        require(hashlib.sha256(data).hexdigest() == pin)
        exec(compile(data, path.name, "exec"), vars(module(name)))
    return pkg


class SimulatedStorage:
    def __init__(self, parts, r1, restore=False):
        self.parts = parts
        self.r1 = r1
        self.restore = restore
        self.pending = None
        self.corrupt = False
        self.counts = {}
        self.hashes = {}
        self.order = []

    def write(self, at, data):
        require(self.pending is None and len(data) > 0)
        name, = [k for k, (start, size) in self.parts.items()
                 if start <= at and at + len(data) <= start + size]
        require(name not in self.r1.NEVER_WRITTEN)
        if not self.order or self.order[-1] != name:
            self.order.append(name)
        if self.restore:
            require(at == self.parts[name][0] + self.counts.get(name, 0))
            self.hashes.setdefault(name, hashlib.sha256()).update(data)
        self.counts[name] = self.counts.get(name, 0) + len(data)
        self.pending = (at, bytes(memoryview(data)))

    def read(self, area, at, n):
        require(area == "user")
        if self.pending:
            offset, data = self.pending
            self.pending = None
            require(offset == at and len(data) == n)
            if self.corrupt:
                return bytes([data[0] ^ 1]) + data[1:]
            return data
        require(not self.restore)
        if at == self.parts["para"][0] + self.r1.RECORD_OFFSET and n == 32:
            return self.r1.seal(b"_a\0\0BCAB\x01\x02\0\0\x8f" + bytes(19))
        return bytes(n)  # Simulated source firmware and LK padding.


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def run():
    api = pinned_installer()
    flow, r1 = api.flow, api.r1
    backup, = (Path.home() / "Library/Application Support/haretic installer/backups").glob("*.tar.xz")
    require(backup.is_file() and not backup.is_symlink())
    m = flow.archive_manifest(str(backup))
    require(m["device"]["system"] == "rabbitOS" and m["userdata"] is False)
    with tarfile.open(backup, "r|xz") as archive:
        require(archive.next().name == "manifest.json")
        gpt = archive.next()
        require(gpt.name == "gpt.img" and gpt.size == 34 * 512)
        data = archive.extractfile(gpt).read()
        require(r1.sha(data) == m["parts"]["gpt"]["sha256"])
        parts = r1.parse_gpt(data)
    r1.check_layout(parts)
    tail = m["parts"]["gpt_backup"]

    def session(restore=False):
        sim = SimulatedStorage(parts, r1, restore)
        s = flow.Session(sim, flow.Reporter())
        s.info = flow.Info(
            identity=dict(user_size=tail["offset"] + tail["size"], cid=m["device"]["cid"]),
            slot="a", lock="unlocked", lk=dict(a="haretic", b="haretic"), parts=parts.copy(),
            installed=dict(version="haretic-20261222-1654-nightly", aosp=False, root=False, gapps=False))
        return s

    for case, msg in [("cid", "different r1"), ("layout", "does not fit")]:
        s = session(True)
        if case == "cid":
            s.info.identity["cid"] = None
        else:
            s.info.parts["boot_a"] = (0, 0)
        try:
            s.restore(str(backup))
        except flow.StepError as e:
            require(msg in str(e) and not s.dev.order)
        else:
            raise RuntimeError(case)
    print("PASS wrong identity and wrong layout refused before writes")
    s = session(True)
    s.restore(str(backup))
    require(s.dev.order == m["order"] and s.dev.pending is None and s.done == s.total)
    for name in m["order"]:
        require(s.dev.counts[name] == m["parts"][name]["size"])
        require(s.dev.hashes[name].hexdigest() == m["parts"][name]["sha256"])
    print("PASS simulated stock restore", len(s.dev.order), "partitions",
          sum(s.dev.counts.values()), "bytes, final", s.dev.order[-3:])
    require(sha(TARGET) == "0126971432937981e8c35e3509c58e62d05315c1d2d2e2b0ba25ed4c34514149")
    try:
        api.package.Package(str(TARGET))
    except api.package.PackageError as e:
        require("not a haretic install package" in str(e))
        print("PASS expected rejection of PrimerOS target-files ZIP")
    else:
        raise RuntimeError("unexpected acceptance")
    require(sha(RELEASE) == "4b45e42a83d2e534eff1d27bb004bf392ef88c1e56768c0f7f6189c57e86b545")
    pkg = api.package.Package(str(RELEASE))
    for key, _, _ in api.package.IMAGES:
        path = Path(pkg._file(key))
        require(path.stat().st_size == pkg.size(key))
        require(sha(path) == pkg.manifest["images"][key]["sha256"])
    print("PASS pinned Haretic archive and six unpacked image hashes")
    s = session()
    s.dev.corrupt = True
    try:
        s.install(pkg, "update")
    except flow.StepError as e:
        require("read-back differs" in str(e) and not e.safe and s.dev.order == ["super"])
    else:
        raise RuntimeError("undetected corruption")
    print("PASS corrupted first readback aborted simulated update")
    for mode in ("update", "clean"):
        s = session()
        s.install(pkg, mode)
        require(s.dev.pending is None and s.done == s.total)
        require({"lk_a", "lk_b", "super", "boot_a", "vbmeta_a"} <= set(s.dev.order))
        require(s.dev.order[-2:] == ["boot_a", "para"])
        require(s.dev.counts.get("userdata", 0) == (64 << 20 if mode == "clean" else 0))
        print("PASS simulated Haretic", mode, len(s.dev.counts), "partitions",
              sum(s.dev.counts.values()), "bytes", " ".join(s.dev.order))


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        # Installer errors can include private paths or device identifiers.
        tb = exc.__traceback__
        while tb.tb_next:
            tb = tb.tb_next
        sys.exit(f"FAIL {type(exc).__name__} at {Path(tb.tb_frame.f_code.co_filename).name}:{tb.tb_lineno}")
