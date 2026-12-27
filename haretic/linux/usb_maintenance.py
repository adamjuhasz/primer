"""Stage USB maintenance access over the private connected R1 checkpoint."""
import argparse
import base64
import hashlib
import os
from pathlib import Path
import tempfile

PRODUCT = "device/rabbit/r1/haretic_r1.mk"
MANAGER = "frameworks/base/services/core/java/com/android/server/adb/AdbDebuggingManager.java"
KEYS = "device/rabbit/r1/primer/maintenance.pub"
BASE = {
    PRODUCT: "298565f9c0f78c091616ee171d2302de057f821c88ca4ff610b40a262b2bcc29",
    MANAGER: "80a9ee6748cb7d5c3058ca3f2a32bf4ee03a96496c4313fb789579b0c9bbe522",
    "device/rabbit/r1/primer/PrimerBook.apk": "4507a0e6e6f3458e02e0198d1eea71b0aea90c4e5c739228c8144463f26d4aac",
}


def public_keys(files):
    """Accept only individual adb public keys. Drop account and hostname comments."""
    keys = set()
    for path in files:
        if path.suffix != ".pub" or path.is_symlink() or not 700 <= path.stat().st_size <= 4096:
            raise ValueError("Expected a single adbkey.pub file")
        lines = path.read_bytes().splitlines()
        if len(lines) != 1 or not lines[0].split():
            raise ValueError("Expected one public key per file")
        token = lines[0].split()[0]
        data = base64.b64decode(token, validate=True)
        if (len(data) != 524 or base64.b64encode(data) != token
                or int.from_bytes(data[:4], "little") != 64
                or int.from_bytes(data[-4:], "little") != 65537):
            raise ValueError("Expected a 2048-bit Android ADB public key")
        modulus = int.from_bytes(data[8:264], "little")
        if (modulus.bit_length() != 2048 or not modulus & 1
                or (int.from_bytes(data[4:8], "little") * modulus + 1) % (1 << 32)
                or int.from_bytes(data[264:520], "little") != pow(2, 4096, modulus)):
            raise ValueError("Malformed ADB public key")
        keys.add(token)
    if not keys:
        raise ValueError("At least one public key is required")
    return b"".join(key + b" primer@maintenance\n" for key in sorted(keys))


def edit(product, manager):
    # The user build already sets ro.adb.secure=1 in ADDITIONAL_SYSTEM_PROPERTIES.
    old = "PRODUCT_SYSTEM_PROPERTIES += ro.adb.secure=1 "
    new = """# Normal user build with authenticated USB maintenance. No wireless listener.
PRODUCT_PACKAGES += com.android.adbd Shell
PRODUCT_COPY_FILES += device/rabbit/r1/primer/maintenance.pub:$(TARGET_COPY_OUT_PRODUCT)/etc/security/adb_keys
PRODUCT_SYSTEM_PROPERTIES += persist.sys.usb.config=adb ro.primer.usb_enrolled_only=true """
    case = "                case MESSAGE_ADB_CONFIRM -> {\n"
    deny = """                    // adbd already authenticated known keys. Never ask the child to enroll a host.
                    if (android.os.SystemProperties.getBoolean("ro.primer.usb_enrolled_only", false)) {
                        mThread.sendResponse("NO");
                        logAdbConnectionChanged(AdbProtoEnums.USER_DENIED);
                        break;
                    }
"""
    if product.count(old) != 1 or manager.count(case) != 1:
        raise ValueError("Unexpected connected input")
    return product.replace(old, new), manager.replace(case, case + deny)


def stage(root, files, apply):
    if os.getuid() == 0 or not (root.parent / "integrated").is_file():
        raise ValueError("Run as builder on the integrated checkout")
    for name, digest in BASE.items():
        path = root / name
        if path.resolve() != path or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Unexpected connected source at {name}")
    if (root / KEYS).exists() or (root / KEYS).is_symlink():
        raise ValueError("Unexpected existing key file")
    keys = public_keys(files)
    product, manager = edit((root / PRODUCT).read_text(), (root / MANAGER).read_text())
    for name, content in [(KEYS, keys), (MANAGER, manager.encode()), (PRODUCT, product.encode())]:
        path = root / name
        print(hashlib.sha256(content).hexdigest(), name)
        if apply:
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
                tmp.write(content)
            os.replace(tmp.name, path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("android", type=Path)
    parser.add_argument("public", type=Path, nargs="+")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    stage(args.android.resolve(), args.public, args.apply)
