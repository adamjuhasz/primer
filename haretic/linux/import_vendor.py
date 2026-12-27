"""Import only prebuilt R1 media and firmware files from an extracted vendor root."""
import argparse
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import stat
import struct
import sys

if __package__:
    from .. import preflight
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import preflight

MAX_FILE = 32 * 1024 * 1024
MAX_TOTAL = 256 * 1024 * 1024
DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
AUDIO = 'firmware/aw87390_acf.bin'
RUNPATH = b'/vendor/lib/r1-c2'
SHIM = b'libr1_codec2_shim.so'
SHIM_USERS = {
    'libavservices_minijail_vendor.so', 'libcodec2_vndk.so',
    'libcodec2_hidl@1.0.so', 'libcodec2_hidl@1.1.so', 'libcodec2_hidl@1.2.so',
}
FILES = {
    **{name: f'vendor/rabbit/r1-media/proprietary/{name}' for name in preflight.MEDIA},
    **{f'firmware/{name}': f'vendor/rabbit/r1-consys/proprietary/firmware/{name}'
       for name in preflight.CONSYS},
    AUDIO: f'{preflight.DEVICE}/prebuilt/{AUDIO}',
}


@contextmanager
def directory(root, path, create=False):
    """Walk one component at a time without following any symlink."""
    fd = os.dup(root)
    try:
        for part in Path(path).parts:
            if part in ('..', '/'):
                raise ValueError('unsafe directory')
            try:
                child = os.open(part, DIR, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    raise
                os.mkdir(part, 0o700, dir_fd=fd)
                child = os.open(part, DIR, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


@contextmanager
def root(path):
    fd = os.open('/' if path.is_absolute() else '.', DIR)
    try:
        with directory(fd, path.relative_to('/') if path.is_absolute() else path) as result:
            yield result
    finally:
        os.close(fd)


def read_file(source, name, remaining, max_file=None):
    path = Path(name)
    with directory(source, path.parent) as parent:
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, 'rb') as stream:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= min(MAX_FILE if max_file is None else max_file, remaining):
                raise ValueError(f'{name}: invalid file or size')
            data = stream.read(info.st_size + 1)
            if len(data) != info.st_size:
                raise ValueError(f'{name}: changed size')
    return data


def check_dynamic(name, data, loads, dynamic):
    """Verify the installed linker metadata, without running or editing an ELF."""
    start, length = dynamic
    if not length or length > 32768 or length % 8:
        raise ValueError(f'{name}: invalid dynamic table')
    tags = {}
    for tag, value in struct.iter_unpack('<II', data[start:start + length]):
        if tag == 0:
            break
        if tag in (1, 5, 10, 14, 15, 29):
            tags.setdefault(tag, []).append(value)
    else:
        raise ValueError(f'{name}: unterminated dynamic table')
    # The shipped 32-bit PowerVR companion loads libc alone, outside Codec2.
    companion = name == 'lib/libmpvr.so'
    if (any(len(tags.get(tag, [])) != 1 for tag in (5, 10))
            or 15 in tags or len(tags.get(29, [])) != (0 if companion else 1)):
        raise ValueError(f'{name}: missing or ambiguous string table or RUNPATH')
    address, size = tags[5][0], tags[10][0]
    offsets = [offset + address - base for offset, base, length in loads
               if base <= address and address + size <= base + length]
    if len(offsets) != 1 or not 0 < size <= 4 * 1024 * 1024:
        raise ValueError(f'{name}: invalid string table')
    table = data[offsets[0]:offsets[0] + size]

    def string(index):
        end = table.find(b'\0', index, index + 4096)
        if end < 0:
            raise ValueError(f'{name}: invalid dynamic string')
        return table[index:end]

    if companion:
        if ([string(i) for i in tags.get(14, [])] != [b'libmpvr.so']
                or [string(i) for i in tags.get(1, [])] != [b'libc.so']):
            raise ValueError('unexpected PowerVR companion')
        return
    if string(tags[29][0]) != RUNPATH:
        raise ValueError(f'{name}: unexpected RUNPATH')
    if Path(name).name in SHIM_USERS and [string(i) for i in tags.get(1, [])].count(SHIM) != 1:
        raise ValueError(f'{name}: missing or duplicate Codec2 shim')
    if name.endswith('/libcodec2_vndk.so'):
        symbols = (b'_ZN7r1compt5FenceC1Ei', b'_ZNK7r1compt5Fence13getSignalTimeEv',
                   b'_ZN7r1compt5Fence4waitEi', b'r1gbnew')
        if any(symbol + b'\0' not in table for symbol in symbols):
            raise ValueError(f'{name}: missing patched imports')


def check_elf(name, data):
    if len(data) < 52 or data[:7] != b'\x7fELF\x01\x01\x01':
        raise ValueError(f'{name}: expected little-endian ELF32')
    kind, machine, version, entry, offset, _, _, size, stride, count = struct.unpack_from(
        '<HHIIIIIHHH', data, 16)
    if (machine != 40 or version != 1 or size != 52 or stride != 32 or
            not 1 <= count <= 128 or offset < size or offset + stride * count > len(data) or
            kind not in (2, 3) or (name.endswith('.so') and kind != 3)):
        raise ValueError(f'{name}: invalid ARM ELF header')
    loads = []
    dynamic = None
    for index in range(count):
        segment, start, address, _, length, memory, _, _ = struct.unpack_from(
            '<8I', data, offset + index * stride)
        if start + length > len(data) or (segment == 1 and length > memory):
            raise ValueError(f'{name}: invalid ELF segment')
        if segment == 1 and length:
            loads.append((start, address, length))
        if segment == 2:
            if dynamic is not None:
                raise ValueError(f'{name}: duplicate dynamic segment')
            dynamic = (start, length)
    if not loads or dynamic is None:
        raise ValueError(f'{name}: missing loadable or dynamic segment')
    check_dynamic(name, data, loads, dynamic)


def collect(source):
    result = {}
    remaining = MAX_TOTAL
    for name, target in FILES.items():
        data = read_file(source, name, remaining)
        if name.endswith('.so') or name.startswith('bin/'):
            check_elf(name, data)
        result[target] = data
        remaining -= len(data)
    return result


def install(destination, files):
    created = []
    try:
        for name, data in files.items():
            path = Path(name)
            with directory(destination, path.parent, create=True) as parent:
                fd = os.open(path.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                             0o600, dir_fd=parent)
                created.append(path)
                with os.fdopen(fd, 'wb') as stream:
                    stream.write(data)
    except Exception:
        for path in reversed(created):
            with directory(destination, path.parent) as parent:
                os.unlink(path.name, dir_fd=parent)
        raise


def import_vendor(source, android):
    with root(source) as vendor, root(android) as destination:
        files = collect(vendor)
        install(destination, files)
    return {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('vendor', type=Path, help='extracted vendor root containing lib and firmware')
    parser.add_argument('android', type=Path, help='existing private Android checkout')
    args = parser.parse_args()
    try:
        for name, digest in import_vendor(args.vendor, args.android).items():
            print(f'{digest}  {name}')
    except (OSError, ValueError) as error:
        raise SystemExit(f'Import refused: {error}') from error
