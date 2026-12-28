"""Rebuild only the Android animation files in the pinned raw product EROFS."""
import argparse
from dataclasses import replace
import os
from pathlib import Path
import stat
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from haretic.branding import boot
from haretic.increments.erofs import rebuild as fs

STOCK = '86c4f13f77ae0b05fa8745d8562489a484766fd457052a533b8bdbf2490df382'
MOVIE = 'media/bootanimation.zip'
DARK = 'media/bootanimation-dark.zip'
STILL = 'media/shutdownanimation.zip'


def stage(entries, files, directory, movie, png):
    original = entries[MOVIE]
    fs.check(stat.S_ISREG(original.mode) and entries[DARK].link == 'bootanimation.zip'
             and STILL not in entries, 'unexpected stock media layout')
    fs.check(png.stat().st_size <= 512 << 10, 'oversized still')
    boot.build(directory, image=png, movie=movie)
    for name in (MOVIE, STILL):
        path = directory / Path(name).name
        files[name] = path
        entries[name] = replace(original, size=path.stat().st_size)


def build(source, output, movie, png):
    fs.check(os.geteuid() != 0 and not output.exists(), 'use unprivileged, fresh output')
    fs.check(source.stat().st_size == 698073088 and fs.digest(source).hex() == STOCK,
             'unexpected raw product')
    entries, epoch, fsid = fs.inventory(source)
    with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
        tmp = Path(scratch)
        files = fs.extract(source, tmp / 'original', entries)
        props = files['etc/build.prop'].read_bytes()
        fs.check(b'bootanim.file' not in props, 'custom animation selector')
        stage(entries, files, tmp, movie, png)
        image = tmp / 'product.erofs'
        fs.pack(image, entries, files, epoch, fsid)
        fs.check(image.stat().st_size <= source.stat().st_size, 'product grew')
        fs.check(fs.inventory(image) == (entries, epoch, fsid), 'metadata mismatch')
        verified = fs.extract(image, tmp / 'verified', entries)
        for name, path in files.items():
            fs.check(fs.digest(path) == fs.digest(verified[name]), 'content mismatch ' + name)
        os.link(image, output)
        print('PASS_HOST', len(entries), 'entries, SHA256', fs.digest(image).hex())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('source', 'output', 'movie', 'png'):
        parser.add_argument(arg, type=Path)
    build(**vars(parser.parse_args()))
