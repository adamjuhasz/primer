"""Rehearse the connected Primer stack from Git objects. Only --apply changes source."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

if __package__:
    from . import manifest_lock, preflight
    from .linux import launcher, usb_maintenance
else:
    import manifest_lock, preflight
    from linux import launcher, usb_maintenance

HERE = Path(__file__).resolve().parent
DEVICE = preflight.DEVICE
FRAMEWORK = 'frameworks/base'
HOME = 'packages/apps/Launcher3'
ADB = 'services/core/java/com/android/server/adb'
WM = 'services/core/java/com/android/server/wm'
PROJECTS = (*preflight.PATCHES, HOME)


def git(path, *args, data=None):
    # A caller's alternate work tree or index must never redirect writes out of scratch.
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_NO_LAZY_FETCH='1',
               GIT_OPTIONAL_LOCKS='0',
               GIT_TERMINAL_PROMPT='0')
    result = subprocess.run(['git', '-C', path, *args], capture_output=True, input=data, env=env)
    if result.returncode:
        raise ValueError(result.stderr.decode(errors='replace').strip() or 'Git failed in ' + str(path))
    return result.stdout


def patch_files(patch):
    names = set()
    for line in patch.read_text().splitlines():
        if not line.startswith(('--- ', '+++ ')) or line[4:] == '/dev/null':
            continue
        name = line[4:].split('\t')[0]
        if not re.fullmatch(r'[ab]/[A-Za-z0-9_./+-]+', name) or any(
                part in ('', '.', '..', '.git') for part in name.split('/')):
            raise ValueError('Unexpected patch path ' + name)
        names.add(name[2:])
    if not names:
        raise ValueError('No patch paths in ' + str(patch))
    return names


def inputs():
    files = {p: set() for p in PROJECTS}
    for project, patches in preflight.PATCHES.items():
        for name in patches:
            files[project].update(patch_files(HERE / name))
    files[DEVICE].update(patch_files(HERE / 'connected/reader.patch'))
    files[FRAMEWORK].update(f'{WM}/{name}' for name in preflight.WATCHDOG)
    files[FRAMEWORK].update(f'{ADB}/{name}' for name in patch_files(HERE / 'hosts/maintenance.patch'))
    files[HOME].add(launcher.LAUNCHER.removeprefix(HOME + '/'))
    return files


def snapshot(source, dest, revision, names):
    """Read only the paths touched by the stack, including any upstream additions."""
    dest.mkdir(parents=True)
    listing = git(source, 'ls-tree', '-r', '-z', revision, '--', *sorted(names))
    for entry in listing.split(b'\0'):
        if not entry:
            continue
        info, name = entry.decode().split('\t', 1)
        mode, kind, oid = info.split()
        if name not in names or mode not in ('100644', '100755') or kind != 'blob':
            raise ValueError('Unexpected source type ' + name)
        path = dest / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(git(source, 'cat-file', 'blob', oid))
        path.chmod(int(mode, 8) & 0o777)


def apply(directory, patch, prefix=None):
    try:
        extra = ['--directory=' + prefix] if prefix else []
        git(directory, 'apply', '--whitespace=error', *extra, HERE / patch)
    except ValueError as error:
        raise ValueError(f'{patch} failed\n{error}') from error


def layers(root):
    for project, patches in preflight.PATCHES.items():
        for patch in patches:
            apply(root / project, patch)
            print('OK', project, patch)
    for name in preflight.WATCHDOG:
        target = root / FRAMEWORK / WM / name
        if target.exists():
            raise ValueError('Upstream now provides ' + name)
        shutil.copyfile(HERE / 'watchdog' / name, target)
    apply(root / DEVICE, 'connected/reader.patch')
    product = root / launcher.PRODUCT
    manager = root / FRAMEWORK / ADB / 'AdbDebuggingManager.java'
    mk, java = usb_maintenance.edit(product.read_text(), manager.read_text())
    product.write_text(mk)
    manager.write_text(java)
    apply(root / FRAMEWORK, 'hosts/maintenance.patch', ADB)
    print('OK connected reader, owner controls and authenticated USB')
    for name, (before, after) in launcher.FILES.items():
        path = root / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != before:
            raise ValueError('Review changed launcher input ' + name)
        changed = launcher.transform(name, path.read_text()).encode()
        if hashlib.sha256(changed).hexdigest() != after:
            raise ValueError('Unexpected launcher output ' + name)
        path.write_bytes(changed)
    print('OK Haretic Quickstep and R1 overlay selection')


def matches(root, expected, files):
    for project, names in files.items():
        for name in names:
            actual, wanted = root / project / name, expected / project / name
            if (actual.resolve() != actual or actual.exists() != wanted.exists()
                    or (wanted.exists() and actual.read_bytes() != wanted.read_bytes())):
                raise ValueError('Applied source differs at ' + str(actual))


def precheck(root, manifest, sources):
    reviewed = manifest_lock.read_lock()
    manifest_lock.verify_pins(reviewed, sources)
    observed = manifest_lock.resolve(ET.parse(manifest).getroot(), sources)
    if manifest_lock.compare(reviewed, observed):
        raise ValueError('Review the changed Android manifest before staging')
    blockers = list(preflight.inspect(root))
    if blockers:
        raise ValueError('\n'.join(blockers))


def stage(root, files, patches, work, write):
    # Validate every project before the first write. Never reset a failed checkout.
    for project in files:
        source = root / project
        if git(source, 'status', '--porcelain', '--untracked-files=normal'):
            raise ValueError('Need clean source ' + project)
        git(source, 'apply', '--check', '--whitespace=error', '-', data=patches[project])
    print('PASS clean source and patch checks')
    if write:
        for project in files:
            print('Applying', project)
            git(root / project, 'apply', '--whitespace=error', '-', data=patches[project])
        matches(root, work, files)
        print('MATCH staged connected sources')


def compose(root, output=None, verify=False, manifest=None, write=False):
    sources = json.loads((HERE / 'sources.json').read_text())
    pins = sources['projects']
    if write and (not manifest or os.getuid() == 0):
        raise ValueError('Use an unprivileged builder and --manifest with --apply')
    if manifest:
        if verify:
            raise ValueError('Use --verify-applied separately after staging')
        precheck(root, manifest, sources)
    files = inputs()
    drift = []
    if output and (output.exists() or output.is_symlink() or root in output.resolve().parents):
        raise ValueError('Select a new output directory outside the Android checkout')
    with tempfile.TemporaryDirectory() as folder:
        scratch = Path(folder).resolve()
        base, work = scratch / 'base', scratch / 'work'
        for project, names in files.items():
            source = root / project
            if source.resolve() != source or Path(git(source, 'rev-parse', '--show-toplevel')
                                                 .decode().strip()).resolve() != source:
                raise ValueError('Expected a separate Git checkout at ' + project)
            revision = git(source, 'rev-parse', 'HEAD').decode().strip()
            if revision != pins[project]['revision']:
                drift.append(f'{project} {revision}')
                print('REVIEW', drift[-1])
            snapshot(source, base / project, revision, names)
        shutil.copytree(base, work)
        trees = {}
        for project in files:
            folder = work / project
            git(folder, 'init', '-q')
            git(folder, 'add', '-f', '--all')
            trees[project] = git(folder, 'write-tree').decode().strip()
        layers(work)
        if verify:
            matches(root, work, files)
            print('MATCH working tree for all affected source paths')
        if drift:
            raise ValueError('Patch rehearsal completed against unpinned revisions. Review before export.')
        patches = {}
        for project in files:
            folder = work / project
            git(folder, 'add', '-f', '--all')
            patch = git(folder, 'diff', '--cached', '--full-index', '--binary', trees[project])
            git(base / project, 'init', '-q')
            git(base / project, 'apply', '--whitespace=error', '-', data=patch)
            patches[project] = patch
        matches(base, work, files)
        if output:
            output.mkdir(mode=0o700)
            exports = {p.replace('/', '-') + '.patch': data for p, data in patches.items()}
            for name, data in exports.items():
                (output / name).write_bytes(data)
            (output / 'SHA256SUMS').write_text(''.join(
                f'{hashlib.sha256(data).hexdigest()}  {name}\n' for name, data in sorted(exports.items())))
        print('PASS replayed', len(patches), 'project patches for', sum(map(len, files.values())),
              'paths. Hardware and private inputs require separate checks.')
        if manifest:
            stage(root, files, patches, work, write)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('android', type=Path)
    parser.add_argument('--output', type=Path, help='New folder for four self-contained Git patches')
    parser.add_argument('--verify-applied', action='store_true', help='Compare the already patched tree')
    parser.add_argument('--manifest', type=Path, help='Also preflight a fresh Linux tree and its repo manifest -r')
    parser.add_argument('--apply', action='store_true', help='Stage source patches after --manifest checks')
    args = parser.parse_args()
    try:
        compose(args.android.resolve(), args.output, args.verify_applied, args.manifest, args.apply)
    except (OSError, ValueError, KeyError, ET.ParseError) as exc:
        sys.exit(f'STOP {exc}')
