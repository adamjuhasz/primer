from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

if __package__:
    from .rebuild import Entry, LABEL, TARGET, pack, rebuild, inventory
else:
    from rebuild import Entry, LABEL, TARGET, pack, rebuild, inventory


class RebuildTest(unittest.TestCase):
    def test_rebuild(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            image = root / 'old'
            original = root / 'jar'
            original.write_bytes(b'jar' * 10000)
            label = {LABEL: b'u:object_r:system_file:s0'}
            directory = Entry(0o40755, 0, 0, 100, label, 0)
            cap = dict(label, **{'security.capability': bytes.fromhex('01000002ff000000' + '00' * 12)})
            entries = {'.': directory, 'system': directory, 'system/framework': directory,
                       TARGET: Entry(0o100644, 0, 0, 102, label, 30000),
                       'binary': Entry(0o100750, 1000, 2000, 101, cap, 30000),
                       'link': Entry(0o120777, 0, 0, 100, label, 7, '/binary')}
            pack(image, entries, {TARGET: original, 'binary': original}, 103,
                 '11111111-1111-1111-1111-111111111111')
            self.assertEqual(inventory(image)[0], entries)
            replacement = root / 'replacement'
            replacement.write_bytes(b'new')
            rebuild(image, replacement, root / 'rebuilt')
            with self.assertRaisesRegex(ValueError, 'identical'):
                rebuild(image, original, root / 'unchanged')
            with self.assertRaisesRegex(ValueError, 'fresh output'):
                rebuild(image, replacement, image)

            def strip_capability(output, metadata, files, epoch, fsid):
                modified = dict(metadata, binary=replace(metadata['binary'], attrs=label))
                pack(output, modified, files, epoch, fsid)

            def damage_payload(output, metadata, files, epoch, fsid):
                damaged = root / 'damaged'
                damaged.write_bytes(b'x' * 30000)
                pack(output, metadata, dict(files, binary=damaged), epoch, fsid)

            for invalid, reason in [(strip_capability, 'metadata changed binary'),
                                    (damage_payload, 'content changed binary')]:
                with patch.dict(rebuild.__globals__, pack=invalid):
                    with self.assertRaisesRegex(ValueError, reason):
                        rebuild(image, replacement, root / 'invalid')
                self.assertFalse((root / 'invalid').exists())


if __name__ == '__main__':
    unittest.main()
