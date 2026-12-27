"""Verify a private Haretic target-files output with the matching Linux build tools.

Integrity with a known development key is not production trust. Runs unprivileged.
Never mounts a filesystem or communicates with hardware.
"""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

PARTITIONS = ('product', 'system', 'system_ext', 'vendor')
FILES = {
    'product': ['app/PrimerBook/PrimerBook.apk'],
    'system': ['framework/services.jar', 'build.prop'],
    'system_ext': ['priv-app/SystemUI/SystemUI.apk'],
    'vendor': ['overlay/FrameworksResR1.apk', 'overlay/SystemUIR1.apk'],
}


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def digest(stream):
    result = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b''):
        result.update(block)
    return result.digest()


def verify(root, package, reader):
    check(os.getuid() != 0, 'Use the unprivileged build account')
    tools = root / 'out/host/linux-x86/bin'
    avb = tools / 'avbtool'
    fsck = tools / 'fsck.erofs'
    images = package.with_suffix('') / 'IMAGES'
    key = root / 'external/avb/test/data/testkey_rsa4096.pem'
    with zipfile.ZipFile(package) as archive:
        names = archive.namelist()
        check(len(names) == len(set(names)), 'Duplicate target-files member')
        props = dict(line.split('=', 1) for line in archive.read('META/misc_info.txt').decode().splitlines()
                     if '=' in line and not line.startswith('#'))
        check(props['avb_enable'] == 'true' and props['avb_vbmeta_algorithm'] == 'SHA256_RSA4096'
              and props['avb_vbmeta_key_path'] == str(key.relative_to(root)), 'Unexpected AVB profile')
        check(sorted(props['dynamic_partition_list'].split()) == list(PARTITIONS), 'Partition list')
        size = sum((images / (name + '.img')).stat().st_size for name in PARTITIONS)
        limit = int(props['super_r1_dynamic_partitions_group_size'])
        check(0 < size <= limit == 4294967296, 'Unexpected existing partition group')
        print('Dynamic images', size, 'bytes of', limit, flush=True)
        for name in (*PARTITIONS, 'boot', 'dtbo', 'vbmeta'):
            path = images / (name + '.img')
            check(not path.is_symlink() and path.is_file(), 'Unexpected image path')
            if name in ('boot', 'dtbo'):
                check(path.stat().st_size <= int(props[name + '_size']), 'Oversize ' + name)
            with path.open('rb') as local, archive.open('IMAGES/' + path.name) as saved:
                check(digest(local) == digest(saved), 'ZIP mismatch ' + name)
        vbmeta = images / 'vbmeta.img'
        details = subprocess.check_output([avb, 'info_image', '--image', vbmeta], text=True)
        check(re.findall(r'^Flags:\s+(\d+)$', details, re.M) == ['0'], 'Unexpected vbmeta flags')
        check(sorted(re.findall(r'^\s+Partition Name:\s+(\w+)$', details, re.M)) ==
              sorted((*PARTITIONS, 'boot', 'dtbo')), 'Unexpected protected partitions')
        subprocess.run([avb, 'verify_image', '--image', vbmeta, '--key', key], check=True)
        for name in PARTITIONS:
            check(props[name + '_fs_type'] == 'erofs', 'Expected EROFS')
            with tempfile.TemporaryDirectory() as tmp:
                dest = Path(tmp) / 'partition'
                subprocess.run([fsck, '--extract=' + str(dest), '--no-preserve', images / (name + '.img')],
                               check=True)
                for relative in FILES[name]:
                    # system.img includes the root filesystem in this product.
                    path = (dest / "system" if name == "system" else dest) / relative
                    check(path.resolve() == path and path.is_file(), 'Bad extracted path ' + relative)
                    with path.open('rb') as local, archive.open(name.upper() + '/' + relative) as saved:
                        expected = digest(saved)
                        check(digest(local) == expected, 'Payload mismatch ' + relative)
                    if reader and relative.endswith('PrimerBook.apk'):
                        check(hashlib.sha256(reader.read_bytes()).digest() == expected, 'Wrong APK')
                print('PASS_HOST EROFS', name, *FILES[name], flush=True)
    print('PASS_HOST partition integrity with DEVELOPMENT trust only. No hardware or recovery test.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('android', type=Path)
    parser.add_argument('target_files', type=Path)
    parser.add_argument('--reader', type=Path)
    args = parser.parse_args()
    verify(args.android.resolve(), args.target_files.resolve(), args.reader)
