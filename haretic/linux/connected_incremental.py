"""Stage the signed reader and button delta over the archived Dec 27 appliance tree."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile

BASE = {
    "device/rabbit/r1/primer/Android.bp": "c4a8add26aa125a4a1a4a2242f86e291ee1d8a3bb405bbf60dc512e85c6cdd84",
    "device/rabbit/r1/primer/PrimerBook.apk": "fcb501d84efaecd14fc8c4ef175b511d69b0900527e0ff9edfe914b9df48b9a9",
    "device/rabbit/r1/haretic_r1.mk": "a70c1959021fcafc6dd9a5ca1b045b36f12233f6f5b3c76fccdb5c96a1cdb024",
    "device/rabbit/r1/overlay/FrameworksResR1/res/values/config.xml": "9b0bfe481691df7c68f85d372b9fbfaa44f747f0d16b70f9d1e401ef17d2b400",
    "frameworks/base/services/core/java/com/android/server/policy/PhoneWindowManager.java": "7e473a951711d41b27c2f802153fc34c13ad323d367b6d5696bf68ec61be0a8b",
    "frameworks/base/services/core/java/com/android/server/wm/PrimerWatchdog.java": "a40e74cfef953df9d9550b286f006c30b49ef4cec070fe1118a59549944496d6",
}


def change(data, old, new):
    if data.count(old) != 1:
        raise ValueError(f"Expected one occurrence of {old!r}")
    return data.replace(old, new)


def stage(root, bundle, apk_hash, apply):
    if os.getuid() == 0 or not (root.parent / "integrated").is_file():
        raise ValueError("Run as the build user on the integrated checkout")
    values = {}
    for name, expected in BASE.items():
        path = root / name
        if path.resolve() != path or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Unexpected baseline at {name}")
        values[path] = path.read_bytes()
    bp, apk, product, overlay, policy, watchdog = values
    payload = (bundle / "PrimerBook.apk").read_bytes()
    if not re.fullmatch("[a-f0-9]{64}", apk_hash) or hashlib.sha256(payload).hexdigest() != apk_hash:
        raise ValueError("Wrong signed input")
    values[apk] = payload
    values[bp] = change(values[bp], b"default_dev_cert: true,", b"preprocessed: true,")
    values[bp] = change(values[bp], b"Unsigned appliance input. Must be re-signed with a dedicated key before release.",
                        b"Locally signed connected engineering input. Preserve the original APK.")
    values[product] = change(values[product], b"ro.control_privapp_permissions=enforce\n",
                             b"ro.control_privapp_permissions=enforce ro.primer.side_click=true\n")
    values[overlay] = change(values[overlay], b'config_shortPressOnPowerBehavior">1</integer>',
                             b'config_shortPressOnPowerBehavior">0</integer>\n'
                             b'    <bool name="config_defaultEmergencyGestureEnabled">false</bool>')
    # SystemUI is already patched in this snapshot. Stage just the policy hunk in isolation.
    patch = (bundle / "primer-power.patch").read_bytes()
    start = patch.index(b"--- a/services/core/java/com/android/server/policy/PhoneWindowManager.java\n")
    with tempfile.TemporaryDirectory() as temp:
        target = Path(temp) / policy.name
        target.write_bytes(values[policy])
        subprocess.run(["patch", "--batch", "--forward", "--fuzz=0", policy.name],
                       cwd=temp, input=patch[start:], check=True)
        values[policy] = target.read_bytes()
    if values[policy].count(b"notifyPrimerSideClick(") != 2:
        raise ValueError("Missing side button relay")
    for path, data in values.items():
        print(hashlib.sha256(data).hexdigest(), path.relative_to(root))
        if apply and path != watchdog:
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
                f.write(data)
            os.replace(f.name, path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("android", type=Path)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("signed_apk_sha256")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    stage(args.android.resolve(), args.bundle.resolve(), args.signed_apk_sha256, args.apply)
