"""Validate the supplied boot animation and build its matching still shutdown screen."""
from pathlib import Path
import shutil
import subprocess
import sys
import struct
import zipfile

HERE = Path(__file__).resolve().parent
# The standalone source bundle places the picture next to branding/.
SOURCE = HERE.parent / "Primer-Boot.png"
if not SOURCE.is_file():
    SOURCE = HERE.parents[1] / "Primer-Boot.png"
MOVIE = SOURCE.with_name("bootanimation.zip")
MOVIE_DESC = b"480 640 30\nc 1 0 part0\np 0 36 part1\nc 1 0 part2\n"
DESC = b"480 640 10\np 0 0 part0 #000000\n"


def validate_still(payload, png):
    """Reject audio, extra frames, compressed ZIP members or a different canvas."""
    if png[:8] != b"\x89PNG\r\n\x1a\n" or png[16:24] != struct.pack(">II", 480, 640):
        raise ValueError("Unexpected Primer dimensions")
    with zipfile.ZipFile(payload) as archive:
        if (archive.namelist() != ["desc.txt", "part0/0000.png"]
                or any(e.compress_type != zipfile.ZIP_STORED for e in archive.infolist())
                or archive.read("desc.txt") != DESC or archive.read("part0/0000.png") != png):
            raise ValueError("Expected one silent, uncompressed Primer frame")


def validate_movie(payload, png):
    frames = [f"part{part}/{index:04}.png" for part, count in enumerate((74, 36, 1))
              for index in range(count)]
    with zipfile.ZipFile(payload) as archive:
        if (archive.namelist() != ["desc.txt", *frames]
                or any(e.compress_type != zipfile.ZIP_STORED or e.file_size > 512 * 1024
                       for e in archive.infolist())
                or archive.read("desc.txt") != MOVIE_DESC
                or archive.read(frames[-1]) != png):
            raise ValueError("Expected the supplied silent Primer animation and matching last frame")
        for name in frames:
            header = archive.read(name)[:26]
            if (header[:8] != b"\x89PNG\r\n\x1a\n" or
                    header[16:] != struct.pack(">IIBB", 480, 640, 8, 2)):
                raise ValueError(f"Expected opaque 480x640 RGB frame in {name}")


def build(folder, image=SOURCE, movie=MOVIE):
    if movie.stat().st_size > 8 << 20:
        raise ValueError("Boot animation too large")
    png = image.read_bytes()
    validate_movie(movie, png)
    shutil.copyfile(movie, folder / "bootanimation.zip")
    subprocess.run(["java", "-Djava.awt.headless=true", HERE / "BootPixels.java",
                    folder / "bootanimation.zip", folder / "primer.rgb"], check=True)
    with zipfile.ZipFile(folder / "shutdownanimation.zip", "w") as z:
        for name, data in (("desc.txt", DESC), ("part0/0000.png", png)):
            z.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_STORED)
    validate_still(folder / "shutdownanimation.zip", png)


if __name__ == "__main__":
    build(Path(sys.argv[1]))
