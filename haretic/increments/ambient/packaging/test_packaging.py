"""Synthetic policy tests. Never load installer code or sign images."""
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pack
from pack import build


def descriptors(version, changed=()):
    # Unsigned synthetic descriptor fixture for compare_metadata only.
    buf = bytearray(65536)
    struct.pack_into(">4sIIQQI", buf, 0, b"AVB0", 1, 0, 576, 4288, 2)
    struct.pack_into(">10Q", buf, 32, 0, 32, 32, 512, 3200, 1032, 4232, 0, 0, 3200)
    pos = 832

    def append(tag, body):
        nonlocal pos
        struct.pack_into(">QQ", buf, pos, tag, len(body))
        pos += 16
        buf[pos:pos + len(body)] = body
        pos += len(body)

    prop = struct.pack(">QQ", 19, len(version)) + b"com.haretic.version\0" + version.encode()
    append(0, prop.ljust(72, b"\0"))
    for part in build.LAYOUT:
        body = bytearray(232)
        n = 2 if part in changed else 1
        struct.pack_into(">QQQ", body, 4, n * 4096, n * 4096, 4096)
        struct.pack_into(">III", body, 88, len(part), 32, 20)
        body[164:216 + len(part)] = part.encode() + bytes([n]) * 52
        append(1, body)
    append(2, bytes(4032 - pos - 16))
    return bytes(buf)


class Packaging(unittest.TestCase):
    def test_review(self):
        for invalid in ("", "f" * 63, "z" * 64, build.ORIGINAL_VENDOR):
            with self.assertRaises(ValueError):
                build.review(invalid)

    def test_raw_input(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "raw"
            data = bytearray(4096)
            struct.pack_into("<I8xB23xI", data, 1024, 0xE0F5E1E2, 12, 1)
            path.write_bytes(data)
            build.raw_input(path, build.sha(path))
            link = path.with_name("link")
            link.symlink_to(path)
            with self.assertRaises(ValueError):
                build.raw_input(link, build.sha(path))
            with self.assertRaises(ValueError):
                build.raw_input(path, "f" * 64)
            for bad in (data[:-1], data * 2, bytes(4096)):
                path.write_bytes(bad)
                with self.assertRaises(ValueError):
                    build.raw_input(path, build.sha(path))

    def test_pair(self):
        self.assertLess(build.STAGE, build.DIAGNOSTIC)
        self.assertLess(build.DIAGNOSTIC, build.RESTORE)
        old = descriptors(build.STAGE)
        pack.compare_metadata(old, descriptors(build.RESTORE), build.RESTORE)
        pack.compare_metadata(old, descriptors(build.DIAGNOSTIC, {"vendor"}), build.DIAGNOSTIC)
        for version, changed in [(build.RESTORE, {"vendor"}), (build.DIAGNOSTIC, {"system"}),
                                 (build.DIAGNOSTIC, {"vendor", "product"}), (build.STAGE, set())]:
            with self.assertRaises(ValueError):
                pack.compare_metadata(old, descriptors(version, changed), version)

    def test_verity_flags_key_and_version(self):
        old = descriptors(build.STAGE)
        diag = descriptors(build.DIAGNOSTIC, {"vendor"})
        for at in (120, diag.index(b"vendor") - 64, 4032, diag.index(b"metering"), 4000):
            bad = bytearray(diag)
            bad[at] ^= 1
            with self.assertRaises(ValueError):
                pack.compare_metadata(old, bytes(bad), build.DIAGNOSTIC)

    def test_manifest_and_exact_restore(self):
        images = [(Path(name).stem, name, 0) for name in build.STOCK]
        api = SimpleNamespace(package=SimpleNamespace(IMAGES=images))
        recorded = {name: build.PINS[name] for name in build.STOCK}
        recorded["vbmeta.img"] = "a" * 64
        manifest = dict(root=False, aosp=False, gapps=False, images={})
        pkg = SimpleNamespace(version=build.RESTORE, size=lambda key: 1, manifest=manifest)

        def verify():
            manifest["images"] = {key: dict(sha256=recorded[name]) for key, name, _ in images}
            pack.check_manifest(api, pkg, pkg.version, recorded)

        verify()
        for name in ("super.img", "lk.bin", "logo.bin", "boot.img", "dtbo.img"):
            with patch.dict(recorded, {name: "f" * 64}), self.assertRaises(ValueError):
                verify()
        with patch.dict(manifest, root=True), self.assertRaises(ValueError):
            verify()

    def test_fixed_layout(self):
        with patch.object(build, "run") as run:
            build.make_super("lpmake", Path("fixture"), "out")
        args = run.call_args.args
        self.assertEqual(args.count("--image"), 4)
        self.assertEqual(args.count("--partition"), 8)
        for name, (start, end, _) in build.LAYOUT.items():
            self.assertIn(f"{name}_a:readonly:{end-start}:r1_dynamic_partitions_a", args)
            self.assertIn(f"{name}_b:readonly:0:r1_dynamic_partitions_b", args)

    def test_only_reviewed_vendor_payload_can_change(self):
        base = {name: (4096, "payload", "tree") for name in build.LAYOUT}
        new = dict(base, vendor=(8192, "reviewed", "new tree"))
        changed = {"vendor": "reviewed"}
        before = (b"layout", base)
        pack.checks.compare_filesystems(before, (b"layout", new), changed)
        for after in [(b"other", new), (b"layout", dict(new, product=new["vendor"])),
                      (b"layout", dict(new, vendor=(8192, "substituted", "new tree"))),
                      (b"layout", dict(new, vendor=(8192, "reviewed", "tree")))]:
            with self.assertRaises(ValueError):
                pack.checks.compare_filesystems(before, after, changed)


if __name__ == "__main__":
    unittest.main()
