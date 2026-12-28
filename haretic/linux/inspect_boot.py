"""Read-only Android v2 boot inspection. Never extract, rebuild or modify an image."""
import argparse
import hashlib
from pathlib import Path
import re
import struct
import zlib

if __package__:
    from .check_kernel import LIMIT, check_dtb, check_image, read, require
else:
    from check_kernel import LIMIT, check_dtb, check_image, read, require

PAGE = 2048
MAX_TABLE = 8 << 20
# Packed AvbHashtreeDescriptor including its 16-byte parent. Keep the
# fec_size and the three variable-length field sizes, skip the other fields.
HASHTREE = struct.Struct('>16x4x24x12x8xQ32xIII64x')


def compression(data):
    for magic, label in ((b'\x1f\x8b', 'gzip'), (b'\x02\x21\x4c\x18', 'lz4-legacy'),
                         (b'\x04\x22\x4d\x18', 'lz4-frame'), (b'\x28\xb5\x2f\xfd', 'zstd'),
                         (b'\xfd7zXZ\0', 'xz'), (b'070701', 'cpio'), (b'070702', 'cpio')):
        if data.startswith(magic):
            return label
    return 'raw ARM64' if data[56:60] == b'ARMd' else 'unknown'


def expand(data, limit, format=31, marker=None):
    stream = zlib.decompressobj(format)
    result = stream.decompress(data, limit + 1)
    require(stream.eof and len(result) <= limit, 'invalid or oversized compressed data')
    require(stream.unused_data.startswith(marker) if marker else not stream.unused_data,
            'unexpected compressed-data trailer')
    return result


def kernel_info(data):
    codec = compression(data)
    require(codec in ('gzip', 'raw ARM64'), f'unsupported kernel compression {codec}')
    image = expand(data, LIMIT) if codec == 'gzip' else data
    require(64 <= len(image) <= LIMIT and image[56:60] == b'ARMd', 'invalid ARM64 Image')
    size, flags = struct.unpack_from('<QQ', image, 16)
    require(len(image) <= size <= LIMIT and not flags & 1, 'invalid ARM64 size or byte order')
    banner = re.search(rb'Linux version ([a-zA-Z0-9._+~-]{1,128}) ', image)
    require(banner, 'missing kernel version')
    start = image.find(b'IKCFG_ST')
    require(start >= 0, 'missing embedded IKCONFIG')
    config = expand(image[start + 8:start + 8 + (1 << 20)], 1 << 20, marker=b'IKCFG_ED')
    soc = re.findall(rb'^CONFIG_BATTERY_MT6357_R1_SOC=([ymn])$|^# CONFIG_BATTERY_MT6357_R1_SOC is not set$',
                     config, re.MULTILINE)
    require(len(soc) <= 1, 'ambiguous SOC declaration')
    state = (soc[0].decode() or 'n') if soc else 'absent'
    return banner[1].decode(), state, config


def sections(data):
    require(len(data) >= PAGE and data[:8] == b'ANDROID!', 'invalid Android boot magic')
    kernel, ka, ramdisk, ra, second, _, tags, page, version, os_version = struct.unpack_from(
        '<10I', data, 8)
    recovery, offset, header, dtb, da = struct.unpack_from('<IQIIQ', data, 1632)
    require(version == 2 and header == 1660 and page == PAGE, 'expected v2 header and 2048-byte pages')
    require((ka, ra, tags, da) == (0x40080000, 0x51b00000, 0x47880000, 0x47880000),
            'addresses differ from pinned R1 board')
    require(0 < kernel <= LIMIT and 0 < ramdisk <= 64 << 20 and 0 < dtb <= MAX_TABLE,
            'invalid section sizes')
    require(not second and not recovery and not offset, 'unexpected second stage or recovery DTBO')
    ramdisk_pos = PAGE + (kernel + PAGE - 1) // PAGE * PAGE
    table_pos = ramdisk_pos + (ramdisk + PAGE - 1) // PAGE * PAGE
    require(table_pos + dtb <= len(data), 'truncated Android boot payload')
    return (data[PAGE:PAGE + kernel], data[ramdisk_pos:ramdisk_pos + ramdisk],
            data[table_pos:table_pos + dtb], os_version)


def check_primer_verity(boot, vbmeta):
    """Check the first-stage mount requirements of an authenticated Primer image.

    The four logical partitions use AVB in fstab.r1. libfs_avb requests FEC
    for every nonempty fec_size. The kernel must support it before /vendor
    can supply modules. This does not verify signatures or simulate boot.
    """
    require(len(vbmeta) >= 256 and vbmeta[:4] == b'AVB0', 'invalid vbmeta header')
    require(vbmeta[120:124] == bytes(4), 'unexpected Primer verified boot policy')
    # AvbVBMetaImageHeader offsets are relative to the auxiliary data block.
    auth, aux = struct.unpack_from('>QQ', vbmeta, 12)
    offset, size = struct.unpack_from('>QQ', vbmeta, 96)
    require(offset + size <= aux and 256 + auth + aux <= len(vbmeta),
            'invalid vbmeta descriptor bounds')
    pos = 256 + auth + offset
    end = pos + size
    trees = {}
    while pos < end:
        require(end - pos >= 16, 'truncated AVB descriptor')
        tag, length = struct.unpack_from('>QQ', vbmeta, pos)
        start = pos
        pos += 16 + length
        require(pos <= end and length % 8 == 0, 'invalid AVB descriptor length')
        if tag != 1:  # AVB_DESCRIPTOR_TAG_HASHTREE
            continue
        payload = start + HASHTREE.size
        require(payload <= pos, 'truncated hashtree')
        fec_size, name, salt, digest = HASHTREE.unpack_from(vbmeta, start)
        require(payload + name + salt + digest <= pos, 'truncated hashtree payload')
        part = vbmeta[payload:payload + name].decode('ascii')
        require(part not in trees, 'duplicate hashtree')
        trees[part] = fec_size
    require(set(trees) == {'product', 'system', 'system_ext', 'vendor'},
            'unexpected first-stage partition set')
    config = kernel_info(sections(boot)[0])[2].splitlines()
    require(b'CONFIG_DM_VERITY=y' in config, 'missing built-in dm-verity')
    fec = sorted(part for part, size in trees.items() if size)
    require(not fec or b'CONFIG_DM_VERITY_FEC=y' in config,
            'BLOCKED first-stage mount: kernel lacks CONFIG_DM_VERITY_FEC for ' + ', '.join(fec))


def inspect_table(data, local):
    magic, total, header, stride, count, start, page, version = struct.unpack_from('>8I', data)
    require(magic == 0xd7b7ab1e and total == len(data) <= MAX_TABLE and header == start == stride == 32
            and 1 <= count <= 32 and version in (0, 1), 'invalid Android DT table header')
    end = start + count * stride
    entries = []
    for index in range(count):
        size, offset, ident, revision, flags, _, _, _ = struct.unpack_from('>8I', data, start + index * stride)
        require(size and offset >= end and offset + size <= total, 'overlapping or invalid DT entry')
        end = offset + size
        raw = data[offset:end]
        codec = flags & 15 if version == 1 else 0
        require(codec in (0, 1, 2), 'unsupported DT compression')
        if codec:
            raw = expand(raw, 2 << 20, (15, 31)[codec - 1])
        require(len(raw) <= 2 << 20, 'oversized DTB')
        check_dtb(raw)
        entries.append((ident, revision, ('raw', 'zlib', 'gzip')[codec], raw == local))
    return version, page, entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('boot_image', type=Path)
    parser.add_argument('local_results', type=Path)
    args = parser.parse_args()
    try:
        data = read(args.boot_image, 256 << 20)
        kernel, ramdisk, table, os_version = sections(data)
        release, soc, config = kernel_info(kernel)
        local = args.local_results
        local_config = read(local / 'kernel.config', 1 << 20)
        local_kernel = read(local / 'Image.gz', LIMIT)
        check_image(local_kernel, local_config)
        local_dtb = read(local / 'mt6765-rabbit-r1.dtb', 2 << 20)
        check_dtb(local_dtb)
        version, page, entries = inspect_table(table, local_dtb)
    except (OSError, ValueError, struct.error, zlib.error) as exc:
        parser.error(str(exc))
    print(f'Android v2, page={PAGE}, encoded OS version={os_version:#x}')
    print(f'Kernel {release}, {compression(kernel)}, ramdisk {compression(ramdisk)}')
    print(f'IKCONFIG BATTERY_MT6357_R1_SOC={soc}; local config exact match={config == local_config}')
    print(f'Local kernel exact match={kernel == local_kernel}')
    print(f'DT table v{version}, page={page}, SHA256={hashlib.sha256(table).hexdigest()}')
    for ident, revision, codec, match in entries:
        print(f'R1 DTB id={ident:#x}, rev={revision:#x}, {codec}, local raw DTB exact match={match}')


if __name__ == '__main__':
    main()
