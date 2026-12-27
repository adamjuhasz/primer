"""Generate private R1 PowerVR build inputs from an already extracted Haretic vendor tree."""
import argparse
import hashlib
from pathlib import Path
import struct
import sys
from xml.etree import ElementTree as ET

if __package__:
    from . import import_vendor as vendor
else:
    import import_vendor as vendor

DEST = 'vendor/rabbit/r1-pvr'
SERVICE = 'android.hardware.graphics.allocator@4.0-service-mediatek'
INIT = f'etc/init/{SERVICE}.rc'
PROPERTIES = ('ro.hardware.egl=mtk', 'ro.hardware.vulkan=mt6765')
# The media import supplies the separate 32-bit mapper and codec stack.
# Include runtime-loaded libmpvr and the PQ extension in addition to DT_NEEDED.
FILES = (
    f'bin/hw/{SERVICE}', INIT,
    'lib64/hw/android.hardware.graphics.mapper@4.0-impl-mediatek.so',
    'lib64/hw/gralloc.rogue.so', 'lib64/hw/vulkan.mt6765.so',
    *(f'lib64/egl/lib{name}_mtk.so' for name in ('EGL', 'GLESv1_CM', 'GLESv2')),
    *(f'lib64/lib{name}.so' for name in (
        'IMGegl', 'PVRMtkutils', 'dpframework', 'ged', 'glslcompiler', 'gpu_aux',
        'gpud', 'gralloc_extra', 'gralloc_metadata', 'ion_mtk', 'ion_ulit',
        'mpvr', 'pq_cust_base', 'pq_prot', 'srv_um', 'ufwriter', 'usc')),
    *(f'lib64/vendor.mediatek.hardware.mms@1.{n}.so' for n in range(6)),
    'lib64/vendor.mediatek.hardware.pq@2.0.so',
    'firmware/rgx.fw', 'firmware/rgx.fw.22.87.104.18',
    'firmware/rgx.sh', 'firmware/rgx.sh.22.87.104.18',
)
# Platform libraries are rebuilt with the target tree. Do not copy vendor's
# libhardware or libdrm over their platform implementations.
MODULES = (
    'android.hardware.graphics.allocator@4.0', 'android.hardware.graphics.mapper@4.0',
    'android.hardware.graphics.common@1.2', 'libdmabufheap', 'libdrm', 'libgralloctypes',
    'libhardware', 'libhidlmemory', 'libion', 'libutilscallstack',
)
MANIFEST = b"""<manifest version="1.0" type="device" target-level="7">
    <hal format="hidl">
        <name>android.hardware.graphics.allocator</name>
        <transport>hwbinder</transport>
        <fqname>@4.0::IAllocator/default</fqname>
    </hal>
    <hal format="hidl">
        <name>android.hardware.graphics.mapper</name>
        <transport arch="32+64">passthrough</transport>
        <fqname>@4.0::IMapper/default</fqname>
    </hal>
</manifest>
"""


def check_elf(name, data):
    if len(data) < 64 or data[:7] != b'\x7fELF\x02\x01\x01':
        raise ValueError(f'{name}: expected little-endian ELF64')
    kind, machine, version, _, offset, _, _, size, stride, count = struct.unpack_from(
        '<HHIQQQIHHH', data, 16)
    if (machine != 183 or version != 1 or size != 64 or stride != 56 or
            not 1 <= count <= 128 or offset < size or offset + stride * count > len(data) or
            kind not in (2, 3) or (name.endswith('.so') and kind != 3)):
        raise ValueError(f'{name}: invalid AArch64 ELF header')
    loaded = False
    for index in range(count):
        segment, _, start, _, _, length, memory, _ = struct.unpack_from(
            '<II6Q', data, offset + index * stride)
        if start + length > len(data) or (segment == 1 and length > memory):
            raise ValueError(f'{name}: invalid ELF segment')
        loaded |= segment == 1 and length > 0
    if not loaded:
        raise ValueError(f'{name}: no loadable segment')


def check_vendor(source):
    props = vendor.read_file(source, 'build.prop', 256 * 1024).decode().splitlines()
    for prop in PROPERTIES:
        key = prop.split('=')[0] + '='
        if [line for line in props if line.startswith(key)] != [prop]:
            raise ValueError(f'Expected {prop}')
    data = vendor.read_file(source, 'etc/vintf/manifest.xml', 256 * 1024)
    if b'<!' in data.replace(b'<!--', b'') or b'\0' in data:
        raise ValueError('Unexpected vendor XML declaration')
    manifest = ET.fromstring(data)
    if manifest.tag != 'manifest' or manifest.get('type') != 'device':
        raise ValueError('Expected device manifest')
    for expected in ET.fromstring(MANIFEST):
        name = expected.findtext('name')
        matches = [hal for hal in manifest.findall('hal') if hal.findtext('name') == name]
        if len(matches) != 1 or matches[0].attrib != expected.attrib:
            raise ValueError(f'Unexpected {name} declaration')
        actual = matches[0]
        if len(actual) != len(expected) or any(
                found.tag != item.tag or found.text != item.text or found.attrib != item.attrib
                or len(found) for found, item in zip(actual, expected)):
            raise ValueError(f'Unexpected {name} declaration')


def check_init(data):
    # The observed release declares the interface twice. Preserve its exact
    # service contract without accepting arbitrary init actions or privileges.
    expected = [
        f'service vendor.gralloc-4-0 /vendor/bin/hw/{SERVICE}',
        'interface android.hardware.graphics.allocator@4.0::IAllocator default',
        'class hal animation',
        'interface android.hardware.graphics.allocator@4.0::IAllocator default',
        'user system',
        'group graphics drmrpc',
        'capabilities SYS_NICE',
        'onrestart restart surfaceflinger',
    ]
    lines = [line.strip() for line in data.decode('ascii').splitlines() if line.strip()]
    if lines != expected:
        raise ValueError('Unexpected allocator init service')


def build_files():
    product = [f'PRODUCT_VENDOR_PROPERTIES += {prop}' for prop in PROPERTIES]
    product.extend(f'PRODUCT_PACKAGES += {module}.vendor:64' for module in MODULES)
    product.extend(f'PRODUCT_COPY_FILES += {DEST}/proprietary/{name}:$(TARGET_COPY_OUT_VENDOR)/{name}'
                   for name in FILES)
    # hardware/mediatek/libaedv owns this path. Codec2 requests the 32-bit variant.
    product.append('PRODUCT_PACKAGES += libladder:64')
    return {
        f'{DEST}/r1-pvr.mk': ('\n'.join(product) + '\n').encode(),
        f'{DEST}/BoardConfigPvr.mk': f'DEVICE_MANIFEST_FILE += {DEST}/manifest-pvr.xml\n'.encode(),
        f'{DEST}/manifest-pvr.xml': MANIFEST,
    }


def import_pvr(source, android):
    with vendor.root(source) as extracted, vendor.root(android) as destination:
        check_vendor(extracted)
        files = build_files()
        remaining = vendor.MAX_TOTAL
        for name in FILES:
            data = vendor.read_file(extracted, name, remaining)
            if name == INIT:
                check_init(data)
            elif not name.startswith('firmware/'):
                check_elf(name, data)
            files[f'{DEST}/proprietary/{name}'] = data
            remaining -= len(data)
        vendor.install(destination, files)
    return {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('vendor', type=Path, help='extracted vendor root')
    parser.add_argument('android', type=Path, help='existing private Android checkout')
    args = parser.parse_args()
    try:
        for name, digest in import_pvr(args.vendor, args.android).items():
            print(f'{digest}  {name}')
    except (OSError, ValueError, ET.ParseError) as error:
        raise SystemExit(f'Import refused: {error}') from error
