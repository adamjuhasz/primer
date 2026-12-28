"""Build the host-testable subset of PrimerOS. No repo sync, signing or device I/O."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib.request import urlopen
from branding.boot import build as build_branding
from power.test import stage as power_sources
from preflight import PATCHES, WATCHDOG
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CACHE = ROOT / '.local/haretic'
DEVICE = 'device/rabbit/r1'
FRAMEWORK = 'frameworks/base'
MAKE = 'build/make'
SOURCES = json.loads((HERE / 'sources.json').read_text())
PINS = SOURCES['projects']
SNIPPETS = {
    'face/Android.bp': (FRAMEWORK, 'services/core/Android.bp',
        'c5ab00e2ea3b3edd06d18e5d1d871c5001953a5a48ba1bd1433cdb1b662fbb5e'),
    'face/FaceService.java': (FRAMEWORK, 'services/core/java/com/android/server/biometrics/sensors/face/FaceService.java',
        '55ec814602c3dd5fee930a647a2f7259f5e26640a277a17ef86445bd86a11b6f'),
    'face/FaceProvider.java': (FRAMEWORK, 'services/core/java/com/android/server/biometrics/sensors/face/aidl/FaceProvider.java',
        '76a09c5c0bffd716133bcf7ac73057016e109536d50aa8931cadfee310370291'),
    'face/Sensor.java': (FRAMEWORK, 'services/core/java/com/android/server/biometrics/sensors/face/aidl/Sensor.java',
        '46b797787038c98efda25ae8c20e592d6823a8d3e459f6d2c59f12fd71f616bb'),
    'face/FaceUnlockHelper.java': (FRAMEWORK, 'services/core/java/com/android/server/libremobileos/FaceUnlockHelper.java',
        'fd58d74f492ce3249c9b9d3244da04f035bf42661e19c08d3cc2ea2786e9ab3d'),
    'build-make/base_system.mk': (MAKE, 'target/product/base_system.mk',
        'b06fc13b0948afec30d76a47eeaa12e1762254d50c5a223c86d71e56819ab980'),
    'sdk.mk': ('vendor/lineage', 'config/lineage_sdk_common.mk',
        '83117467e347e494f5da1fc85e7b6ebf9b5dc98a6cadae1654dcaeb70a6e909b'),
}
APK = ROOT / 'android/app/build/outputs/apk/appliance/app-appliance-unsigned.apk'
BUNDLE = CACHE / 'PrimerOS-source.zip'


def check(condition, reason):
    if not condition:
        raise SystemExit(reason)


def run(*args, cwd=ROOT):
    return subprocess.run(args, cwd=cwd, check=True, text=True, stdout=subprocess.PIPE).stdout


def sha(data):
    return hashlib.sha256(data).hexdigest()


def prepare(fetch):
    CACHE.mkdir(parents=True, exist_ok=True)
    pin = PINS[DEVICE]
    repo = CACHE / 'device'
    if fetch and not repo.exists():
        run('git', 'init', '-q', repo)
        run('git', 'fetch', '--depth=1', '--no-tags', 'https://github.com/'+pin['repository']+'.git',
            pin['revision'], cwd=repo)
        run('git', 'checkout', '--detach', pin['revision'], cwd=repo)
    check((repo / '.git').is_dir() and not repo.is_symlink(), 'Missing device source. Run make fetch-haretic')
    run('git', 'cat-file', '-e', pin['revision']+'^{commit}', cwd=repo)
    for name, (project, path, digest) in SNIPPETS.items():
        target = CACHE / name
        source = PINS[project]
        if fetch and not target.exists():
            url = 'https://raw.githubusercontent.com/{repository}/{revision}/'.format(**source) + path
            with urlopen(url, timeout=30) as stream:
                data = stream.read(131072)
            check(sha(data) == digest, f'Bad download {name}')
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open('xb') as output:
                output.write(data)
        check(target.is_file() and not target.is_symlink() and sha(target.read_bytes()) == digest,
              f'Missing or wrong {name}. Run make fetch-haretic for missing files.')
    subprocess.run([sys.executable, HERE/'fetch.py'] + (['--fetch'] if fetch else []), check=True)


def stage(root):
    # Never use uncommitted checkout contents or modify the source cache.
    repo = CACHE / 'device'
    device = root / DEVICE
    device.mkdir(parents=True)
    archive = root / 'device.tar'
    run('git', 'archive', '--output', archive, PINS[DEVICE]['revision'], cwd=repo)
    run('tar', '-xf', archive, cwd=device)
    archive.unlink()
    for name, (project, path, _) in SNIPPETS.items():
        dest = root / project / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(CACHE/name, dest)
    files = SOURCES['frameworkFiles']
    wm = root / FRAMEWORK / files['directory']
    wm.mkdir(parents=True)
    for name in files['sha256']:
        shutil.copyfile(ROOT/'.local/framework'/name, wm/name)
    for name in WATCHDOG:
        shutil.copyfile(HERE/'watchdog'/name, wm/name)
    power_sources(root/FRAMEWORK, False)
    for project, patches in PATCHES.items():
        work = root / project
        run('git', 'init', '-q', cwd=work)
        for patch in patches:
            path = HERE / patch
            run('git', 'apply', '--check', '--whitespace=error', path, cwd=work)
            run('git', 'apply', '--whitespace=error', path, cwd=work)
            print('Applied', patch, 'to', project, PINS[project]['revision'])
    # Cross-check boot, input, health, charging, thermal and power files against upstream.
    protected = ('charging/', 'thermal/', 'power/', 'health/', 'keylayout/', 'idc/', 'rootdir/')
    for name in run('git', 'ls-tree', '-r', '--name-only', PINS[DEVICE]['revision'], cwd=repo).splitlines():
        if name.startswith(protected):
            if name == 'rootdir/ueventd.r1.rc':
                # Only remove the two imports whose products are absent.
                original = run('git', 'show', PINS[DEVICE]['revision']+':'+name, cwd=repo)
                start = original.index('# Modem device nodes')
                end = original.index('# Video codec node', start)
                check((device/name).read_text() == original[:start] + original[end:],
                      'Unexpected device access rule change')
                continue
            expected = run('git', 'rev-parse', PINS[DEVICE]['revision']+':'+name, cwd=repo)
            check(expected == run('git', 'hash-object', device/name, cwd=device), f'Changed input {name}')
    build_branding(root)
    for name in ('bootanimation.zip', 'shutdownanimation.zip'):
        shutil.copyfile(root/name, device/'primer'/name)
    shutil.copyfile(APK, device/'primer/PrimerBook.apk')
    return device


def overlays(device, output):
    sdk = Path(os.environ['ANDROID_HOME'])
    tool = sdk / 'build-tools/35.0.0/aapt2'
    for module, checks in {
        'FrameworksResR1': {'config_showNavigationBar':'false', 'config_longPressOnPowerBehavior':'1',
            'config_doublePressOnPowerBehavior':'0', 'config_r1SideButtonInput':'false',
            'config_scrollWheelInputDevices':'(array) size=0', 'config_globalActionsList':'(array) size=2'},
        'SystemUIR1': {'config_restrictPowerMenuActions':'true', 'config_r1CompactQs':'false',
            'config_wheelTaskbar':'false', 'config_powerMenuPinnedApps':'false',
            'config_lastBatteryWarningLevel':'3'},
        'LineageSdkR1': {'config_defaultChargingControlMode':'3',
                         'config_powerMenuDefaultPinnedApps':'(array) size=0'},
    }.items():
        src = device/'overlay'/module
        flat, apk = output/(module+'.zip'), output/(module+'.apk')
        run(tool, 'compile', '--dir', src/'res', '-o', flat)
        run(tool, 'link', '-I', sdk/'platforms/android-36/android.jar', '--manifest',
            src/'AndroidManifest.xml', '--auto-add-overlay', '-o', apk, flat)
        dump = run(tool, 'dump', 'resources', apk)
        for name, value in checks.items():
            check('/'+name+'\n      () '+value+'\n' in dump, f'Unexpected compiled resource {name}')
        print('Compiled and inspected', module, sha(apk.read_bytes()))


def package(output):
    files = {name: (HERE/name).read_bytes() for name in
             ['sources.json','primer.xml','audit_image.py','preflight.py','README.md',
              'resolved.lock','check_upstream.py','manifest_lock.py','compose.py','UPSTREAM.md',
              'connected/reader.patch','hosts/maintenance.patch'] + sum(PATCHES.values(), [])}
    files['linux/prepare_release.sh'] = (HERE/'linux/prepare_release.sh').read_bytes()
    files['release-inputs.sha256'] = (HERE/'release-inputs.sha256').read_bytes()
    for item in sorted((HERE/'linux').glob('*.py')):
        files['linux/'+item.name] = item.read_bytes()
    for name in WATCHDOG:
        files['watchdog/'+name] = (HERE/'watchdog'/name).read_bytes()
    files['PrimerBook.apk'] = APK.read_bytes()
    files['Primer-Boot.png'] = (ROOT/'Primer-Boot.png').read_bytes()
    for name in ('bootanimation.zip', 'shutdownanimation.zip'):
        files[name] = (output/name).read_bytes()
    for name in ('BootPixels.java', 'boot.py', 'early.py'):
        files['branding/'+name] = (HERE/'branding'/name).read_bytes()
    for apk in output.glob('*.apk'):
        files['host-checks/'+apk.name] = apk.read_bytes()
    files['SHA256SUMS'] = ''.join(f'{sha(data)}  {name}\n' for name, data in sorted(files.items())).encode()
    with ZipFile(output/BUNDLE.name, 'w') as bundle:
        for name, data in sorted(files.items()):
            bundle.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    with ZipFile(output/BUNDLE.name) as bundle:
        check(all(bundle.read(k) == v for k,v in files.items()), 'Source bundle mismatch')
    (output/BUNDLE.name).replace(BUNDLE)
    print('HOST source integration bundle', BUNDLE, sha(BUNDLE.read_bytes()))
    print('NOT_RUN Android system image, boot, signing, hardware. No flashable output.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fetch', action='store_true', help='Only populate missing pinned sources')
    args = parser.parse_args()
    prepare(args.fetch)
    if args.fetch:
        with tempfile.TemporaryDirectory() as path:
            power_sources(Path(path), True)
    else:
        subprocess.run([sys.executable, HERE/'inspect_apks.py'], cwd=ROOT, check=True)
        with tempfile.TemporaryDirectory(dir=CACHE) as path:
            root = Path(path)
            device = stage(root)
            overlays(device, root)
            subprocess.run([sys.executable, HERE/'tests/wheel/check.py', device], check=True)
            subprocess.run([sys.executable, HERE/'product_test.py', root], check=True)
            package(root)
