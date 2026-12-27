import io
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile, ZIP_DEFLATED

from haretic.branding import boot


class AndroidArtwork(unittest.TestCase):
    def test_silent_primer(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            boot.build(folder)
            png = boot.SOURCE.read_bytes()
            self.assertEqual(boot.MOVIE.read_bytes(), (folder / "bootanimation.zip").read_bytes())
            self.assertEqual((folder / "primer.rgb").stat().st_size, 480 * 640 * 3)
            with self.assertRaises(ValueError):
                boot.validate_movie(folder / "bootanimation.zip", png + b"extra")
            with self.assertRaises(ValueError):
                boot.validate_movie(folder / "shutdownanimation.zip", png)
            with self.assertRaises(ValueError):
                boot.validate_still(folder / "bootanimation.zip", png)
            for compression, name in ((ZIP_DEFLATED, "part0/0000.png"), (0, "part0/audio.wav")):
                stream = io.BytesIO()
                with ZipFile(stream, "w", compression=compression) as z:
                    z.writestr("desc.txt", boot.DESC)
                    z.writestr(name, png)
                with self.assertRaises(ValueError):
                    boot.validate_still(stream, png)
