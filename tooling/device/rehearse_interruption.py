"""Exercise install and byte-level rollback on temporary host files only.

Uses the original Haretic and PrimerOS images. Boot control, firmware copy
sources and the 64 MiB user-data sample are fixtures. A saved file models
a pre-install snapshot. This does not emulate USB, AVB enforcement or boot.
"""
from hashlib import sha256
import os
from tempfile import TemporaryFile

from check_clean_install import selected_build, verify_inputs
from rehearse_recovery import RELEASE, pinned_installer, require


class Disk:
    def __init__(self, api, file):
        self.file = file
        self.parts = dict(api.flow.PLACE, userdata=(api.r1.USERDATA_START, 64 << 20))
        self.order = []
        self.pending = None
        self.never_written = api.r1.NEVER_WRITTEN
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
        require(name not in self.never_written)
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
        disk.order.clear()
        initial.install(original, "clean")
        stock_order = disk.order.copy()
        for name in ("metadata", "userdata", "md_udc"):
            disk.write(disk.parts[name][0], b"synthetic-" + name.encode())
        # Include a nonzero marker toward the end of the fake userdata region.
        disk.write(disk.size - 512, b"synthetic-tail")
        for name in disk.parts:
            disk.copy_partition(name, backup)
        baseline = disk.hashes()
        require(baseline == backup.hashes())
        print("PASS starting snapshot of Haretic fixture")
        for failure in ("super", None):
            disk.order.clear()
            disk.fail = failure
            try:
                session = api.flow.Session(disk, api.flow.Reporter())
                session.info = initial.info
                session.install(package, "clean")
                require(failure is None and session.done == session.total)
                require(disk.order == stock_order)
            except InterruptedError as exc:
                require(failure is not None and str(exc) == failure)
            require(disk.order == stock_order[:len(disk.order)] and "super" in disk.order)
            touched = tuple(dict.fromkeys(disk.order))
            require(disk.hashes() != baseline)
            disk.order.clear()
            # Restore only the temporary file snapshot. This is not a device recovery procedure.
            for name in touched:
                backup.copy_partition(name, disk)
            require(set(disk.order) <= set(touched) and disk.hashes() == baseline)
            print("PASS full fixture hash comparison after", failure or "completed install", "and rollback")


if __name__ == "__main__":
    installer = pinned_installer()
    build = selected_build()
    staged = installer.package.Package(str(build.archive))
    verify_inputs(installer, staged, build)
    exercise(installer, staged)
