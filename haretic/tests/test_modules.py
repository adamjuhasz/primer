"""Exercise rejection paths without extracting a module or writing an archive."""
import gzip
import tarfile
import unittest

from haretic.linux import check_modules


class ModuleTest(unittest.TestCase):
    def test_reject_invalid_entries(self):
        for name, kind in (
            ('../pvrsrvkm.ko', tarfile.REGTYPE),
            (check_modules.PATHS[0], tarfile.SYMTYPE),
            (check_modules.PATHS[0], tarfile.LNKTYPE),
            ('extra.ko', tarfile.REGTYPE),
        ):
            with self.subTest(name=name, kind=kind):
                entry = tarfile.TarInfo(name)
                entry.type = kind
                with self.assertRaisesRegex(ValueError, 'unexpected module'):
                    check_modules.inspect_archive(gzip.compress(entry.tobuf() + bytes(1024)))

    def test_reject_missing_or_invalid_payload(self):
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            check_modules.inspect_archive(gzip.compress(bytes(1024)))
        with self.assertRaisesRegex(ValueError, 'ARM64'):
            check_modules.metadata(b'not ELF', 'crc8')
        entry = tarfile.TarInfo(check_modules.PATHS[0])
        entry.size = (128 << 20) + 1
        with self.assertRaisesRegex(ValueError, 'module size'):
            check_modules.inspect_archive(gzip.compress(entry.tobuf() + bytes(1024)))

    def test_reject_bad_trailer(self):
        with self.assertRaisesRegex(ValueError, 'trailer'):
            check_modules.inspect_archive(gzip.compress(bytes(1024) + b'extra'))


if __name__ == '__main__':
    unittest.main()
