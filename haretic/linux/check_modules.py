"""Inspect a kernel experiment archive in memory. Never extract files or stage a build."""
import argparse
import gzip
import hashlib
import io
from pathlib import Path
import struct
import tarfile
import zlib

if __package__:
    from .check_kernel import VERSION, read, require
else:
    from check_kernel import VERSION, read, require

# The pinned kernel produces these paths. Only the diagnostic probe is filtered
# by the upstream board, even when optional Android products are omitted.
PATHS = (
    'drivers/gpu/img-rogue-mtk/pvrsrvkm.ko',
    'drivers/staging/mtk-ccci/mtk-ccci.ko',
    'drivers/staging/mtk-ccci/r1-md-probe.ko',
    'drivers/staging/mtk-connectivity/bt/btmtk_wmt.ko',
    'drivers/staging/mtk-connectivity/btif/mtk_btif_drv.ko',
    'drivers/staging/mtk-connectivity/gen4m/wlan_drv_gen4m.ko',
    'drivers/staging/mtk-connectivity/gps/gps_drv.ko',
    'drivers/staging/mtk-connectivity/wlan_adaptor/wmt_chrdev_wifi.ko',
    'drivers/staging/mtk-connectivity/wmt/wmt_drv.ko',
    'fs/pstore/pstore_blk.ko', 'fs/pstore/pstore_zone.ko', 'lib/crc/crc8.ko',
    'sound/soc/codecs/snd-soc-aw87390.ko', 'sound/soc/codecs/snd-soc-aw88395-lib.ko',
)
VERMAGIC = VERSION + ' SMP preempt mod_unload aarch64'


def metadata(data, name):
    require(data[:7] == b'\x7fELF\x02\x01\x01' and struct.unpack_from('<HH', data, 16) == (1, 183),
            f'{name}: expected ARM64 relocatable ELF')
    start, = struct.unpack_from('<Q', data, 40)
    size, count, names = struct.unpack_from('<HHH', data, 58)
    require(size == 64 and names < count <= 4096 and start + count * size <= len(data),
            f'{name}: invalid ELF sections')

    def section(index):
        offset, length = struct.unpack_from('<QQ', data, start + index * size + 24)
        require(length <= 1 << 20 and offset + length <= len(data), f'{name}: invalid section bounds')
        return data[offset:offset + length]

    strings = section(names)
    info = None
    for index in range(count):
        offset, = struct.unpack_from('<I', data, start + index * size)
        if strings[offset:offset + 9] == b'.modinfo\0':
            require(info is None, f'{name}: duplicate .modinfo')
            info = section(index)
    require(info and info.endswith(b'\0'), f'{name}: missing .modinfo')
    fields = {}
    for item in info.split(b'\0'):
        key, _, value = item.partition(b'=')
        if key in (b'name', b'vermagic', b'depends'):
            require(key not in fields, f'{name}: duplicate metadata')
            fields[key] = value.decode('ascii')
    require(fields.get(b'name') == name.replace('-', '_') and fields.get(b'vermagic') == VERMAGIC
            and b'depends' in fields, f'{name}: module identity or version mismatch')
    return fields[b'depends']


def inspect_archive(data):
    # Only ordinary, explicitly named tar entries are valid. Reject links and
    # extension headers before reading their payloads, and bound expanded size.
    inventory = {}
    remaining = 256 << 20
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as archive:
        while True:
            block = archive.read(512)
            if block == bytes(512):
                tail = archive.read(10241)
                require(512 <= len(tail) <= 10240 and not any(tail), 'invalid tar trailer')
                break
            entry = tarfile.TarInfo.frombuf(block, 'ascii', 'strict')
            path = entry.name.removeprefix('./')
            require(entry.type in (tarfile.REGTYPE, tarfile.AREGTYPE)
                    and path in PATHS and path not in inventory, f'unexpected module {entry.name}')
            require(0 < entry.size <= min(128 << 20, remaining), 'invalid module size')
            remaining -= entry.size
            payload = archive.read(entry.size)
            require(len(payload) == entry.size and not any(archive.read(-entry.size % 512)),
                    'truncated module or invalid padding')
            inventory[path] = metadata(payload, Path(path).stem)
    require(set(inventory) == set(PATHS), 'incomplete module archive')
    names = {Path(path).stem for path in inventory}
    for path, dependencies in inventory.items():
        require(not dependencies or set(dependencies.split(',')) <= names, f'{path}: missing dependency')
    return inventory


def inspect(directory):
    sums = read(directory / 'SHA256SUMS', 65536).decode('ascii').splitlines()
    checked = {}
    for name in ('Image.gz', 'kernel.config', 'mt6765-rabbit-r1.dtb', 'modules.tar.gz',
                 'modules.list', 'modules.info', 'modules.order'):
        data = read(directory / name, 128 << 20)
        digest = hashlib.sha256(data).hexdigest()
        require(sums.count(f'{digest}  {name}') == 1, f'{name}: SHA256SUMS mismatch')
        checked[name] = data
    inventory = inspect_archive(checked['modules.tar.gz'])
    require(checked['modules.list'].decode().splitlines() == ['./' + path for path in PATHS],
            'modules.list mismatch')
    require(checked['modules.info'].decode().splitlines() == [
        f'./{path} {inventory[path]} {VERMAGIC}' for path in PATHS], 'modules.info mismatch')
    order = checked['modules.order'].decode().splitlines()
    require(sorted(order) == [path[:-3] + '.o' for path in PATHS], 'modules.order mismatch')
    return inventory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    try:
        inventory = inspect(args.directory)
    except (OSError, EOFError, ValueError, struct.error, tarfile.HeaderError, zlib.error) as exc:
        parser.error(str(exc))
    print(f'PASS {len(inventory)} ARM64 modules, metadata, dependencies and artifact checksums')
    print('Upstream board filters r1-md-probe.ko. No files staged.')


if __name__ == '__main__':
    main()
