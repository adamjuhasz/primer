"""Stage the matching engineering kernel, modules and tables for private compilation."""
import argparse
import hashlib
from pathlib import Path

if __package__:
    from . import check_kernel, check_modules, extract_release, import_vendor, inspect_boot, stage_kernel
else:
    import check_kernel, check_modules, extract_release, import_vendor, inspect_boot, stage_kernel

MODULE_LIST = '625feb29371b8bdc839752a3346ca1b751211ba0b9bbf4d5a22b56066a12ef28'
IMAGE = 'd7c3b2b7c2503f0566fec888f72cf381c4a23719b03a25eac62306ec56268831'


def modules(source):
    names = sorted(Path(p).name for p in check_modules.PATHS if not p.endswith('/r1-md-probe.ko'))
    files = {}
    remaining = 256 << 20
    digest = hashlib.sha256()
    for name in names:
        data = import_vendor.read_file(source, 'lib/modules/' + name, remaining, 96 << 20)
        remaining -= len(data)
        digest.update(f'{hashlib.sha256(data).hexdigest()}  {name}\n'.encode())
        files[name] = data
    check_kernel.require(digest.hexdigest() == MODULE_LIST, 'wrong release module set')
    for name, data in files.items():
        deps = check_modules.metadata(data, Path(name).stem)
        check_kernel.require(not deps or all(dep + '.ko' in files for dep in deps.split(',')),
                             f'{name} missing dependency')
    return files


def collect(source):
    boot = import_vendor.read_file(source, 'boot.img', 32 << 20)
    extract_release.verify(boot, extract_release.BOOT, 'boot.img')
    image, _, table, _ = inspect_boot.sections(boot)
    extract_release.verify(image, IMAGE, 'Image.gz')
    extract_release.verify(table, extract_release.TABLE, 'DT table')
    dtbo = import_vendor.read_file(source, 'dtbo.img', 8 << 20)
    extract_release.verify(dtbo, extract_release.DTBO, 'dtbo.img')
    version, soc, config = inspect_boot.kernel_info(image)
    check_kernel.require(version == check_kernel.VERSION and soc == 'y'
                         and b'CONFIG_INIT_STACK_ALL_ZERO=y' in config.splitlines(), 'kernel mismatch')
    check_kernel.check_image(image, config)
    with import_vendor.directory(source, 'vendor') as vendor:
        files = modules(vendor)
    files.update({'Image.gz': image, 'dtb/table.dtb': table, 'dtbo.img': dtbo,
                  'health-prebuilt.mk': stage_kernel.health(config, IMAGE).encode()})
    return {'device/rabbit/r1/prebuilt/' + path: data for path, data in files.items()}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('release', type=Path)
    parser.add_argument('android', type=Path)
    args = parser.parse_args()
    with import_vendor.root(args.release) as source, import_vendor.root(args.android) as output:
        files = collect(source)
        import_vendor.install(output, files)
        for name, data in files.items():
            print(f'{hashlib.sha256(data).hexdigest()}  {name}')
