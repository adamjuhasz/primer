"""Verify the dedicated connected HOME before sending a signed APK to the Linux builder."""
from pathlib import Path
import argparse
import hashlib
import re
import subprocess
import zipfile

from inspect_apks import FALSE, TRUE, TOOLS, check_home_admin, check_icon, check_return_icon, manifest, require


def inspect(apk, expected_cert):
    report = subprocess.check_output([TOOLS / 'apksigner', 'verify', '--print-certs', apk], text=True)
    require(re.findall(r'^Signer #\d+ certificate SHA-256 digest: ([a-f0-9]{64})$', report, re.M)
            == [expected_cert] and 'Android Debug' not in report, 'Unexpected signing certificate')
    root = manifest(apk)
    require(root.get('package') == 'org.primer.book' and
            root.get('android:versionName') == '0.1.0-dev-connected-os' and
            'android:sharedUserId' not in root.attrib, 'Unexpected connected app identity')
    require(sorted(item.tag for item in root) == ['application', 'queries', 'uses-permission', 'uses-sdk']
            and root.find('uses-permission').attrib == {'android:name': 'android.permission.INTERNET'},
            'Unexpected Android permissions or features')
    app = root.find('application')
    check_return_icon(app)
    require(sorted(item.tag for item in app) == ['activity', 'provider', 'receiver'] and
            app.get('android:name') == 'org.primer.book.ConnectedApplication' and
            'android:permission' not in app.attrib and
            all('android:process' not in item.attrib for item in app.iter()), 'Unexpected application components')
    for name in ('debuggable', 'testOnly', 'allowBackup', 'usesCleartextTraffic', 'defaultToDeviceProtectedStorage'):
        require(app.get('android:' + name, FALSE) == FALSE, 'Unsafe ' + name)
    check_icon(apk, app)
    check_home_admin(apk, app)
    provider = app.find('provider')
    require(not len(provider) and provider.attrib == {
        'android:name': 'org.primer.book.SeedProvider',
        'android:authorities': 'org.primer.book.setup',
        'android:permission': 'android.permission.DUMP',
        'android:exported': TRUE,
    }, 'Unexpected setup provider')
    with zipfile.ZipFile(apk) as archive:
        names = archive.namelist()
        require(len(names) == len(set(names)) and not any(p.startswith(('assets/', 'lib/')) for p in names)
                and [p for p in names if p.endswith('.dex')] == ['classes.dex'], 'Unexpected APK contents')
        code = archive.read('classes.dex')
        for marker in (b'https://openrouter.ai/api/v1', b'flux-3-image-klein', b'deepseek-v4.1-flash-1214',
                       b'AndroidKeyStore', b'.SIDE_CLICK', b'android.permission.DUMP'):
            require(marker in code, 'Missing connected feature ' + marker.decode())
        for marker in (b'HeartbeatService', b'HomeActivity', b'TEST_CRASH', b'TEST_STALL', b'test-v1',
                       b'inferences', b'offline fixture received', b'FireflyTest'):
            require(marker not in code, 'Unexpected test or export surface ' + marker.decode())
        for name in names:
            require(not re.search(rb'sk-or-v1-[0-9a-fA-F]{64}', archive.read(name)), 'Embedded token')
        wave = [name for name in names if name.endswith('.wav')]
        raw = Path('android/app/src/connectedLab/res/raw')
        require(len(wave) == 2 and all(archive.getinfo(w).compress_type == zipfile.ZIP_STORED for w in wave)
                and {archive.read(w) for w in wave} == {(raw / w).read_bytes() for w in ('firefly.wav', 'wait_soft.wav')},
                'Missing reader sound')
    print('PASS_HOST dedicated connected HOME sha256', hashlib.sha256(apk.read_bytes()).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', type=Path)
    parser.add_argument('--cert-sha256', required=True)
    args = parser.parse_args()
    inspect(args.apk, args.cert_sha256)
