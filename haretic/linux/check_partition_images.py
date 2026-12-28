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

if __package__:
    from .inspect_boot import check_primer_verity
else:
    from inspect_boot import check_primer_verity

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


def check_daemon(tools, module, work):
    """Check the normal boot service inside the APEX, independently of recovery."""
    apex = work / 'daemon.apex'
    extracted = work / 'daemon'
    command = [tools / 'deapexer', '--debugfs_path', tools / 'debugfs_static',
               '--fsckerofs_path', tools / 'fsck.erofs']
    subprocess.run([*command, 'decompress', '--copy-if-uncompressed',
                    '--input', module, '--output', apex], check=True)
    subprocess.run([*command, 'extract', apex, extracted], check=True)
    binary = extracted / 'bin/adbd'
    service = extracted / 'etc/init.rc'
    check(binary.resolve() == binary and binary.read_bytes()[:4] == b'\x7fELF', 'Bad ADB daemon')
    check(service.resolve() == service and
          re.search(r'^service adbd /apex/com\.android\.adbd/bin/adbd\s', service.read_text(), re.M),
          'Missing APEX service declaration')
    print('PASS_HOST normal boot ADB daemon and init service')


def verify(root, package, reader, usb=False, branding=None, launcher=False):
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
        check_primer_verity((images / 'boot.img').read_bytes(), vbmeta.read_bytes())
        files = {name: list(paths) for name, paths in FILES.items()}
        if launcher:
            files['system_ext'].append('priv-app/Launcher3QuickStep/Launcher3QuickStep.apk')
            files['vendor'].append('overlay/LauncherR1.apk')
        if branding:
            prop = 'PRODUCT/etc/build.prop'
            choices = [(path, line) for path in names if path.endswith('/build.prop')
                       for line in archive.read(path).splitlines()
                       if line.startswith(b'ro.product.bootanim.file=')]
            check(choices == [(prop, b'ro.product.bootanim.file=primer.zip')],
                  'Expected Primer startup file for both themes')
            files['product'].append('etc/build.prop')
            for filename in ('primer', 'userspace-reboot', 'shutdownanimation'):
                relative = 'media/' + filename + '.zip'
                source = branding.with_name('shutdownanimation.zip') if filename == 'shutdownanimation' else branding
                check(archive.read('PRODUCT/' + relative) == source.read_bytes(),
                      'Unexpected artwork ' + relative)
                files['product'].append(relative)
            check(not any('com.android.bootanimation' in path and '/apex/' in path for path in names),
                  'Check for an APEX override')
            with archive.open('IMAGES/boot.img') as boot:
                header = boot.read(1632)
            cmdline = header[64:576].split(b'\0')[0] + header[608:1632].split(b'\0')[0]
            check(header.startswith(b'ANDROID!') and cmdline.split().count(b'logo.nologo=1') == 1,
                  'Unexpected boot image or missing kernel logo option')
            print('PASS_HOST kernel logo disabled in boot command line')
        if usb:
            modules = [path for path in names if re.fullmatch(
                r'SYSTEM/apex/com\.android\.adbd(?:@\d+)?\.c?apex', path)]
            check(len(modules) == 1, 'Missing or ambiguous ADB module')
            files['system'].extend(['priv-app/Shell/Shell.apk', modules[0][len('SYSTEM/'):]])
            files['product'].append('etc/security/adb_keys')
        for name in PARTITIONS:
            check(props[name + '_fs_type'] == 'erofs', 'Expected EROFS')
            with tempfile.TemporaryDirectory() as tmp:
                dest = Path(tmp) / 'partition'
                subprocess.run([fsck, '--extract=' + str(dest), '--no-preserve', images / (name + '.img')],
                               check=True)
                for relative in files[name]:
                    # system.img includes the root filesystem in this product.
                    path = (dest / "system" if name == "system" else dest) / relative
                    check(path.resolve() == path and path.is_file(), 'Bad extracted path ' + relative)
                    with path.open('rb') as local, archive.open(name.upper() + '/' + relative) as saved:
                        expected = digest(saved)
                        check(digest(local) == expected, 'Payload mismatch ' + relative)
                    if reader and relative.endswith('PrimerBook.apk'):
                        check(hashlib.sha256(reader.read_bytes()).digest() == expected, 'Wrong APK')
                    if usb and relative.startswith('apex/'):
                        check_daemon(tools, path, Path(tmp))
                print('PASS_HOST EROFS', name, *files[name], flush=True)
    print('PASS_HOST partition integrity with DEVELOPMENT trust only. No hardware or recovery test.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('android', type=Path)
    parser.add_argument('target_files', type=Path)
    parser.add_argument('--reader', type=Path)
    parser.add_argument('--usb', action='store_true', help='Check maintenance payloads inside images')
    parser.add_argument('--branding', type=Path, help='Verify the startup selector and all three media files')
    parser.add_argument('--launcher', action='store_true', help='Check Haretic Quickstep and its R1 layout')
    args = parser.parse_args()
    verify(args.android.resolve(), args.target_files.resolve(), args.reader, args.usb, args.branding, args.launcher)
