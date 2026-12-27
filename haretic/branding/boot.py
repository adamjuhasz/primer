"""Generate the silent single-frame Android boot archive from Primer-Boot.png."""
from pathlib import Path
import subprocess
import sys
import struct
import zipfile

HERE = Path(__file__).resolve().parent
# The standalone source bundle places the picture next to branding/.
SOURCE = HERE.parent / "Primer-Boot.png"
if not SOURCE.is_file():
    SOURCE = HERE.parents[1] / "Primer-Boot.png"
DESC = b"480 640 10\np 0 0 part0 #000000\n"


def validate(payload, png):
    """Reject audio, extra frames, compressed ZIP members or a different canvas."""
    if png[:8] != b"\x89PNG\r\n\x1a\n" or png[16:24] != struct.pack(">II", 480, 640):
        raise ValueError("Unexpected Primer dimensions")
    with zipfile.ZipFile(payload) as archive:
        if (archive.namelist() != ["desc.txt", "part0/0000.png"]
                or any(e.compress_type != zipfile.ZIP_STORED for e in archive.infolist())
                or archive.read("desc.txt") != DESC or archive.read("part0/0000.png") != png):
            raise ValueError("Expected one silent, uncompressed Primer frame")


def build(folder, image=SOURCE):
    png = image.read_bytes()
    subprocess.run(["java", "-Djava.awt.headless=true", HERE / "BootPixels.java",
                    image, folder / "primer.rgb"], check=True)
    with zipfile.ZipFile(folder / "bootanimation.zip", "w") as z:
        for name, data in (("desc.txt", DESC), ("part0/0000.png", png)):
            z.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_STORED)

    validate(folder / "bootanimation.zip", png)


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else SOURCE)
