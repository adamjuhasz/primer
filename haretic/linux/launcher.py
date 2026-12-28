"""Opt in to the lower priority system launcher on the connected, branded R1 tree."""
import argparse
import hashlib
import os
from pathlib import Path
import tempfile

PRODUCT = 'device/rabbit/r1/haretic_r1.mk'
READER = 'device/rabbit/r1/primer/Android.bp'
LAUNCHER = 'packages/apps/Launcher3/quickstep/AndroidManifest-launcher.xml'

# Pin both sides. An upstream change to the first intent filter needs a fresh review.
FILES = {
    PRODUCT: ('92abf389ebf92eb64086c6cb8a08f02adf6e61a3a43c86451f4643172709e650',
              'eb33052945c985f81fcc72ddf75d297fa266fa9570c2276cbcbc002868ecd3d2'),
    READER: ('5a4c5dd6793e6c284795a163e0d4db7e42bc8085be58687c960bbbf938ccd611',
             '5cb4fde351d65e77065c40c7296070afe17f0c31beb4ebf969ccf2a0c1918bbb'),
    LAUNCHER: ('2bb0ea716fc0671736c3ce0b75d4066547e997dc4fcbaa2887c91afcf31a7831',
               '95d8585a2438672c2a392e2c787d8b4cceebf79b1899657a409c3df1ec73b19f'),
}


def transform(name, data):
    if name == PRODUCT:
        return data.replace('PRODUCT_PACKAGES += com.android.adbd Shell\n',
                            'PRODUCT_PACKAGES += com.android.adbd Shell Launcher3QuickStep LauncherR1\n')
    if name == READER:
        return data.replace('"Launcher3", "Launcher3QuickStep"', '"Launcher3"')
    if name != LAUNCHER:
        raise ValueError('Unexpected build input')
    return data.replace('<intent-filter>', '<intent-filter android:priority="-10">', 1)


def stage(root, apply):
    if os.getuid() == 0 or not (root.parent / 'integrated').is_file():
        raise ValueError('Use the unprivileged integrated checkout')
    changes = {}
    for name, (before, after) in FILES.items():
        path = root / name
        if path.resolve() != path:
            raise ValueError('Unexpected link ' + name)
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest == after:
            continue
        if digest != before:
            raise ValueError('Unknown input ' + name)
        output = transform(name, data.decode()).encode()
        if hashlib.sha256(output).hexdigest() != after:
            raise ValueError('Wrong output ' + name)
        changes[path] = output
    for path, output in changes.items():
        print('Staging' if apply else 'Would stage', path.relative_to(root))
        if apply:
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
                temp.write(output)
            os.replace(temp.name, path)
    print('Checked connected Haretic Quickstep profile')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('android', type=Path)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    stage(args.android.resolve(), args.apply)
