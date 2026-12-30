"""Offline fixtures for forward returns. No device or signing."""
from pathlib import Path
from dataclasses import replace
import struct
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import restore_voice as restore


def descriptor_fixture(version):
    image = bytearray(65536)
    image[:4] = b"AVB0"
    struct.pack_into(">IIQQI", image, 4, 1, 0, 576, 4288, 2)
    struct.pack_into(">10Q", image, 32, 0, 32, 32, 512, 3200, 1032, 4232, 0, 0, 3200)
    pos = 832

    def descriptor(tag, data):
        nonlocal pos
        struct.pack_into(">QQ", image, pos, tag, len(data))
        image[pos + 16:pos + 16 + len(data)] = data
        pos += 16 + len(data)

    value = struct.pack(">QQ", 19, len(version)) + b"com.haretic.version\0" + version.encode()
    descriptor(0, value.ljust(72, b"\0"))
    for name in restore.LAYOUT:
        tree = bytearray(224)
        struct.pack_into(">QQQ", tree, 4, 8192, 8192, 4096)
        struct.pack_into(">I", tree, 88, len(name))
        tree[164:164 + len(name)] = name.encode()
        descriptor(1, tree)
    descriptor(0, bytes(4032 - pos - 16))
    return bytes(image)


class ReturnTests(unittest.TestCase):
    def test_only_version_may_change_in_descriptors(self):
        old = descriptor_fixture(restore.VERSIONS[4])
        new = descriptor_fixture(restore.RETURN)
        restore.metadata(old, new)
        for invalid in (old, descriptor_fixture(restore.SOURCE), new[:-1]):
            with self.assertRaises(ValueError):
                restore.metadata(old, invalid)
        for i in (120, 900, 990, 4032, 65535):
            bad = bytearray(new)
            bad[i] ^= 1
            with self.subTest(offset=i), self.assertRaises(ValueError):
                restore.metadata(old, bytes(bad))

    def test_hold_return_preserves_stage_five_descriptors_and_super(self):
        self.check_forward_return(6, "haretic-20261230-0210-primerlink", "base5-linked")

    def test_gestures_return_preserves_stage_six_descriptors_and_super(self):
        self.check_forward_return(7, "haretic-20261230-0420-primerhold", "base6-hold")
        plan = restore.RECOVERY[7]
        self.assertEqual(plan.pins["super.img"], "c1180fbbcb8b131797718738bdc42a543b6f40ecbd5144064fb2471d2858b443")
        self.assertEqual(plan.pins["vbmeta.img"], "2b3861e40ccede3c41c2729f6a0352fa0187b98cad7114d34c771b69dc05a60a")

    def check_forward_return(self, stage, target, directory):
        plan = restore.RECOVERY[stage]
        prior = restore.RECOVERY[stage - 1]
        self.assertEqual(plan.previous, restore.VERSIONS[stage - 1])
        self.assertEqual(plan.source, restore.VERSIONS[stage])
        self.assertEqual(plan.target, target)
        self.assertLess(prior.target, plan.source)
        self.assertLess(plan.source, plan.target)
        self.assertEqual(plan.base, restore.checks.LOCAL / "increments/host-run" / directory)
        self.assertEqual(plan.output, restore.checks.LOCAL / f"increments/return{stage}")
        self.assertNotEqual(plan.pins["super.img"], prior.pins["super.img"])
        self.assertNotEqual(plan.parts["system.img"], prior.parts["system.img"])
        self.assertNotEqual(plan.parts["product.img"], prior.parts["product.img"])
        old = descriptor_fixture(plan.previous)
        new = descriptor_fixture(plan.target)
        restore.metadata(old, new, plan)
        for wrong in (old, descriptor_fixture(plan.source), descriptor_fixture(prior.target)):
            with self.assertRaises(ValueError):
                restore.metadata(old, wrong, plan)
        with self.assertRaises(ValueError):
            restore.metadata(old, new, prior)
        api = SimpleNamespace(package=SimpleNamespace(IMAGES=[(name.split(".")[0], name, 0)
                                                             for name in plan.pins]))
        record = {**plan.pins, "vbmeta.img": "a" * 64}
        images = {key: {"sha256": record[name]} for key, name, _ in api.package.IMAGES}
        pkg = SimpleNamespace(version=plan.target, manifest=dict(root=False, gapps=False,
                                                                 aosp=False, images=images))
        restore.manifest(api, pkg, record, plan)
        images["super"]["sha256"] = record["super.img"] = prior.pins["super.img"]
        with self.assertRaises(ValueError):
            restore.manifest(api, pkg, record, plan)

    def test_stage_four_manifest_cannot_be_relabelled_with_new_super(self):
        api = SimpleNamespace(package=SimpleNamespace(IMAGES=[(name.split(".")[0], name, 0)
                                                             for name in restore.PINS]))
        record = {**restore.PINS, "vbmeta.img": "a" * 64}
        images = {key: {"sha256": record[name]} for key, name, _ in api.package.IMAGES}
        pkg = SimpleNamespace(version=restore.RETURN, manifest=dict(root=False, gapps=False,
                                                                    aosp=False, images=images))
        restore.manifest(api, pkg, record)
        for flag in ("root", "gapps", "aosp"):
            pkg.manifest[flag] = True
            with self.assertRaises(ValueError):
                restore.manifest(api, pkg, record)
            pkg.manifest[flag] = False
        for key, name, _ in api.package.IMAGES:
            images[key]["sha256"] = "b" * 64
            with self.assertRaises(ValueError):
                restore.manifest(api, pkg, record)
            if key != "vbmeta":
                with self.assertRaises(ValueError):
                    restore.manifest(api, pkg, {**record, name: "b" * 64})
            images[key]["sha256"] = record[name]

    def test_update_must_start_at_stage_five_and_keep_order_and_counts(self):
        self.assertEqual(restore.SOURCE, "haretic-20261229-1750-primerlink")
        self.assertEqual(restore.RETURN, "haretic-20261229-1800-restored")
        api, pkg = object(), object()
        base = SimpleNamespace(order=["super", "boot"], counts={"boot": 1, "super": 2})
        with patch.object(restore.checks, "checked_stock"), patch("builtins.print"), \
                patch.object(restore.checks, "update", return_value=base) as call:
            restore.simulate(api, pkg)
            self.assertEqual(call.call_args.args[1].version, restore.SOURCE)
            self.assertIs(call.call_args.args[2], pkg)
            for bad in [SimpleNamespace(order=base.order[::-1], counts=base.counts),
                        SimpleNamespace(order=base.order, counts={"boot": 2, "super": 2})]:
                call.side_effect = [base, bad]
                with self.assertRaises(ValueError):
                    restore.simulate(api, pkg)

    def test_existing_output_blocks_packaging_before_signing(self):
        with patch.object(restore.os, "umask"), patch.object(restore.os, "getuid", return_value=501), \
                patch.object(restore.checks, "pinned_installer") as installer, \
                patch.object(restore, "assemble") as assemble, patch.object(restore, "inputs") as inputs:
            installer.return_value.flow.version_date.side_effect = ["1800", "1750"]
            with self.assertRaises(FileExistsError):
                restore.run(plan=replace(restore.LEGACY, output=Path(__file__).resolve().parent))
            inputs.assert_not_called()
            assemble.assert_not_called()

    def test_wrong_archive_pin_stops_before_unpacking(self):
        api = SimpleNamespace(package=None)
        with self.assertRaisesRegex(ValueError, "Wrong input"):
            restore.verify(api, Path(__file__).resolve(), "f" * 64)

    def test_untrusted_inputs_refused(self):
        with self.assertRaises(ValueError):
            restore.pinned(Path(__file__).resolve(), "0" * 64)
        with self.assertRaises(ValueError):
            restore.pinned(Path("relative"), "f" * 64)


if __name__ == "__main__":
    unittest.main()
