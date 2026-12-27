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


def fixture():
    kernel = gzip.compress(image(b'CONFIG_BATTERY_MT6357_R1_SOC=y\n'))
    ramdisk = b'\x02\x21\x4c\x18'
    tree = table(dtb())
    header = bytearray(boot.PAGE)
    struct.pack_into('<8s10I', header, 0, b'ANDROID!', len(kernel), 0x40080000, len(ramdisk),
                     0x51b00000, 0, 0, 0x47880000, boot.PAGE, 2, 0)
    struct.pack_into('<IQIIQ', header, 1632, 0, 0, 1660, len(tree), 0x47880000)
    return bytes(header) + kernel.ljust(boot.PAGE, b'\0') + ramdisk.ljust(boot.PAGE, b'\0') + tree


class BootTest(unittest.TestCase):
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
