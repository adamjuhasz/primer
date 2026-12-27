"""Exercise install and byte-level rollback on temporary host files only.

Uses the original Haretic and PrimerOS images. Boot control, firmware copy
sources and the 64 MiB user-data sample are fixtures. A saved file models
a pre-install snapshot. This does not emulate USB, AVB enforcement or boot.
"""
from hashlib import sha256
import os
from tempfile import TemporaryFile

from check_clean_install import selected_build, simulate_preservation, verify_inputs
from clean_policy import CHANGES
from rehearse_recovery import RELEASE, pinned_installer, require


class Disk:
    def __init__(self, api, file):
        self.file = file
        self.parts = dict(api.flow.PLACE, userdata=(api.r1.USERDATA_START, 64 << 20))
        self.order = []
        self.pending = None
        self.guarded = False
        self.fail = None
        self.size = api.r1.USERDATA_START + (64 << 20)
        self.file.truncate(self.size)

    def read(self, area, at, n):
        require(area == "user" and 0 <= at < at + n <= self.size)
        b = os.pread(self.file.fileno(), n, at)
        require(len(b) == n)
        return b

    def write(self, at, data):
        name, = [k for k, (start, size) in self.parts.items()
                 if start <= at and at + len(data) <= start + size]
        require(not self.guarded or name in CHANGES)
        if not self.order or name != self.order[-1]:
            self.order.append(name)
        require(os.pwrite(self.file.fileno(), data, at) == len(data))
        if self.fail == name:
            self.fail = None
            raise InterruptedError(name)

    def copy_partition(self, name, other):
        start, size = self.parts[name]
        for i in range(0, size, 8 << 20):
            data = self.read("user", start + i, min(size - i, 8 << 20))
            if data != bytes(len(data)):
                other.write(start + i, data)
            elif other.read("user", start + i, len(data)) != data:
                other.write(start + i, data)

    def hashes(self):
        result = {}
        for name, (start, size) in self.parts.items():
            digest = sha256()
            for i in range(0, size, 8 << 20):
                digest.update(self.read("user", start + i, min(size - i, 8 << 20)))
            result[name] = digest.digest()
        return result


def exercise(api, package):
    with TemporaryFile() as main, TemporaryFile() as saved:
        disk, backup = Disk(api, main), Disk(api, saved)
        original = api.package.Package(str(RELEASE))
        rec = api.r1.seal(b"_a\0\0BCAB\x01\x02\0\0\x8f" + bytes(19))
        disk.write(disk.parts["para"][0] + api.r1.RECORD_OFFSET, rec)
        initial = api.flow.Session(disk, api.flow.Reporter())
        initial.info = api.flow.Info(identity={"user_size": 125000000000}, parts=disk.parts,
                                     slot="a", lock="unlocked", lk={"a": "haretic", "b": "haretic"})
        initial.install(original, "clean")
        for name in ("metadata", "userdata", "md_udc"):
            disk.write(disk.parts[name][0], b"synthetic-" + name.encode())
        # Include a nonzero marker toward the end of the fake userdata region.
        disk.write(disk.size - 512, b"synthetic-tail")
        disk.guarded = True
        for name in disk.parts:
            disk.copy_partition(name, backup)
        baseline = disk.hashes()
        require(baseline == backup.hashes())
        print("PASS starting snapshot of Haretic fixture")
        for failure in ("super", None):
            disk.order.clear()
            disk.fail = failure
            try:
                simulate_preservation(api, package, disk)
                require(failure is None)
            except InterruptedError as exc:
                require(failure is not None and str(exc) == failure)
            touched = set(disk.order)
            require(touched <= CHANGES and "super" in touched)
            require(disk.hashes() != baseline)
            disk.order.clear()
            for name in ("md_udc", "metadata", "userdata", "super", "vbmeta_a", "boot_a", "para"):
                if name in touched:
                    backup.copy_partition(name, disk)
            require(set(disk.order) <= CHANGES and disk.hashes() == baseline)
            print("PASS full fixture hash comparison after", failure or "completed install", "and rollback")


if __name__ == "__main__":
    installer = pinned_installer()
    build = selected_build()
    staged = installer.package.Package(str(build.archive))
    verify_inputs(installer, staged, build)
    exercise(installer, staged)
