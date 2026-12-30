"""HOST only. Run the pinned updater against a temporary file and synthetic GPT."""
import argparse
import hashlib
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory, TemporaryFile
from types import ModuleType

sys.path.insert(0, str(Path(__file__).resolve().parent))
import restore_voice as voice
from restore_voice import checks, check, pinned

SIMDATA = checks.LOCAL / "backup-r1/src/haretic_installer/simdata.py"
SIM_HASH = "41a9eaf8b860c96c6477c48b9be4fb9494f257d0af350b185c5729da1fb791eb"
ORDER = ("super", "vbmeta_a", "lk_a", "logo", "md1img_b", "spmfw_b", "scp_b", "sspm_b",
         "gz_b", "tee_b", "lk_b", "dtbo_b", "vendor_boot_b", "init_boot_b", "boot_a", "para")
FIXED = {"lk_a": "lk.bin", "lk_b": "lk.bin", "logo": "logo.bin", "boot_a": "boot.img",
         "dtbo_a": "dtbo.img", "dtbo_b": "dtbo.img"}
DIRECTORIES = {5: "base5-linked", 6: "base6-hold", 7: "base7-gestures"}


def simdata(api):
    # Only import the pinned GPT and fixture generator into the stubbed package.
    source = SIMDATA.read_bytes()
    check(hashlib.sha256(source).hexdigest() == SIM_HASH, "Wrong simulation source")
    module = ModuleType(api.__name__ + ".simdata")
    module.__package__ = api.__name__
    exec(compile(source, "simdata.py", "exec"), vars(module))
    return module


class Disk:
    def __init__(self, file, parts, size):
        self.fd = file.fileno()
        self.parts = parts
        self.size = size
        self.order = []

    def read(self, area, at, n):
        check(area == "user" and 0 <= at < at + n <= self.size, "Unexpected read")
        value = os.pread(self.fd, n, at)
        check(len(value) == n, "Short read")
        return value

    def write(self, at, data):
        # Only the pinned stock update sequence can write after initial seeding.
        name, = [key for key in ORDER if self.parts[key][0] <= at and
                 at + len(data) <= sum(self.parts[key])]
        if not self.order or self.order[-1] != name:
            check(ORDER[len(self.order):len(self.order) + 1] == (name,), "Unexpected write " + name)
            self.order.append(name)
        self.seed(at, data)

    def seed(self, at, data):
        check(0 <= at < at + len(data) <= self.size and os.pwrite(self.fd, data, at) == len(data),
              "Out of bounds or short write")

    def unchanged(self):
        return {k: self.read("user", self.parts[k][0], self.parts[k][1] if k in FIXED else 4096)
                for k in (*FIXED, "metadata", "md_udc", "seccfg", "userdata")}


def super_runs(api, disk, path, seed=False):
    start, length = disk.parts["super"]
    written = 0
    with path.open("rb") as stream:
        for at, data in api.sparse.runs(stream):
            check(0 <= at and at + len(data) <= length, "Run outside super")
            if seed:
                disk.seed(start + at, data)
            check(disk.read("user", start + at, len(data)) == data, "Super readback differs")
            written += len(data)
        check(written and not stream.read(1), "Empty or trailing sparse data")
    return written


def inspect(api, disk, version, meta):
    session = api.flow.Session(disk, api.flow.Reporter())
    info = session.inspect(dict(cid="synthetic", user_size=disk.size,
                                boot1_size=api.r1.BOOT_AREA, boot2_size=api.r1.BOOT_AREA))
    check(info.slot == "a" and info.lock == "unlocked" and info.recovery is None
          and info.lk == {"a": "haretic", "b": "haretic"}, "Unexpected boot state")
    check(info.installed == dict(version=version, aosp=False, root=False, gapps=False),
          "Installed version or variant mismatch")
    check(disk.read("user", disk.parts["vbmeta_a"][0], len(meta)) == meta, "Stored AVB metadata differs")
    print("PASS HOST detected", info.installed["version"], "from temporary storage")
    return session


def apply(api, session, archive, digest, version, work, plan=voice.LEGACY, system_sha256=None):
    check(archive.name == api.package.file_name(version, False, False), "Wrong archive name")
    pinned(archive, digest)
    # macOS exposes the private temp root via /var. Resolve just the new
    # scratch root before extraction so pin checks still reject linked images.
    pkg = api.package.Package(str(archive), unpack_root=str(Path(work).resolve(strict=True)))
    check(pkg.version == version and not api.flow.update_problems(session.info.installed, pkg),
          "Unexpected update transition")
    check(pkg.verify(progress=lambda done, total: checks.require(done <= total)), "Unpack failed")
    pinned(archive, digest)
    folder = Path(pkg.folder)
    for name in set(FIXED.values()):
        pinned(folder / name, plan.pins[name])
    meta = pkg.read("vbmeta")
    if version == plan.target:
        pinned(folder / "super.img", plan.pins["super.img"])
        voice.metadata((plan.base / "images/vbmeta.img").read_bytes(), meta, plan)
    else:
        check(version == plan.source and voice.sha(folder / "super.img") != plan.pins["super.img"],
              "Update needs a new super image")
        _, partitions = checks.inspect_super(api, pkg)
        if plan.stage >= 6:
            expected = checks.reviewed(plan.stage, system_sha256)
            check(all(partitions[name][1] == pin for name, pin in expected.items()),
                  f"Unexpected stage {plan.stage} payload")
        else:
            checks.reviewed(plan.stage, partitions["system"][1])
    disk = session.dev
    baseline = disk.unchanged()
    disk.order.clear()
    session.install(pkg, "update")
    check(session.done == session.total and tuple(disk.order) == ORDER, "Incomplete update")
    check(disk.unchanged() == baseline, "Changed fixed image or protected marker")
    written = super_runs(api, disk, folder / "super.img")
    print("PASS HOST", len(disk.order), "operations, protected checks and", written, "super bytes")
    return inspect(api, disk, version, meta)


def run(key_sha256, return_sha256, key_archive=None, plan=voice.LEGACY, system_sha256=None):
    if plan.stage >= 6:
        check(key_sha256 and system_sha256, f"Require the stage {plan.stage} archive and reviewed system digest")
        checks.reviewed(plan.stage, system_sha256)
    stage = plan.base / "images"
    os.umask(0o077)
    api = checks.pinned_installer()
    sim = simdata(api)
    directory = DIRECTORIES[plan.stage]
    key = key_archive or checks.LOCAL / "increments" / directory / api.package.file_name(plan.source, False, False)
    back = plan.output / api.package.file_name(plan.target, False, False)
    voice.inputs(plan)
    with TemporaryDirectory() as work, TemporaryFile(dir=work) as storage:
        disk = Disk(storage, dict(api.flow.PLACE, userdata=(api.r1.USERDATA_START, 4096)), sim.USER_SIZE)
        # A sparse high byte makes all uninitialized read ranges return zeros.
        disk.seed(disk.size - 1, b"\x00")
        for offset, data in sim.contents(slot="a", locked=False):
            disk.seed(offset, data)
        for part, name in {**FIXED, "vbmeta_a": "vbmeta.img"}.items():
            disk.seed(disk.parts[part][0], (stage / name).read_bytes())
        super_runs(api, disk, stage / "super.img", seed=True)
        session = inspect(api, disk, plan.previous, (stage / "vbmeta.img").read_bytes())
        if key_sha256 is not None:
            session = apply(api, session, key, key_sha256, plan.source, work, plan, system_sha256)
        apply(api, session, back, return_sha256, plan.target, work, plan)
    versions = [plan.previous, plan.source, plan.target] if key_sha256 else [plan.previous, plan.target]
    print("PASS HOST", " -> ".join(versions))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=int, choices=voice.RECOVERY, default=5)
    parser.add_argument("--system-sha256", help="Reviewed system payload digest for stage 6 or later")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--key-sha256", help="Independently verified update archive digest")
    mode.add_argument("--return-only", action="store_true", help="Test 1000 to 1800 without stage 5")
    parser.add_argument("--return-sha256", required=True)
    parser.add_argument("--key-archive", type=Path, help="Absolute path if outside the default stage directory")
    args = parser.parse_args()
    if args.return_only and args.key_archive:
        parser.error("--key-archive requires --key-sha256")
    if args.stage >= 6 and (args.return_only or not args.system_sha256):
        parser.error(f"stage {args.stage} requires --key-sha256 and --system-sha256")
    if args.stage == 5 and args.system_sha256:
        parser.error("--system-sha256 is only used for stage 6 or later")
    run(args.key_sha256, args.return_sha256, args.key_archive, voice.RECOVERY[args.stage], args.system_sha256)
