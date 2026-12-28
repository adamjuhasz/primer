import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if __package__:
    from . import product
else:
    import product


class Artwork(unittest.TestCase):
    def test_layout(self):
        entry = product.fs.Entry(0o100644, 0, 0, 1, {'security.selinux': b'label'}, 7)
        link = product.replace(entry, mode=0o120777, link='bootanimation.zip')
        entries = {product.MOVIE: entry, product.DARK: link, 'other': entry}
        files = {'other': Path('other')}
        with tempfile.TemporaryDirectory() as tmp, patch.object(product.boot, 'build'):
            folder = Path(tmp)
            (folder / 'bootanimation.zip').write_bytes(b'movie')
            (folder / 'shutdownanimation.zip').write_bytes(b'last')
            args = (entries, files, folder, folder / 'movie', folder / 'shutdownanimation.zip')
            product.stage(*args)
            self.assertEqual(entries, {product.MOVIE: product.replace(entry, size=5),
                                       product.STILL: product.replace(entry, size=4),
                                       product.DARK: link, 'other': entry})
            self.assertEqual(files['other'], Path('other'))
            with self.assertRaises(ValueError):
                product.stage(*args)
            del entries[product.STILL]
            entries[product.DARK] = entry
            with self.assertRaises(ValueError):
                product.stage(*args)


if __name__ == '__main__':
    unittest.main()
