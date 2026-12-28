"""Opt in to the lower priority system launcher on the connected, branded R1 tree."""
import argparse
import hashlib
import os
from pathlib import Path
import tempfile

PRODUCT = 'device/rabbit/r1/haretic_r1.mk'
READER = 'device/rabbit/r1/primer/Android.bp'
LAUNCHER = 'packages/apps/Launcher3/AndroidManifest.xml'

# Pin both sides. An upstream change to the first intent filter needs a fresh review.
FILES = {
    PRODUCT: ('92abf389ebf92eb64086c6cb8a08f02adf6e61a3a43c86451f4643172709e650',
              '28b34595cb012f9a7b552b345eedc5b3f221671f937e88ed86e910a5df6ae9e5'),
    READER: ('5a4c5dd6793e6c284795a163e0d4db7e42bc8085be58687c960bbbf938ccd611',
             'e40d85ee01ea84297a394ed84d19dbf5a69c006639b99650bc6e48e1faf06a10'),
    LAUNCHER: ('889a7b28e49c8a85e603b8e780b9e9c362e52e9cca969b6aeb1ce76d698c8658',
               'aa9678a5de2a199e0a04f4920e0567de7040cbcce5c6b346545a270797201b09'),
}


def transform(name, data):
    if name == PRODUCT:
        return data.replace('PRODUCT_PACKAGES += com.android.adbd Shell\n',
                            'PRODUCT_PACKAGES += com.android.adbd Shell Launcher3\n')
    if name == READER:
        return data.replace('"Launcher3", "Launcher3QuickStep"', '"Launcher3QuickStep"')
    if name != LAUNCHER:
        raise ValueError('Unexpected build input')
    clean = ''.join(line for line in data.splitlines(keepends=True) if 'android:debuggable="true"' not in line)
    return clean.replace('<intent-filter>', '<intent-filter android:priority="-10">', 1)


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
    print('Checked connected Launcher3 profile')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('android', type=Path)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    stage(args.android.resolve(), args.apply)
