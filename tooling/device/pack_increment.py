"""Build a reviewed development update using Haretic's stock packer."""
import argparse
import json
import os
from pathlib import Path
from types import SimpleNamespace

from check_increment import VERSIONS, checked_stock, inspect_super, pinned_installer, require, reviewed, sha, validate


def pack(folder, stage=1, system_sha256=None):
    os.umask(0o077)
    expected = reviewed(stage, system_sha256)
    version = VERSIONS[stage]
    api = pinned_installer()
    stock = checked_stock(api)
    recorded = json.loads((folder / 'images.json').read_text())
    require(set(recorded) == {filename for _, filename, _ in api.package.IMAGES})
    images = {}
    for key, filename, _ in api.package.IMAGES:
        source = folder / filename if key in ('vbmeta', 'super') else Path(stock._file(key))
        require(source.is_file() and not source.is_symlink() and sha(source) == recorded[filename])
        images[key] = str(source)
    archive = folder / api.package.file_name(version, False, False)
    match = api.package.NAME.fullmatch(archive.name)
    require(match and match['version'] == version)
    if stage >= 4:
        meta = Path(images['vbmeta'])
        require(meta.stat().st_size == 65536)
        props, _ = api.flow.avb_parse(meta.read_bytes())
        require(props.get('com.haretic.version') == version)
    receipt = folder / 'SHA256SUMS'
    incomplete = archive.with_name(archive.name + '.incomplete')
    if stage >= 5:
        # The stock packer opens .part for writing before renaming it.
        for path in (receipt, archive.with_name(archive.name + '.part'), incomplete):
            require(not path.exists() and not path.is_symlink())
        # Validate the actual payload before creating an archive or replacing its receipt.
        source = SimpleNamespace(read=lambda key: Path(images[key]).read_bytes(),
                                 open=lambda key: Path(images[key]).open("rb"))
        _, partitions = inspect_super(api, source)
        require(partitions["system"][1] == expected["system"])
        if stage >= 6:
            require(partitions["product"][1] == expected["product"])
    require(not archive.exists() and not archive.with_suffix('').exists())
    with archive.open('xb'):
        pass
    try:
        api.package.build(str(archive), images, version, threads=5)
        digest = sha(archive)
        print('Built', archive.name, digest, flush=True)
        validate(archive, digest, stage, system_sha256)
    except BaseException:
        archive.rename(incomplete)
        raise
    with receipt.open('x' if stage >= 5 else 'w') as output:
        output.write(f'{digest}  {archive.name}\n')
    print('HOST checks passed. No device actions.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--stage', type=int, choices=VERSIONS, default=1)
    parser.add_argument('--system-sha256')
    args = parser.parse_args()
    pack(args.folder.resolve(), args.stage, args.system_sha256)
