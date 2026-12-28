"""Offline rebuild of a trusted raw Haretic system filesystem. No mount or partition writes."""
import argparse
import hashlib
import mmap
import os
from pathlib import Path
import stat
import struct
import subprocess
import tarfile
import tempfile
import uuid
import zipfile
import zlib
from dataclasses import dataclass

BLOCK = 4096
TARGET = 'system/framework/services.jar'
PROFILE = TARGET + '.prof'
OAT = 'system/framework/oat/arm64/'
STOCK = {
    860737536: 'c2b2a49d078c7a164a40bd4030c416e4d9dc3d56bac6d656fa8f7291143bfae1',
    844537856: '555451983d881d15e1878ebf15af975616c1eb50d3c21a4da9fae12dadf1904a',
}
PREOPT_SHA = '12daeac01c5127648c1cb0eb38ef533e79500fc957582ade45a2393b8e331ba2'
STOCK_CHECKSUM = 3483064699
LABEL = 'security.selinux'


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


@dataclass(frozen=True)
class Entry:
    mode: int
    uid: int
    gid: int
    mtime: int
    attrs: dict
    size: int
    link: str = ''


def inventory(path):
    """Read only legacy 4K EROFS metadata. fsck.erofs handles file decompression."""
    entries = {}
    seen = {}
    total = 0
    with path.open('rb') as source, mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as data:
        def read(fmt, pos):
            return struct.unpack_from('<' + fmt, data, pos)

        magic, bits, slots, root, count, epoch, ns, blocks, meta, shared = read('I8xBBHQQIIII', 1024)
        features, devices, dirbits, prefixes = read('I2xH2xBB', 1104)
        check(magic == 0xe0f5e1e2 and bits == 12 and not (slots or devices or dirbits or prefixes)
              and features & ~3 == 0 and 0 < blocks * BLOCK <= len(data) <= 4 << 30,
              'unsupported system filesystem')
        fsid = str(uuid.UUID(bytes=data[1072:1088]))

        def visit(name, nid):
            nonlocal total
            check(name not in entries and len(entries) < 100000 and len(name) < 4096
                  and name.count('/') < 100, 'unexpected path')
            pos = meta * BLOCK + nid * 32
            fmt, n, mode, small_links, size, addr = read('HHHHQI', pos)
            check(fmt < 8, 'unsupported inode')
            if fmt & 1:
                uid, gid, stamp, nanos, links = read('IIQII', pos + 24)
                pos += 64
            else:
                uid, gid = read('HH', pos + 24)
                size &= 0xffffffff
                stamp, nanos, links = epoch, ns, small_links
                pos += 32
            check(nanos == 0, 'subsecond file time ' + name)
            attrs = {}

            def attr(at):
                length, index, value = read('BBH', at)
                check(index == 6, 'unsupported xattr namespace')
                key = 'security.' + data[at+4:at+4+length].decode('ascii')
                end = at + 4 + length + value
                check(key not in attrs and end <= blocks * BLOCK, 'invalid xattr')
                attrs[key] = data[end-value:end]
                return (end + 3) & ~3

            if n:
                end = pos + 8 + n * 4
                refs = data[pos + 4]
                pos += 12
                for _ in range(refs):
                    attr(shared * BLOCK + 4 * read('I', pos)[0])
                    pos += 4
                while pos < end:
                    pos = attr(pos)
                check(pos == end, 'bad xattr length')
            check(attrs.get(LABEL, b"").startswith(b"u:object_r:"), "unlabelled " + name)
            if stat.S_ISREG(mode):
                total += size
                check(total <= 8 << 30 and links == 1, 'oversize or hard link ' + name)
                entries[name] = Entry(mode, uid, gid, stamp, attrs, size)
                return
            check(nid not in seen and fmt >> 1 in (0, 2) and 0 < size <= 16 << 20,
                  'unsupported directory or link ' + name)
            seen[nid] = name
            tail = size % BLOCK if fmt >> 1 == 2 else 0
            body = data[addr*BLOCK:addr*BLOCK+size-tail] + data[pos:pos+tail]
            check(len(body) == size, 'short inode data')
            if stat.S_ISLNK(mode):
                entries[name] = Entry(mode, uid, gid, stamp, attrs, size, body.decode())
                return
            check(stat.S_ISDIR(mode), 'special inode ' + name)
            entries[name] = Entry(mode, uid, gid, stamp, attrs, 0)
            for start in range(0, size, BLOCK):
                block = body[start:start+BLOCK]
                first = struct.unpack_from('<H', block, 8)[0]
                check(0 < first < len(block) and first % 12 == 0, 'directory offsets')
                for i in range(0, first, 12):
                    child, offset = struct.unpack_from('<QH', block, i)
                    end = struct.unpack_from('<H', block, i+20)[0] if i+12 < first else len(block)
                    check(first <= offset < end <= len(block), 'bad directory entry')
                    part = block[offset:end].rstrip(b'\0').decode()
                    check(part and '/' not in part and '\0' not in part, 'bad name')
                    if part not in ('.', '..'):
                        visit(part if name == '.' else name + '/' + part, child)

        visit('.', root)
        check(len(entries) == count, 'inode count')
        return entries, epoch, fsid


def pack(image, entries, files, epoch, fsid):
    cmd = ['mkfs.erofs', '--quiet', '-b4096', '-zlz4hc,9',
           '-T', str(epoch), '--mkfs-time', '-U', fsid, '--tar=f', image]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        with proc.stdin, tarfile.open(fileobj=proc.stdin, mode='w|', format=tarfile.PAX_FORMAT) as archive:
            for name, entry in sorted(entries.items()):
                info = tarfile.TarInfo(name)
                info.mode = stat.S_IMODE(entry.mode)
                info.uid, info.gid, info.mtime = entry.uid, entry.gid, entry.mtime
                info.pax_headers = {'SCHILY.xattr.' + key: value.decode('utf8', 'surrogateescape')
                                    for key, value in sorted(entry.attrs.items())}
                if stat.S_ISREG(entry.mode):
                    info.size = entry.size
                    with files[name].open('rb') as stream:
                        archive.addfile(info, stream)
                else:
                    info.type = tarfile.SYMTYPE if entry.link else tarfile.DIRTYPE
                    info.linkname = entry.link
                    archive.addfile(info)
        check(proc.wait() == 0, 'mkfs.erofs failed')


def digest(path):
    sha = hashlib.sha256()
    with path.open('rb') as data:
        while block := data.read(1 << 20):
            sha.update(block)
    return sha.digest()


def extract(image, tree, entries):
    subprocess.run(['fsck.erofs', '--no-preserve', '--extract=' + str(tree), image], check=True)
    files = {}
    for name, entry in entries.items():
        path = tree / name
        st = path.lstat()
        check(stat.S_IFMT(st.st_mode) == stat.S_IFMT(entry.mode), 'type ' + name)
        if stat.S_ISREG(st.st_mode):
            check(st.st_size == entry.size, 'size ' + name)
            files[name] = path
        elif entry.link:
            check(os.readlink(path) == entry.link, 'link ' + name)
    return files


def validate_profile(jar, profile):
    """Match the ART 015 DEX section against the three uncompressed DEX files."""
    check(0 < profile.stat().st_size <= 1 << 20, 'profile size')
    data = profile.read_bytes()
    check(data.startswith(b'pro\0' b'015\0' + struct.pack('<I', 4)) and len(data) >= 76,
          'unexpected ART profile header')
    offset = 76
    for index in range(4):
        kind, at, size, expanded = struct.unpack_from('<4I', data, 12 + index * 16)
        check(kind == index and at == offset and 0 < size <= len(data) - at,
              'profile section layout')
        offset += size
        if index == 0:
            check(expanded == 0, 'compressed DEX section')
            dex_section = data[at:offset]
        else:
            check(0 < expanded <= 4 << 20, 'profile section limit')
            decoder = zlib.decompressobj()
            try:
                raw = decoder.decompress(data[at:offset], expanded + 1)
            except zlib.error as exc:
                raise ValueError('corrupt profile compression') from exc
            check(decoder.eof and not decoder.unused_data and len(raw) == expanded,
                  'profile section length')
    check(offset == len(data), 'profile trailing bytes')
    expected = struct.pack('<H', 3)
    checksum = 1
    names = ('classes.dex', 'classes2.dex', 'classes3.dex')
    with zipfile.ZipFile(jar) as archive:
        members = archive.infolist()
        check(len(members) <= 4096 and sum(m.file_size for m in members) <= 128 << 20
              and len(set(archive.namelist())) == len(members)
              and {n for n in archive.namelist() if n.lower().endswith('.dex')} == set(names),
              'unexpected JAR contents')
        for name in names:
            member = archive.getinfo(name)
            check(member.compress_type == zipfile.ZIP_STORED, 'compressed DEX')
            dex = archive.read(member)  # Also verifies ZIP CRC.
            check(len(dex) >= 112 and dex[:8] == b'dex\n039\0'
                  and struct.unpack_from('<3I', dex, 32) == (len(dex), 112, 0x12345678)
                  and zlib.adler32(dex[12:]) == struct.unpack_from('<I', dex, 8)[0],
                  'invalid DEX header or checksum')
            types, methods = struct.unpack_from('<I20xI', dex, 64)
            key = b'services.jar' + (b'' if name == names[0] else b'!' + name.encode())
            expected += struct.pack('<IIIH', member.CRC, types, methods, len(key)) + key
            checksum ^= member.CRC
    check(expected == dex_section, 'profile does not match DEX files')
    return checksum


def stock_preopt():
    manifest = Path(__file__).with_name('preopt.sha256').read_bytes()
    check(hashlib.sha256(manifest).hexdigest() == PREOPT_SHA, 'unexpected preopt manifest')
    expected = {p: sha for sha, p in (line.split() for line in manifest.decode().splitlines())}
    check(len(expected) == 59, 'unexpected preopt count')
    return expected


def verify_preopt(files):
    expected = stock_preopt()
    for path, sha in expected.items():
        check(path in files and digest(files[path]).hex() == sha, 'stock preopt mismatch ' + path)
    marker = f'/system/framework/services.jar*{STOCK_CHECKSUM}'.encode()
    references = {p for p, f in files.items() if p.endswith('.odex') and marker in f.read_bytes()}
    check(len(references) == 26 and references | {OAT + 'services.odex'} ==
          {p for p in expected if p.endswith('.odex')}, 'unexpected services class loader contexts')
    return expected


def rebuild(source, replacement, output, profile=None):
    from dataclasses import replace
    check(os.geteuid() != 0 and source.is_file() and not output.exists(), 'use unprivileged, fresh output')
    if profile:
        check(replacement and source.stat().st_size in STOCK
              and digest(source).hex() == STOCK[source.stat().st_size], 'expected pinned stock image')
    entries, epoch, fsid = inventory(source)
    if replacement and not profile:
        # Only bare synthetic fixtures have no profile or preoptimized code.
        check(PROFILE not in entries and not any(p.endswith(('.odex', '.vdex', '.art')) for p in entries),
              'replacement requires matching profile')
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        tmp = Path(directory)
        files = extract(source, tmp / 'original', entries)
        reviewed = {}
        if replacement:
            check(replacement.is_file() and not replacement.is_symlink()
                  and 0 < replacement.stat().st_size <= 128 << 20,
                  'invalid replacement')
            updates = {TARGET: replacement}
            if profile:
                check(profile.is_file() and not profile.is_symlink()
                      and 0 < profile.stat().st_size <= 1 << 20, 'invalid profile')
                updates[PROFILE] = profile
            reviewed = {p: digest(f) for p, f in updates.items()}
            if profile:
                check(validate_profile(files[TARGET], files[PROFILE]) == STOCK_CHECKSUM,
                      'wrong stock DEX checksum')
                check(validate_profile(replacement, profile) != STOCK_CHECKSUM,
                      'unchanged DEX checksum')
                for path, sha in verify_preopt(files).items():
                    print('OMIT', sha, path)
                    del entries[path], files[path]
            for path, new in updates.items():
                check(digest(files[path]) != reviewed[path], 'identical ' + path)
                files[path] = new
                entries[path] = replace(entries[path], size=new.stat().st_size)
                print('REPLACE', reviewed[path].hex(), path)
        image = tmp / 'system.erofs'
        pack(image, entries, files, epoch, fsid)
        actual, new_epoch, new_id = inventory(image)
        check((epoch, fsid) == (new_epoch, new_id), 'superblock time or UUID')
        check(actual.keys() == entries.keys(), 'tree changed')
        for path, expected in entries.items():
            check(actual[path] == expected, 'metadata changed ' + path)
        rebuilt = extract(image, tmp / 'check', actual)
        for path, original in files.items():
            expected = reviewed[path] if path in reviewed else digest(original)
            check(expected == digest(rebuilt[path]), 'content changed ' + path)
        os.link(image, output)
        print('PASS_HOST', len(entries), 'entries,', len(files), 'files,',
              sum(bool(e.link) for e in entries.values()), 'symlinks,',
              sum('security.capability' in e.attrs for e in entries.values()),
              'capabilities,', image.stat().st_size, 'bytes, SHA256', digest(image).hex())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument('--services', type=Path)
    choice.add_argument('--roundtrip', action='store_true')
    parser.add_argument('--profile', type=Path)
    args = parser.parse_args()
    if bool(args.services) != bool(args.profile):
        parser.error('--services and --profile must be supplied together')
    rebuild(args.source, args.services, args.output, args.profile)
