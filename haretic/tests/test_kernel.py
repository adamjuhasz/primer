import gzip
import struct
import unittest
from unittest.mock import patch

from haretic.linux import check_kernel as kernel


def image(config):
    header = bytearray(64)
    struct.pack_into('<Q', header, 16, 4096)
    header[56:60] = b'ARMd'
    return (header + b'Linux version ' + kernel.VERSION.encode() + b' '
            + b'IKCFG_ST' + gzip.compress(config) + b'IKCFG_ED')


def dtb():
    names = b'compatible\0status\0type\0temperature\0'
    structure = bytearray()

    def token(value):
        structure.extend(struct.pack('>I', value))

    def field(value):
        structure.extend(value)
        structure.extend(bytes(-len(value) % 4))

    def prop(name, value):
        token(3)
        token(len(value))
        token(names.index(name + b'\0'))
        field(value)

    token(1)
    field(b'\0')
    prop(b'compatible', b'rabbit,r1\0mediatek,mt6765\0')
    for device in (b'mediatek,mt6765-wdt', b'mediatek,mt6765-thermal', b'mediatek,mt6765-spm-sleep',
                   b'mediatek,mt6357-gauge', b'mediatek,mt6370-charger', b'rabbit,r1-charging-policy',
                   b'ocs,och1970'):
        token(1)
        field(device + b'\0')
        prop(b'compatible', device + b'\0')
        prop(b'status', b'okay\0')
        token(2)
    for name in (b'thermal-zones', b'soc', b'trips', b'trip'):
        token(1)
        field(name + b'\0')
    prop(b'type', b'critical\0')
    prop(b'temperature', struct.pack('>I', 95000))
    for _ in range(5):
        token(2)
    token(9)
    strings = 56 + len(structure)
    return (struct.pack('>10I', 0xd00dfeed, strings + len(names), 56, strings, 40,
                        17, 16, 0, len(names), len(structure)) + bytes(16) + structure + names)


class KernelTest(unittest.TestCase):
    def test_config(self):
        config = (b'# Linux/arm64 7.3.10 Kernel Configuration\n'
                  b'CONFIG_LOCALVERSION="-android17-0-r1-itskenny0"\n'
                  + b''.join(b'CONFIG_' + key.encode() + b'=y\n' for key in kernel.FEATURES)
                  + b''.join(b'CONFIG_' + key.encode() + b'=m\n' for key in kernel.MODULES))
        kernel.check_config(config)
        for key in kernel.MODULES:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                kernel.check_config(config.replace(f'CONFIG_{key}=m\n'.encode(), b''))
        for key in kernel.FEATURES:
            with self.subTest(key=key), self.assertRaises(ValueError):
                kernel.check_config(config.replace(key.encode() + b'=y\n', key.encode() + b'=n\n'))
        with self.assertRaises(ValueError):
            kernel.check_config(config + b'# CONFIG_WATCHDOG is not set\n')

    def test_image(self):
        raw = image(b'config')
        compressed = gzip.compress(raw)
        self.assertEqual(kernel.check_image(compressed, b'config'), len(raw))
        for bad in (compressed[:-1], compressed + compressed, compressed + b'x',
                    gzip.compress(raw.replace(b'ARMd', b'ARMx')),
                    gzip.compress(raw.replace(b'IKCFG_ED', b'IKCFG_XX')),
                    gzip.compress(raw.replace(b'Linux version', b'Other version')),
                    gzip.compress(raw + bytes(4096))):
            with self.assertRaises(ValueError):
                kernel.check_image(bad, b'config')
        with self.assertRaises(ValueError):
            kernel.check_image(compressed, b'other')
        with patch.object(kernel, 'LIMIT', 1024), self.assertRaisesRegex(ValueError, 'expanded'):
            kernel.check_image(gzip.compress(bytes(4096)), b'config')

    def test_dtb(self):
        raw = dtb()
        kernel.check_dtb(raw)
        for bad in (raw[:-1], raw + b'x', raw.replace(b'rabbit,r1\0', b'rabbit,r2\0'),
                    raw.replace(b'okay\0', b'fail\0', 1), raw.replace(b'critical\0', b'passive!\0'),
                    raw.replace(b'mediatek,mt6370-charger', b'mediatek,mt6370-chargex')):
            with self.assertRaises(ValueError):
                kernel.check_dtb(bad)


if __name__ == '__main__':
    unittest.main()
