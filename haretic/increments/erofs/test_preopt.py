"""HOST checks without EROFS tools, Android SDK, private images or devices."""
from pathlib import Path
from contextlib import redirect_stdout
import io
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile
import zlib

if __package__:
    from . import rebuild as fs
else:
    import rebuild as fs


def fixture(root):
    jar, profile = root / 'services.jar', root / 'services.jar.prof'
    records = struct.pack('<H', 3)
    checksum = 1
    with zipfile.ZipFile(jar, 'w') as archive:
        for i, name in enumerate(('classes.dex', 'classes2.dex', 'classes3.dex')):
            dex = bytearray(112)
            dex[:8] = b'dex\n039\0'
            struct.pack_into('<3I', dex, 32, len(dex), 112, 0x12345678)
            struct.pack_into('<I20xI', dex, 64, 8 + i, 16 + i)
            struct.pack_into('<I', dex, 8, zlib.adler32(dex[12:]))
            archive.writestr(name, dex)
            key = b'services.jar' + (b'!' + name.encode() if i else b'')
            crc = zlib.crc32(dex)
            checksum ^= crc
            records += struct.pack('<IIIH', crc, 8 + i, 16 + i, len(key)) + key
    header = b'pro\0' b'015\0' + struct.pack('<I', 4)
    body = b''
    for i, plain in enumerate((records, b'\0\0', bytes(4), struct.pack('<HIH', 0, 2, 0))):
        payload = zlib.compress(plain) if i else plain
        header += struct.pack('<4I', i, 76 + len(body), len(payload), len(plain) if i else 0)
        body += payload
    profile.write_bytes(header + body)
    return jar, profile, checksum


class PreoptTest(unittest.TestCase):
    def test_profile_binding(self):
        with TemporaryDirectory() as d:
            jar, profile, checksum = fixture(Path(d))
            self.assertEqual(fs.validate_profile(jar, profile), checksum)
            good = profile.read_bytes()
            # Header, section offset, expansion bound, DEX count, CRC, type count,
            # method count, multidex key and compressed payload.
            for index in (4, 16, 43, 76, 78, 82, 86, 92, len(good) - 1):
                with self.subTest(index=index):
                    bad = bytearray(good)
                    bad[index] ^= 1
                    profile.write_bytes(bad)
                    with self.assertRaises(ValueError):
                        fs.validate_profile(jar, profile)
            profile.write_bytes(good + b'x')
            with self.assertRaisesRegex(ValueError, 'trailing'):
                fs.validate_profile(jar, profile)
            profile.write_bytes(good)
            with zipfile.ZipFile(jar, 'a') as archive:
                archive.writestr('classes4.dex', b'extra')
            with self.assertRaisesRegex(ValueError, 'JAR'):
                fs.validate_profile(jar, profile)

    def test_dependency_scope(self):
        paths = fs.stock_preopt()
        stems = {p[:-5] for p in paths if p.endswith('.odex')}
        self.assertEqual(len(stems), 27)
        self.assertEqual({p[:-5] for p in paths if p.endswith('.vdex')}, stems)
        self.assertEqual(sum(p.endswith('.art') for p in paths), 5)
        self.assertEqual(sum(p.startswith(fs.OAT + 'apex@') for p in stems), 25)
        self.assertTrue({fs.OAT + 'services', fs.OAT + 'org.lineageos.platform'} <= stems)
        with TemporaryDirectory() as d:
            root = Path(d)
            direct, dependent = root / 'direct', root / 'dependent'
            direct.write_bytes(b'PCL[]')
            dependent.write_bytes(b'PCL[/system/framework/services.jar*3483064699]')
            files = {p: dependent if p.endswith('.odex') and p != fs.OAT + 'services.odex'
                     else direct for p in paths}
            synthetic = {p: fs.digest(f).hex() for p, f in files.items()}
            with patch.object(fs, 'stock_preopt', return_value=synthetic):
                self.assertEqual(fs.verify_preopt(files), synthetic)
                with self.assertRaisesRegex(ValueError, 'contexts'):
                    fs.verify_preopt(dict(files, **{'extra.odex': dependent}))
                missing = files.pop(fs.OAT + 'services.vdex')
                with self.assertRaisesRegex(ValueError, 'mismatch'):
                    fs.verify_preopt(files)
                files[fs.OAT + 'services.vdex'] = missing
                direct.write_bytes(b'changed')
                with self.assertRaisesRegex(ValueError, 'mismatch'):
                    fs.verify_preopt(files)

    def test_refuse_unpinned_or_unpaired(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            jar, profile, _ = fixture(root)
            with self.assertRaisesRegex(ValueError, 'pinned stock'):
                fs.rebuild(jar, jar, root / 'output', profile)
            with patch.object(fs, 'inventory', return_value=({fs.PROFILE: None}, 0, None)):
                with self.assertRaisesRegex(ValueError, 'matching profile'):
                    fs.rebuild(jar, jar, root / 'output')
            self.assertFalse((root / 'output').exists())

    def test_only_reviewed_delta_survives_pack(self):
        # Simulate the Linux EROFS boundary. test_rebuild.py exercises the real tools.
        with TemporaryDirectory() as d:
            root = Path(d)
            jar, profile, checksum = fixture(root)
            stock = root / 'stock'
            stock.write_bytes(b'stock')
            retained = {fs.TARGET, fs.PROFILE, fs.OAT + 'com.android.location.provider.odex'}
            omit = fs.stock_preopt()
            original = {path: stock for path in retained | omit.keys()}
            entry = fs.Entry(0o100644, 0, 0, 10, {fs.LABEL: b'u:object_r:system_file:s0'}, 5)
            packed, payloads = {}, {}

            def inventory(path):
                return (dict.fromkeys(original, entry) if path == stock else packed), 10, 'id'

            def pack(path, entries, files, epoch, fsid):
                packed.update(entries)
                payloads.update(files)
                self.assertEqual(set(entries), retained)
                self.assertEqual(set(files), retained)
                self.assertEqual(files[fs.TARGET], jar)
                self.assertEqual(files[fs.PROFILE], profile)
                path.write_bytes(b'packed')

            trace = io.StringIO()
            with patch.object(fs, 'STOCK', {5: fs.digest(stock).hex()}), \
                    patch.object(fs, 'inventory', inventory), patch.object(fs, 'pack', pack), \
                    patch.object(fs, 'extract', side_effect=[original.copy(), payloads]), \
                    patch.object(fs, 'validate_profile', side_effect=[fs.STOCK_CHECKSUM, checksum]), \
                    patch.object(fs, 'verify_preopt', return_value=omit), redirect_stdout(trace):
                fs.rebuild(stock, jar, root / 'output', profile)
            self.assertEqual((root / 'output').read_bytes(), b'packed')
            self.assertEqual(trace.getvalue().count('OMIT '), 59)
            self.assertEqual(trace.getvalue().count('REPLACE '), 2)


if __name__ == '__main__':
    unittest.main()
