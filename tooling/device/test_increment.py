"""HOST unit checks plus optional integration with the private pinned nightly."""
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import pack_increment

from check_increment import (PREFIX, RELEASE, RESTORED, VERSION, VERSIONS, blocks, checked_stock, compare_vbmeta,
                             reviewed, compare_filesystems, compare_operations, adjusted_tree,
                             descriptors, expected_descriptor, inspect_super, pinned_installer,
                             ranges, update)
from haretic.increments.base import (ARTWORK, HOLD_SYSTEM, KEY_SYSTEM, LINK_SYSTEM, PRIOR_SYSTEMS,
                                    VOICE_SYSTEM, replacements)


class IncrementTests(unittest.TestCase):
    def test_stage_scope(self):
        system = "a" * 64
        self.assertEqual(replacements(1, None, None, None), {})
        for stage in range(2, 8):
            expected = {"system"} if stage == 2 else {"system", "product"}
            changes = replacements(stage, "file", system, "artwork" if stage >= 3 else None)
            self.assertEqual(set(changes), expected)
            self.assertEqual({k: v[1] for k, v in changes.items()}, reviewed(stage, system))
        for args in [(1, "file", system, None), (2, None, system, None),
                     (2, "file", system, "art"), (3, "file", system, None),
                     (4, "file", system, None), (4, "file", None, "art"), (5, "file", system, None),
                     (5, "file", None, "art"), (6, "file", system, None), (7, "file", system, None),
                     (7, "file", None, "art"), (8, "file", system, "art")]:
            with self.assertRaises(ValueError):
                replacements(*args)
        for args in [(1, system), (2, None), (3, "bad"), (4, None), (4, "bad"), (5, None),
                     (5, "bad"), (6, "bad"), (7, None), (7, "bad"), (8, system)]:
            with self.assertRaises(ValueError):
                reviewed(*args)
        self.assertEqual(list(VERSIONS.values()), sorted(set(VERSIONS.values())))

    def test_voice_requires_new_system_and_same_artwork(self):
        self.assertEqual(VERSIONS[4], "haretic-20261229-1000-primervoice")
        self.assertLess(VERSIONS[3], RESTORED)
        self.assertLess(RESTORED, VERSIONS[4])
        self.assertEqual(reviewed(4, "f" * 64), {"system": "f" * 64, "product": ARTWORK})
        self.assertEqual(len(PRIOR_SYSTEMS), 3)
        for previous in PRIOR_SYSTEMS:
            with self.assertRaises(ValueError):
                reviewed(4, previous)
            with self.assertRaises(ValueError):
                replacements(4, "system", previous, "product")

    def test_raw_button_requires_new_system_and_same_artwork(self):
        self.assertEqual(VERSIONS[5], "haretic-20261229-1750-primerlink")
        self.assertEqual(VOICE_SYSTEM, "a63392334cbabd9cc4bdb09987c809e9c6e036ada821e63eb77fe0ac7eafa1e1")
        self.assertEqual(reviewed(4, VOICE_SYSTEM), {"system": VOICE_SYSTEM, "product": ARTWORK})
        self.assertEqual(reviewed(5, "f" * 64), {"system": "f" * 64, "product": ARTWORK})
        for previous in PRIOR_SYSTEMS | {VOICE_SYSTEM, "9b629780c2bde2265b9897ff81ca505279171f8d571f559eaef539b590d47456"}:
            with self.subTest(previous=previous):
                with self.assertRaises(ValueError):
                    reviewed(5, previous)
                with self.assertRaises(ValueError):
                    replacements(5, "system", previous, "product")

    def test_hold_requires_new_system_and_same_artwork(self):
        self.assertEqual(VERSIONS[6], "haretic-20261230-0200-primerhold")
        self.assertEqual(reviewed(5, LINK_SYSTEM), {"system": LINK_SYSTEM, "product": ARTWORK})
        for previous in PRIOR_SYSTEMS | {VOICE_SYSTEM, LINK_SYSTEM, "9b629780c2bde2265b9897ff81ca505279171f8d571f559eaef539b590d47456"}:
            with self.subTest(previous=previous):
                with self.assertRaises(ValueError):
                    reviewed(6, previous)
                with self.assertRaises(ValueError):
                    replacements(6, "system", previous, "product")

    def test_gestures_requires_new_system_and_same_artwork(self):
        self.assertEqual(VERSIONS[7], "haretic-20261230-0410-primergesture")
        self.assertEqual(HOLD_SYSTEM, "83a8a59e4a527d38cc0f64b24b34e315037559a432252e8f6103c5f2ea9bb870")
        self.assertEqual(reviewed(6, HOLD_SYSTEM), {"system": HOLD_SYSTEM, "product": ARTWORK})
        self.assertEqual(reviewed(7, "f" * 64), {"system": "f" * 64, "product": ARTWORK})
        for previous in PRIOR_SYSTEMS | {VOICE_SYSTEM, KEY_SYSTEM, LINK_SYSTEM, HOLD_SYSTEM}:
            with self.subTest(previous=previous):
                with self.assertRaises(ValueError):
                    reviewed(7, previous)
                with self.assertRaises(ValueError):
                    replacements(7, "system", previous, "product")

    def test_hold_and_gestures_check_both_payloads_and_simulate_from_predecessor(self):
        for stage, previous in [(6, LINK_SYSTEM), (7, HOLD_SYSTEM)]:
            with self.subTest(stage=stage):
                self.check_payloads_and_update(stage, previous)

    def check_payloads_and_update(self, stage, previous):
        api = Mock()
        api.package.IMAGES = [("vbmeta", "vbmeta.img", None), ("super", "super.img", None)]
        api.package.file_name.return_value = VERSIONS[stage] + "-r1_bvN.tar.xz"
        api.package.NAME.fullmatch.return_value = {"version": VERSIONS[stage]}
        api.flow.avb_parse.return_value = ({"com.haretic.version": VERSIONS[stage]}, None)
        system = "f" * 64
        with TemporaryDirectory() as temp, patch.object(pack_increment.os, "umask"), \
                patch.object(pack_increment, "pinned_installer", return_value=api), \
                patch.object(pack_increment, "checked_stock"), \
                patch.object(pack_increment, "inspect_super") as inspect:
            folder = Path(temp)
            (folder / "vbmeta.img").write_bytes(bytes(65536))
            (folder / "super.img").write_bytes(b"fixture")
            record = {p.name: pack_increment.sha(p) for p in folder.iterdir()}
            (folder / "images.json").write_text(json.dumps(record))
            for payload, artwork in [(previous, ARTWORK), (system, "wrong")]:
                inspect.return_value = (b"", {"system": (1, payload, ""), "product": (1, artwork, "")})
                with self.assertRaises(ValueError):
                    pack_increment.pack(folder, stage, system)
            self.assertEqual(inspect.call_count, 2)
            for filename in ("SHA256SUMS", api.package.file_name.return_value + ".part",
                             api.package.file_name.return_value + ".incomplete"):
                path = folder / filename
                path.symlink_to(folder / "other")
                with self.assertRaises(ValueError):
                    pack_increment.pack(folder, stage, system)
                path.unlink()
            self.assertEqual(inspect.call_count, 2)
            api.package.build.assert_not_called()
        stock = Mock(version="stock")
        candidate = Mock(version=VERSIONS[stage])
        run = Mock(order=["super"], counts={"super": 100})
        with patch("check_increment.simulate", return_value=run), patch("builtins.print"), \
                patch("check_increment.update", return_value=run) as upgrade:
            compare_operations(None, stock, candidate, stage)
            self.assertEqual(upgrade.call_args.args[1].version, VERSIONS[stage - 1])

    def test_relabelled_super_rejected_before_packing(self):
        api = Mock()
        api.package.IMAGES = [("vbmeta", "vbmeta.img", None), ("super", "super.img", None)]
        api.package.file_name.return_value = VERSIONS[5] + "_r1_bvN.tar.xz"
        api.package.NAME.fullmatch.return_value = {"version": VERSIONS[5]}
        api.flow.avb_parse.return_value = ({"com.haretic.version": VERSIONS[5]}, None)
        old = "9b629780c2bde2265b9897ff81ca505279171f8d571f559eaef539b590d47456"
        with TemporaryDirectory() as temp, patch.object(pack_increment.os, "umask"), \
                patch.object(pack_increment, "pinned_installer", return_value=api), \
                patch.object(pack_increment, "checked_stock"), \
                patch.object(pack_increment, "inspect_super", return_value=(b"", {"system": (1, old, "")})):
            folder = Path(temp)
            (folder / "vbmeta.img").write_bytes(bytes(65536))
            (folder / "super.img").write_bytes(b"fixture")
            record = {p.name: pack_increment.sha(p) for p in folder.iterdir()}
            (folder / "images.json").write_text(json.dumps(record))
            with self.assertRaises(ValueError):
                pack_increment.pack(folder, 5, "f" * 64)
            receipt = folder / "SHA256SUMS"
            for symlink in (False, True):
                if symlink:
                    receipt.symlink_to(folder / "other")
                else:
                    receipt.write_text("archived")
                with patch.object(pack_increment, "inspect_super") as inspect, self.assertRaises(ValueError):
                    pack_increment.pack(folder, 5, "f" * 64)
                inspect.assert_not_called()
                receipt.unlink()
            api.package.build.assert_not_called()
            self.assertFalse((folder / api.package.file_name.return_value).exists())

    def test_raw_button_simulates_update_from_voice(self):
        stock = Mock(version="stock")
        candidate = Mock(version=VERSIONS[5])
        run = Mock(order=["super"], counts={"super": 100})
        with patch("check_increment.simulate", return_value=run), patch("builtins.print"), \
                patch("check_increment.update", return_value=run) as upgrade:
            compare_operations(None, stock, candidate, 5)
            self.assertEqual([c.args[1].version for c in upgrade.call_args_list],
                             ["stock", "stock", VERSIONS[4]])
            self.assertIs(upgrade.call_args.args[2], candidate)
            upgrade.side_effect = [run, run, Mock(order=run.order, counts={"super": 101})]
            with self.assertRaises(ValueError):
                compare_operations(None, stock, candidate, 5)

    def test_filesystems_pin_every_changed_payload(self):
        original = (b"layout", {"system": (1, "a", "A"), "product": (2, "b", "B")})
        modified = (b"layout", {**original[1], "system": (3, "c", "C")})
        compare_filesystems(original, modified, {"system": "c"})
        for actual, reviewed_hash in [(modified, {}), (modified, {"system": "a"}),
                                      (modified, {"system": "c", "product": "b"}),
                                      (original, {"system": "a"}),
                                      ((b"new", modified[1]), {"system": "c"}),
                                      ((b"layout", {"system": (3, "c", "C")}), {"system": "c"})]:
            with self.assertRaises(ValueError):
                compare_filesystems(original, actual, reviewed_hash)

    def test_changed_tree_fields(self):
        body = bytearray(224)
        struct.pack_into(">QQQ", body, 4, 8192, 8192, 4096)
        struct.pack_into(">III", body, 88, 6, 32, 20)
        body[164:170] = b"system"
        body[170:222] = bytes(range(52))
        expected = adjusted_tree(1, bytes(body), {"system"})
        self.assertEqual(adjusted_tree(1, bytes(body), {"product"}), body)
        for i in (0, 28, 35, 36, 55, 56, 100, 163, 222):
            body[i] ^= 1
            self.assertNotEqual(expected, adjusted_tree(1, bytes(body), {"system"}))
            body[i] ^= 1
        body[170] ^= 1
        self.assertEqual(expected, adjusted_tree(1, bytes(body), {"system"}))
        body[170:202] = bytes(32)
        with self.assertRaises(ValueError):
            adjusted_tree(1, bytes(body), {"system"})

    def test_sparse_coverage(self):
        self.assertEqual(list(blocks(iter([(5, b"a"), (6, b"bb")]), 5, 8)), [b"a", b"bb"])
        for runs in ([], [(5, b"")], [(6, b"ab")], [(5, b"abcd")],
                     [(5, b"a"), (7, b"b")], [(5, b"aa"), (6, b"b")]):
            with self.subTest(runs=runs), self.assertRaises(ValueError):
                list(blocks(iter(runs), 5, 8))

    def test_only_fec_changes_in_tree(self):
        body = bytes(range(224))
        result = expected_descriptor(1, body, "old")
        self.assertEqual(result[:36], body[:36])
        self.assertEqual(result[36:56], bytes(20))
        self.assertEqual(result[56:], body[56:])
        self.assertEqual(expected_descriptor(2, body, "old"), body)

    def test_version_property_padding(self):
        old = "haretic-20261222-1654-nightly"
        body = struct.pack(">QQ", 19, len(old)) + b"com.haretic.version\0" + old.encode()
        result = expected_descriptor(0, body.ljust(72, b"\0"), old)
        self.assertEqual(len(result), 72)
        self.assertEqual(struct.unpack_from(">QQ", result), (19, len(VERSION)))
        self.assertEqual(result[36:].rstrip(b"\0").decode(), VERSION)
        for version in (*VERSIONS.values(), RESTORED):
            # AVB rounds the two lengths, key, value and both NULs to eight bytes.
            self.assertEqual((36 + len(version) + 1 + 7) // 8 * 8, 72)


@unittest.skipUnless(RELEASE.is_file(), "private nightly absent")
class NightlyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = pinned_installer()
        cls.stock = checked_stock(cls.api)

    def test_voice_version_with_pinned_packer(self):
        self.check_version(4, (self.stock.version, VERSIONS[3], RESTORED))

    def test_raw_button_version_with_pinned_packer(self):
        self.check_version(5, (self.stock.version, VERSIONS[4]))

    def test_gestures_version_with_pinned_packer(self):
        self.check_version(7, (self.stock.version, VERSIONS[6]))

    def check_version(self, stage, predecessors):
        # Inert files exercise the actual manifest writer and version parser.
        # Only LK needs a real pinned digest for Package to read the manifest.
        package = self.api.package
        version = VERSIONS[stage]
        name = package.file_name(version, False, False)
        self.assertEqual(package.NAME.fullmatch(name)["version"], version)
        with TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "fixture"
            fixture.write_bytes(b"NOT AN IMAGE")
            images = {key: self.stock._file("lk") if key == "lk" else str(fixture)
                      for key, _, _ in package.IMAGES}
            archive = str(Path(tmp) / name)
            package.build(archive, images, version, threads=1)
            candidate = package.Package(archive)
            self.assertEqual(candidate.version, version)
            for previous in predecessors:
                installed = dict(version=previous, aosp=False, gapps=False, root=False)
                self.assertEqual(self.api.flow.update_problems(installed, candidate), [])
            installed = dict(version=version, aosp=False, gapps=False, root=False)
            self.assertEqual(self.api.flow.update_problems(installed, self.stock)[0][0], "downgrade")

    def test_pack_refuses_old_vbmeta_before_compression(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            recorded = {name: self.stock.manifest["images"][key]["sha256"]
                        for key, name, _ in self.api.package.IMAGES}
            (folder / "vbmeta.img").write_bytes(self.stock.read("vbmeta"))
            (folder / "super.img").write_bytes(b"fixture")
            recorded["super.img"] = pack_increment.sha(folder / "super.img")
            (folder / "images.json").write_text(json.dumps(recorded))
            with patch.object(pack_increment, "pinned_installer", return_value=self.api), \
                    patch.object(pack_increment, "checked_stock", return_value=self.stock), \
                    patch.object(pack_increment.os, "umask"), patch.object(self.api.package, "build") as build:
                for stage in (4, 5, 6, 7):
                    with self.assertRaises(ValueError):
                        pack_increment.pack(folder, stage, "f" * 64)
                with patch.object(self.api.flow, "avb_parse",
                                  return_value=({"com.haretic.version": VERSIONS[4]}, {})):
                    with self.assertRaises(ValueError):
                        pack_increment.pack(folder, 5, "f" * 64)
                build.assert_not_called()
                self.assertFalse(list(folder.glob("*.tar.xz")))

    def test_stock_layout_and_update(self):
        header, summaries = inspect_super(self.api, self.stock)
        self.assertEqual(len(header), PREFIX)
        self.assertEqual({name: summary[0] for name, summary in summaries.items()},
                         dict(system=844537856, system_ext=466546688, product=698073088, vendor=187236352))
        self.assertEqual(summaries["system"][1],
                         "555451983d881d15e1878ebf15af975616c1eb50d3c21a4da9fae12dadf1904a")
        reference = update(self.api, self.stock, self.stock)
        self.assertNotIn("userdata", reference.counts)
        # Rehearse the real installer on synthetic storage using stock bytes.
        # Only the version labels model stage 4 -> 5 here.
        trial = Mock(wraps=self.stock, version=VERSIONS[5], aosp=False, gapps=False, root=False)
        upgraded = update(self.api, Mock(version=VERSIONS[4]), trial)
        self.assertEqual(upgraded.order, reference.order)
        self.assertEqual(upgraded.counts, reference.counts)

    def test_stock_policy_is_invalid_for_development(self):
        with self.assertRaises(ValueError):
            compare_vbmeta(self.api, self.stock, self.stock)

    def test_mount_contract_without_signing(self):
        # In-memory descriptor fixture only. Its stale signature would fail
        # verify_image, which runs separately on the actual package.
        blob = bytearray(self.stock.read("vbmeta"))
        blob[120:124] = bytes(4)
        at = 832
        for tag, body in descriptors(bytes(blob)):
            at += 16
            if tag == 1:
                blob[at + 36:at + 56] = bytes(20)
            if tag == 0 and body[16:].startswith(b"com.haretic.version\0"):
                blob[at + 8:at + 16] = struct.pack(">Q", len(VERSION))
                blob[at + 36:at + len(body)] = VERSION.encode().ljust(len(body) - 36, b"\0")
            at += len(body)
        candidate = Mock(wraps=self.stock, version=VERSION)
        candidate.read.side_effect = lambda key: bytes(blob) if key == "vbmeta" else self.stock.read(key)
        compare_vbmeta(self.api, self.stock, candidate)
        # Same AVB layout with each later version, without generating a signature.
        for stage in (4, 5, 6, 7):
            staged = bytearray(blob)
            start = staged.index(b"com.haretic.version\0")
            struct.pack_into(">Q", staged, start - 8, len(VERSIONS[stage]))
            staged[start + 20:start + 56] = VERSIONS[stage].encode().ljust(36, b"\0")
            trial = Mock(wraps=self.stock, version=VERSIONS[stage])
            trial.read.side_effect = lambda key: bytes(staged) if key == "vbmeta" else self.stock.read(key)
            compare_vbmeta(self.api, self.stock, trial, stage, "f" * 64)
            with self.assertRaises(ValueError):
                compare_vbmeta(self.api, self.stock, trial, stage - 1, "f" * 64)
        for offset in (123, 4032, blob.index(b"com.haretic.style") + 18, blob.index(b"product", 3200) + 7):
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                blob[offset] ^= 1
                try:
                    compare_vbmeta(self.api, self.stock, candidate)
                finally:
                    blob[offset] ^= 1

    def test_truncated_or_oversized_descriptor(self):
        blob = bytearray(self.stock.read("vbmeta"))
        self.assertEqual(len(ranges(blob)), 4)
        with self.assertRaises(ValueError):
            list(descriptors(blob[:-1]))
        struct.pack_into(">Q", blob, 840, 3200)
        with self.assertRaises(ValueError):
            list(descriptors(blob))


if __name__ == "__main__":
    unittest.main()
