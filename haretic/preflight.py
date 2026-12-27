"""Read-only checks on an authorized Linux source tree. Never sync or provision."""
import json
from pathlib import Path
import platform
import subprocess
import sys

BUNDLE = Path(__file__).resolve().parent
PATCHES = {'device/rabbit/r1': ['device.patch'], 'build/make': ['platform.patch'],
           'frameworks/base': ['framework/primer.patch', 'immersive/primer-immersive.patch',
                               'power/primer-power.patch']}


def git(path, *args):
    return subprocess.run(['git', '--no-optional-locks', '-C', path, *args],
                          capture_output=True, text=True)


def inspect(root):
    sources = json.loads((BUNDLE/'sources.json').read_text())
    if (platform.system(), platform.machine()) != ('Linux','x86_64'):
        yield 'Need an x86-64 Linux builder'
    projects = {'.repo/manifests': sources['manifest'], **sources['projects'], **sources['excluded']}
    for name, pin in projects.items():
        path = root/name
        head = git(path, 'rev-parse', 'HEAD')
        if head.returncode or head.stdout.strip() != pin['revision']:
            yield f"Missing or different checkout {name} at {pin['revision']}"
            continue
        if name in PATCHES:
            status = git(path, 'status', '--porcelain', '--untracked-files=normal')
            if status.returncode or status.stdout.strip():
                yield f'Need clean source {name}'
            for patch in PATCHES[name]:
                result = git(path, 'apply', '--check', '--whitespace=error', BUNDLE/patch)
                if result.returncode:
                    yield f'Patch conflict {patch}'
    for name in ('device/rabbit/r1/prebuilt/Image.gz', 'device/rabbit/r1/prebuilt/dtb/table.dtb',
                 'device/rabbit/r1/prebuilt/dtbo.img', 'device/rabbit/r1/prebuilt/health-prebuilt.mk',
                 'vendor/rabbit/r1-pvr/r1-pvr.mk', 'vendor/rabbit/r1-pvr/BoardConfigPvr.mk'):
        if not (root/name).is_file() or (root/name).stat().st_size == 0:
            yield f'Missing device input {name}'
    if (root/'device/rabbit/r1/primer/PrimerBook.apk').exists():
        yield 'Refusing to overwrite existing book'


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python3 preflight.py ANDROID_ROOT')
    blockers = list(inspect(Path(sys.argv[1]).resolve()))
    if blockers:
        print('\n'.join(blockers))
        raise SystemExit(1)
    print('Pinned projects, patch contexts and required input paths present. Provenance and boot unverified.')
