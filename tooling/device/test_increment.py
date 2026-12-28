"""HOST unit checks plus optional integration with the private pinned nightly."""
import struct
import unittest
from unittest.mock import Mock

from check_increment import (PREFIX, RELEASE, VERSION, blocks, checked_stock, compare_vbmeta,
                             descriptors, expected_descriptor, inspect_super, pinned_installer,
                             ranges, update)


class IncrementTests(unittest.TestCase):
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


@unittest.skipUnless(RELEASE.is_file(), "private nightly absent")
class NightlyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = pinned_installer()
        cls.stock = checked_stock(cls.api)

    def test_stock_layout_and_update(self):
        header, summaries = inspect_super(self.api, self.stock)
        self.assertEqual(len(header), PREFIX)
        self.assertEqual({name: summary[0] for name, summary in summaries.items()},
                         dict(system=844537856, system_ext=466546688, product=698073088, vendor=187236352))
        self.assertEqual(summaries["system"][1],
                         "555451983d881d15e1878ebf15af975616c1eb50d3c21a4da9fae12dadf1904a")
        self.assertNotIn("userdata", update(self.api, self.stock, self.stock).counts)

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
