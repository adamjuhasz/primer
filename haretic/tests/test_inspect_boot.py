import gzip
import struct
import unittest
import zlib

from haretic.linux import inspect_boot as boot
from haretic.tests.test_kernel import dtb, image


def table(raw, codec=0):
    payload = (raw, zlib.compress(raw), gzip.compress(raw))[codec]
    return (struct.pack('>8I', 0xd7b7ab1e, 64 + len(payload), 32, 32, 1, 32, 2048, int(bool(codec)))
            + struct.pack('>8I', len(payload), 64, 9, 1, codec, 0, 0, 0) + payload)


def fixture(config=b'CONFIG_BATTERY_MT6357_R1_SOC=y\n'):
    kernel = gzip.compress(image(config))
    ramdisk = b'\x02\x21\x4c\x18'
    tree = table(dtb())
    header = bytearray(boot.PAGE)
    struct.pack_into('<8s10I', header, 0, b'ANDROID!', len(kernel), 0x40080000, len(ramdisk),
                     0x51b00000, 0, 0, 0x47880000, boot.PAGE, 2, 0)
    struct.pack_into('<IQIIQ', header, 1632, 0, 0, 1660, len(tree), 0x47880000)
    return bytes(header) + kernel.ljust(boot.PAGE, b'\0') + ramdisk.ljust(boot.PAGE, b'\0') + tree


def vbmeta_fixture(fec_part=b'system'):
    # Synthetic layout for parsing only. Include a non-tree descriptor.
    descriptors = struct.pack('>QQ', 2, 8) + bytes(8)
    for part in (b'product', b'system', b'system_ext', b'vendor'):
        fec_size = 4096 if part == fec_part else 0
        tree = struct.pack('>IQQQIIIQQ32sIIII60x', 1, 4096, 4096, 4096, 4096, 4096,
                           2 if fec_size else 0, 8192 if fec_size else 0, fec_size,
                           b'sha256', len(part), 0, 32, 0) + part + bytes(32)
        tree += bytes(-len(tree) % 8)
        descriptors += struct.pack('>QQ', 1, len(tree)) + tree
    data = bytearray(256 + 64 + 32) + descriptors
    struct.pack_into('>4sIIQQ', data, 0, b'AVB0', 1, 0, 64, len(descriptors) + 32)
    struct.pack_into('>QQ', data, 96, 32, len(descriptors))
    return data


class BootTest(unittest.TestCase):
    def test_first_stage_verity(self):
        base = b'CONFIG_DM_VERITY=y\n'
        boot.check_primer_verity(fixture(base), vbmeta_fixture(None))
        boot.check_primer_verity(fixture(base + b'CONFIG_DM_VERITY_FEC=y\n'), vbmeta_fixture())
        for setting in (b'# CONFIG_DM_VERITY_FEC is not set\n', b'CONFIG_DM_VERITY_FEC=m\n', b''):
            with self.assertRaisesRegex(ValueError, 'CONFIG_DM_VERITY_FEC for system_ext'):
                boot.check_primer_verity(fixture(base + setting), vbmeta_fixture(b'system_ext'))
        with self.assertRaisesRegex(ValueError, 'built-in dm-verity'):
            boot.check_primer_verity(fixture(), vbmeta_fixture())

    def test_verity_metadata_bounds(self):
        first_tree = 256 + 64 + 32 + 24
        for index in (0, 19, 27, 103, 111, 120, first_tree + 15, first_tree + 104):
            bad = vbmeta_fixture()
            bad[index] ^= 1
            with self.subTest(index=index), self.assertRaises(ValueError):
                boot.check_primer_verity(fixture(b'CONFIG_DM_VERITY=y\nCONFIG_DM_VERITY_FEC=y\n'), bad)

    def test_sections(self):
        kernel, ramdisk, tree, _ = boot.sections(fixture())
        self.assertEqual(boot.compression(ramdisk), 'lz4-legacy')
        self.assertEqual(boot.kernel_info(kernel)[1], 'y')
        self.assertEqual(boot.inspect_table(tree, dtb())[2], [(9, 1, 'raw', True)])
        for offset in (0, 12, 36, 40, 1644, 1652):
            corrupt = bytearray(fixture())
            corrupt[offset] ^= 1
            with self.assertRaises(ValueError):
                boot.sections(corrupt)
        with self.assertRaises(ValueError):
            boot.sections(fixture()[:-1])

    def test_table(self):
        for codec in (0, 1, 2):
            self.assertTrue(boot.inspect_table(table(dtb(), codec), dtb())[2][0][-1])
        self.assertFalse(boot.inspect_table(table(dtb()), b'other')[2][0][-1])
        for offset in (0, 4, 16, 32, 36):
            corrupt = bytearray(table(dtb()))
            corrupt[offset] ^= 1
            with self.assertRaises(ValueError):
                boot.inspect_table(corrupt, dtb())
        with self.assertRaises(ValueError):
            boot.inspect_table(table(dtb().replace(b'rabbit,r1\0', b'rabbit,r2\0')), dtb())

    def test_kernel(self):
        for config, expected in ((b'# CONFIG_BATTERY_MT6357_R1_SOC is not set\n', 'n'),
                                 (b'other', 'absent')):
            self.assertEqual(boot.kernel_info(image(config))[1], expected)
        for bad in (image(b'config').replace(b'IKCFG_ED', b'IKCFG_XX'),
                    image(b'CONFIG_BATTERY_MT6357_R1_SOC=y\n' * 2),
                    gzip.compress(image(b'config')) + b'extra'):
            with self.assertRaises(ValueError):
                boot.kernel_info(bad)
        with self.assertRaises(ValueError):
            boot.expand(gzip.compress(bytes(4096)), 1024)


if __name__ == '__main__':
    unittest.main()
