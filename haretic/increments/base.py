"""Offline Linux build of the R1 baseline and isolated updates. No device access.

Use archived AOSP tools and a verified, extracted non-root Haretic nightly.
Keep the original partition sizes, boot, DTBO and firmware. The first stage
also keeps all filesystem bytes. Later stages require reviewed EROFS digests.
Require dm-verity with the feature set supported by the bundled kernel.
Only the public AOSP test key is supported. This is a development image.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

VERSION = 'haretic-20261228-0300-primerbase'
VERSIONS = {1: VERSION, 2: 'haretic-20261228-0400-primerbtn', 3: 'haretic-20261228-0500-primeros',
            4: 'haretic-20261229-1000-primervoice', 5: 'haretic-20261229-1750-primerlink',
            6: 'haretic-20261230-0200-primerhold',
            # Keep the version within the nightly's 72-byte AVB property body.
            7: 'haretic-20261230-0410-primergesture'}
# Raw system payloads of the reviewed nightly, button and watchdog builds.
# The 0900 return uses the same system payload as the watchdog build.
PRIOR_SYSTEMS = frozenset({
    '555451983d881d15e1878ebf15af975616c1eb50d3c21a4da9fae12dadf1904a',
    '905f0b2a059cb9d7789fa91dee8625b719a31814a472d00842b50ba5644411ca',
    '5c77201bc4865f0a2ad9ea6774e6de691979a229701b9e9d4d5f8adc5c9ee123',
})
# Unflashed 1700-primerkey EROFS must never be relabeled as 1750.
KEY_SYSTEM = '9b629780c2bde2265b9897ff81ca505279171f8d571f559eaef539b590d47456'
LINK_SYSTEM = 'b35cdaf15e76cd0464ce563c4c16b38fbd4818ad6e8d076c9655b4cd60553abf'
HOLD_SYSTEM = '83a8a59e4a527d38cc0f64b24b34e315037559a432252e8f6103c5f2ea9bb870'
VOICE_SYSTEM = 'a63392334cbabd9cc4bdb09987c809e9c6e036ada821e63eb77fe0ac7eafa1e1'
ARTWORK = '71eebdc7045584fe91cad22b855fe78568f92f018067092950973027dcc56e05'
STOCK_VERSION = 'haretic-20261222-1654-nightly'
STOCK = {
    'super.img': '31d01658f2e0f27ef9b7073bb53fc4ba121119b170e6162c5aba4a52102687d5',
    'boot.img': 'bd1fd1623fd92714a649e01199cba11b4b63795cba4e6aa2bc65ebb5b0da1dee',
    'dtbo.img': 'de91deb66ca18aada0e3fd1ad3766cc7d3e96c578cd02c35e9d88bffa815be2e',
    'vbmeta.img': '8b521d085e2abe62d31999a5159a0cf4b695c8597c4c08d4872a681ce4c23c1c',
    'logo.bin': '78c104027fbcfab25da366cf8630585a46926f99d28198074ed4e1d8387a9ff5',
    'lk.bin': '9cf223eb1829294f3f8b6e52fdfaec291a76072289ddba09a7cb8248d417ffb1',
}
# Byte extents and EROFS sizes for the single pinned super SHA-256 above.
LAYOUT = {
    'system': (1048576, 861786112, 844537856),
    'system_ext': (861929472, 1337466880, 466546688),
    'product': (1337982976, 2049466368, 698073088),
    'vendor': (2049966080, 2240868352, 187236352),
}
SUPER_BYTES = 8792064000


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def run(*args):
    subprocess.run(args, check=True, timeout=600)


def copy_range(src, offset, dest, size):
    with src.open('rb') as inp, dest.open('xb') as out:
        inp.seek(offset)
        while size:
            data = inp.read(min(4 << 20, size))
            check(data, 'short read')
            out.write(data)
            size -= len(data)


def replacements(stage, system, system_sha256, product):
    check(stage in VERSIONS, 'unknown stage')
    if stage == 1:
        check(system is system_sha256 is product is None, 'baseline cannot replace files')
        return {}
    check(system and re.fullmatch('[0-9a-f]{64}', system_sha256 or ''), 'need reviewed system')
    if stage >= 4:
        check(system_sha256 not in PRIOR_SYSTEMS, 'need a new reviewed system')
    if stage >= 5:
        check(system_sha256 not in (VOICE_SYSTEM, KEY_SYSTEM), 'PrimerLink requires a new reviewed system')
    if stage >= 6:
        check(system_sha256 != LINK_SYSTEM, 'PrimerHold requires a new reviewed system')
    if stage >= 7:
        check(system_sha256 != HOLD_SYSTEM, 'PrimerGesture requires a new reviewed system')
    check((product is not None) == (stage >= 3), 'wrong artwork stage')
    result = {'system': (system, system_sha256)}
    if product is not None:
        result['product'] = (product, ARTWORK)
    return result


def prepare(stock, tools, output, stage=1, system=None, system_sha256=None, product=None):
    check(os.getuid() != 0, 'use a dedicated unprivileged account')
    changes = replacements(stage, system, system_sha256, product)
    for file, expected in STOCK.items():
        check(sha(stock / file) == expected, 'wrong input ' + file)
    avb = tools / 'external/avb/avbtool.py'
    key = avb.parent / 'test/data/testkey_rsa4096.pem'
    binaries = tools / 'out/host/linux-x86/bin'
    check(sha(avb) == 'aa080bb3dd613cbbcaea410a8cff62225811fc79a4af05613a63ec3acec7ab92',
          'unexpected AVB tool')
    check(sha(key) == '6a224754880a57ab9cbd308267cd157d94cf05a1c8cb851aec4090e045d24121',
          'unexpected development key')
    tool = [sys.executable, '-I', avb]
    output.mkdir(mode=0o700)
    source = output / 'source'
    images = output / 'images'
    source.mkdir()
    images.mkdir()
    for filename in ('boot.img', 'dtbo.img', 'vbmeta.img'):
        shutil.copyfile(stock / filename, source / filename)
    raw = source / 'raw'
    run(binaries / 'simg2img', stock / 'super.img', raw)
    check(raw.stat().st_size == SUPER_BYTES, 'wrong geometry')
    for part, (start, end, _) in LAYOUT.items():
        copy_range(raw, start, source / (part + '.img'), end - start)
    run(*tool, 'verify_image', '--image', source / 'vbmeta.img', '--key', key)
    for filename in ('boot.img', 'dtbo.img', 'lk.bin', 'logo.bin'):
        shutil.copyfile(stock / filename, images / filename)

    # Rebuild the signed descriptor set from the authenticated upstream inputs.
    # The DTBO footer is older than Haretic's outer descriptor. Preserve the
    # entire shipped image, using the outer descriptor's salt and fingerprint.
    details = subprocess.check_output([*tool, 'info_image', '--image', source / 'vbmeta.img'], text=True)
    salts = dict(re.findall(r'Partition Name: +([a-z_]+)\n +Salt: +([0-9a-f]+)', details))
    props = dict(re.findall(r"Prop: ([\w.]+) -> '([^']+)'", details))
    check(set(salts) == {*LAYOUT, 'boot', 'dtbo'} and props['com.haretic.version'] == STOCK_VERSION,
          'wrong stock descriptor set')
    dtbo = output / 'dtbo-payload'
    descriptor = output / 'dtbo.vbmeta'
    copy_range(stock / 'dtbo.img', 0, dtbo, 44528)
    run(*tool, 'add_hash_footer', '--image', dtbo, '--partition_name', 'dtbo',
        '--hash_algorithm', 'sha256', '--salt', salts['dtbo'], '--partition_size', '8388608',
        '--do_not_append_vbmeta_image', '--output_vbmeta_image', descriptor,
        '--prop', 'com.android.build.dtbo.fingerprint:' + props['com.android.build.dtbo.fingerprint'])
    for part, (start, end, size) in LAYOUT.items():
        image = images / (part + '.img')
        if part in changes:
            path, expected = changes[part]
            check(path.is_file() and not path.is_symlink(), 'expected raw EROFS file')
            length = path.stat().st_size
            check(length % 4096 == 0 and 0 < length < end - start, 'invalid raw size')
            copy_range(path, 0, image, length)
            check(sha(image) == expected, 'unreviewed ' + part + ' filesystem')
            salts[part] = os.urandom(32).hex()
        else:
            copy_range(source / image.name, 0, image, size)
        args = []
        for name, value in props.items():
            if name.startswith('com.android.build.' + part + '.'):
                args.extend(['--prop', name + ':' + value])
        check(len(args) == 6, 'missing Android properties')
        run(*tool, 'add_hashtree_footer', '--image', image, '--partition_name', part,
            '--partition_size', str(end - start), '--hash_algorithm', 'sha1', '--salt', salts[part],
            '--do_not_generate_fec', *args)
        check(image.stat().st_size == end - start, 'logical partition size changed')
        run(binaries / 'fsck.erofs', '--extract', image)
    args = []
    for item in (images / 'boot.img', *(images / (p + '.img') for p in LAYOUT), descriptor):
        args.extend(['--include_descriptors_from_image', item])
    vbmeta = images / 'vbmeta.img'
    run(*tool, 'make_vbmeta_image', '--output', vbmeta, '--algorithm', 'SHA256_RSA4096',
        '--key', key, '--padding_size', '65536', '--prop', 'com.haretic.version:' + VERSIONS[stage],
        '--prop', 'com.haretic.style:haretic', '--prop', 'com.haretic.gapps:false', *args)
    run(*tool, 'verify_image', '--image', vbmeta, '--key', key)
    run(*tool, 'calculate_vbmeta_digest', '--hash_algorithm', 'sha256', '--image', vbmeta)
    args = ['--metadata-size', '65536', '--super-name', 'super', '--metadata-slots', '3',
            '--device', f'super:{SUPER_BYTES}']
    for slot in 'ab':
        args.extend(['--group', f'r1_dynamic_partitions_{slot}:4294967296'])
    for name, (start, end, _) in LAYOUT.items():
        args.extend(['--partition', f'{name}_a:readonly:{end-start}:r1_dynamic_partitions_a',
                     '--image', f'{name}_a={images / (name + ".img")}',
                     '--partition', f'{name}_b:readonly:0:r1_dynamic_partitions_b'])
    run(binaries / 'lpmake', *args, '--sparse', '--output', images / 'super.img')
    report = {file: sha(images / file) for file in STOCK}
    (output / 'images.json').write_text(json.dumps(report, indent=2) + '\n')
    print('Built', VERSIONS[stage], 'for separate package validation')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ('stock', 'android', 'output'):
        p.add_argument(arg, type=Path)
    p.add_argument('--stage', type=int, choices=VERSIONS, default=1)
    p.add_argument('--system', type=Path)
    p.add_argument('--system-sha256')
    p.add_argument('--product', type=Path)
    opts = p.parse_args()
    prepare(opts.stock.resolve(), opts.android.resolve(), opts.output.resolve(),
            opts.stage, opts.system, opts.system_sha256, opts.product)
