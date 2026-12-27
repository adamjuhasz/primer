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
            with self.assertRaises(ValueError):
                boot.validate(folder / "bootanimation.zip", png + b"extra")
            for compression, name in ((ZIP_DEFLATED, "part0/0000.png"), (0, "part0/audio.wav")):
                stream = io.BytesIO()
                with ZipFile(stream, "w", compression=compression) as z:
                    z.writestr("desc.txt", boot.DESC)
                    z.writestr(name, png)
                with self.assertRaises(ValueError):
                    boot.validate(stream, png)
