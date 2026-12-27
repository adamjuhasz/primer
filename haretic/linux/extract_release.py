"""Extract only the pinned release's DT table and vendor_a into a new directory."""
import argparse
import hashlib
import os
from pathlib import Path
import stat
import struct
import tempfile

if __package__:
    from .check_kernel import read, require
    from .inspect_boot import sections
else:
    from check_kernel import read, require
    from inspect_boot import sections

BOOT = 'bd1fd1623fd92714a649e01199cba11b4b63795cba4e6aa2bc65ebb5b0da1dee'
DTBO = 'de91deb66ca18aada0e3fd1ad3766cc7d3e96c578cd02c35e9d88bffa815be2e'
VENDOR = 'b64c05caf66d1d45a079b48033ca16c30f6deb7d3f3af82c9308c07771f8b9c9'
TABLE = 'e41c298d9d5d29842c8024223014b7f4b96a8229f48bd051767453f0592b046e'


def verify(data, expected, name):
    require(hashlib.sha256(data).hexdigest() == expected, f'{name}: SHA256 mismatch')


def at(stream, offset, size):
    stream.seek(offset)
    data = stream.read(size)
    require(len(data) == size, 'truncated super image')
    return data


def vendor_extent(stream):
    """Read primary liblp geometry and slot zero. Reject unsupported layouts."""
    size = os.fstat(stream.fileno()).st_size
    geometry = at(stream, 4096, 52)
    magic, length, digest, maximum, slots, block = struct.unpack('<II32sIII', geometry)
    require(magic == 0x616c4467 and length == 52 and 4096 <= maximum <= 1 << 20
            and maximum % 512 == 0 and 1 <= slots <= 4 and block == 4096, 'invalid liblp geometry')
    require(hashlib.sha256(geometry[:8] + bytes(32) + geometry[40:]).digest() == digest,
            'bad geometry checksum')
    require(at(stream, 8192, 52) == geometry, 'different backup geometry')
    base = 12288
    metadata = at(stream, base, maximum)
    magic, major, minor, length, digest, total, checksum = struct.unpack_from('<IHHI32sI32s', metadata)
    require(magic == 0x414c5030 and major == 10 and minor <= 2
            and length == (256 if minor == 2 else 128) and 0 < total <= maximum - length,
            'invalid liblp metadata header')
    header = metadata[:length]
    tables = metadata[length:length + total]
    require(hashlib.sha256(header[:12] + bytes(32) + header[44:]).digest() == digest
            and hashlib.sha256(tables).digest() == checksum, 'bad metadata checksum')
    require(at(stream, base + slots * maximum, length + total) == header + tables,
            'different backup metadata')
    descriptors = []
    end = 0
    for index, stride in enumerate((52, 24, 48, 64)):
        offset, count, width = struct.unpack_from('<III', header, 80 + 12 * index)
        require(width == stride and offset == end and count <= 4096, 'invalid table descriptor')
        end = offset + width * count
        require(end <= total, 'table outside metadata')
        descriptors.append([tables[pos:pos + width] for pos in range(offset, end, width)])
    partitions, extents, groups, devices = descriptors
    require(end == total and len(devices) == 1, 'expected one physical super device')
    first, _, _, capacity, name, _ = struct.unpack('<QIIQ36sI', devices[0])
    require(name.rstrip(b'\0') == b'super' and base + 2 * slots * maximum <= first * 512
            and first * 512 < capacity <= size, 'invalid super device bounds')
    matches = []
    for partition in partitions:
        name, _, index, count, group = struct.unpack('<36sIIII', partition)
        require(index + count <= len(extents) and group < len(groups), 'invalid partition descriptor')
        if name.rstrip(b'\0') == b'vendor_a':
            require(count == 1, 'expected one vendor_a extent')
            matches.append(index)
    require(len(matches) == 1, 'missing or duplicate vendor_a')
    sectors, kind, address, device = struct.unpack('<QIQI', extents[matches[0]])
    require(kind == device == 0 and address >= first and 0 < sectors * 512 <= 4 << 30
            and (address + sectors) * 512 <= capacity, 'invalid vendor_a linear extent')
    return address * 512, sectors * 512


def extract(directory, output):
    for filename in ('boot.img', 'dtbo.img', 'super.raw'):
        path = directory / filename
        require(stat.S_ISREG(path.lstat().st_mode), f'{filename}: regular file required')
    boot = read(directory / 'boot.img', 256 << 20)
    verify(boot, BOOT, 'boot.img')
    verify(read(directory / 'dtbo.img', 8 << 20), DTBO, 'dtbo.img')
    table = sections(boot)[2]
    verify(table, TABLE, 'table.dtb')
    with (directory / 'super.raw').open('rb') as stream:
        offset, remaining = vendor_extent(stream)
        stream.seek(offset)
        with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
            staged = Path(temporary)
            digest = hashlib.sha256()
            with (staged / 'vendor.img').open('xb') as target:
                while remaining:
                    chunk = stream.read(min(remaining, 1 << 20))
                    require(chunk, 'truncated vendor_a')
                    target.write(chunk)
                    digest.update(chunk)
                    remaining -= len(chunk)
            require(digest.hexdigest() == VENDOR, 'vendor.img: SHA256 mismatch')
            (staged / 'table.dtb').write_bytes(table)
            output.mkdir(mode=0o700)
            for filename in ('vendor.img', 'table.dtb'):
                os.link(staged / filename, output / filename)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('release', type=Path)
    args = parser.parse_args()
    output = args.release / 'verified'
    try:
        require(not output.exists() and not output.is_symlink(), 'verified directory already exists')
        extract(args.release, output)
    except (OSError, ValueError, struct.error) as exc:
        parser.error(str(exc))
    print(f'PASS pinned boot, DTBO, vendor_a and DT table. Outputs in {output}')


if __name__ == '__main__':
    main()
