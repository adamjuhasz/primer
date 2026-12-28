"""Build the verification-only development package using Haretic's stock packer."""
import argparse
import json
import os
from pathlib import Path

from check_increment import VERSION, checked_stock, pinned_installer, require, sha, validate


def pack(folder):
    os.umask(0o077)
    api = pinned_installer()
    stock = checked_stock(api)
    recorded = json.loads((folder / 'images.json').read_text())
    images = {}
    for key, filename, _ in api.package.IMAGES:
        source = folder / filename if key in ('vbmeta', 'super') else Path(stock._file(key))
        require(sha(source) == recorded[filename])
        images[key] = str(source)
    archive = folder / api.package.file_name(VERSION, False, False)
    require(not archive.exists() and not archive.with_suffix('').exists())
    with archive.open('xb'):
        pass
    try:
        api.package.build(str(archive), images, VERSION, threads=5)
        digest = sha(archive)
        print('Built', archive.name, digest, flush=True)
        validate(archive, digest)
    except BaseException:
        archive.rename(archive.with_name(archive.name + '.incomplete'))
        raise
    (folder / 'SHA256SUMS').write_text(f'{digest}  {archive.name}\n')
    print('HOST checks passed. No device actions.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    pack(parser.parse_args().folder.resolve())
