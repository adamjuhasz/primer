"""Build offline Linux inputs for a matched engineering update and restore."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

# The isolated builder mounts haretic/increments at /tools-src.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from base import LAYOUT, STOCK, SUPER_BYTES, VERSIONS, check, copy_range, run, sha

STAGE = VERSIONS[3]
DIAGNOSTIC = "haretic-20261228-0600-metering"
RESTORE = "haretic-20261228-0700-restored"
BUILDS = {"restore": RESTORE, "diagnostic": DIAGNOSTIC}
ORIGINAL_VENDOR = "a32962a0aaf026794b597146c6b02058c1aac74f0528904721bec5b432ccf7a1"
# Entire accepted stage 3 images, including AVB footers and padding.
PINS = {
    **STOCK,
    "super.img": "84c7bc0c971fe66a8e0dc4f4595f4e24ea5ffdd4933c487562669888facf8e5a",
    "vbmeta.img": "edf16fa0fc55595d9350fafeaf3c39b7c36c12790247ceb2c694c1c314b83c42",
    "system.img": "61a7e6a5d5829bec9f7f6a7d89dc2b672d5eea4b1957c1782ab88b5030c5f10d",
    "system_ext.img": "a4ee75c12a35d9c92bea981292f4c35999a55f2091e54226eed81d28a7bfd795",
    "product.img": "dbea79eb982cfbbd7c4d7898a697e4359ffb0ddf448f74529eeffc984dadae22",
    "vendor.img": "44d92a7e6d1dfc15565a863265b9066ab972439882073410262249ee8beadaeb",
}
DTBO = "5e803c01c8012f624ef7b2a28c458f49d2b739f27166fc7f96a94df1d0f1cb95"
TOOLS = {
    "external/avb/avbtool.py": "aa080bb3dd613cbbcaea410a8cff62225811fc79a4af05613a63ec3acec7ab92",
    "external/avb/test/data/testkey_rsa4096.pem": "6a224754880a57ab9cbd308267cd157d94cf05a1c8cb851aec4090e045d24121",
    "out/host/linux-x86/bin/fsck.erofs": "ed1580a680ca735b901aa0a6520ec61d99cebeff7aa577729760cb9eadb94639",
    "out/host/linux-x86/bin/lpmake": "14719dd0633b93ab978064eb4e4c82c77448e30492911eea9f2f12154f058f8f",
}


def pinned(path, expected):
    check(path.is_file() and not path.is_symlink() and sha(path) == expected,
          f"unexpected input {path.name}")


def stage3_inputs(stage):
    for filename, expected in PINS.items():
        pinned(stage / "images" / filename, expected)
    pinned(stage / "dtbo.vbmeta", DTBO)


def review(digest):
    check(re.fullmatch("[0-9a-f]{64}", digest) and digest != ORIGINAL_VENDOR,
          "expected the reviewed SHA-256 of a changed raw vendor filesystem")


def raw_input(path, digest):
    review(digest)
    check(path.is_file() and not path.is_symlink(), "expected regular vendor EROFS")
    size = path.stat().st_size
    # avbtool's maximum for this exact 190902272-byte partition and tree profile.
    check(0 < size <= 189321216 and size % 4096 == 0, "invalid vendor length")
    with path.open("rb") as f:
        f.seek(1024)
        magic, bits, blocks = struct.unpack("<I8xB23xI", f.read(40))
    check(magic == 0xE0F5E1E2 and bits == 12 and blocks * 4096 == size,
          "expected a raw 4K EROFS without a footer")
    pinned(path, digest)


def make_super(binary, images, output):
    args = ["--metadata-size", "65536", "--super-name", "super", "--metadata-slots", "3",
            "--device", f"super:{SUPER_BYTES}"]
    for slot in "ab":
        args.extend(["--group", f"r1_dynamic_partitions_{slot}:4294967296"])
    for name, (start, end, _) in LAYOUT.items():
        args.extend(["--partition", f"{name}_a:readonly:{end-start}:r1_dynamic_partitions_a",
                     "--image", f"{name}_a={images / (name + '.img')}",
                     "--partition", f"{name}_b:readonly:0:r1_dynamic_partitions_b"])
    run(binary, *args, "--sparse", "--output", output)


def assemble(tools, stage, output, vendor, vendor_sha256):
    check(os.getuid() != 0, "run as an unprivileged builder")
    raw_input(vendor, vendor_sha256)
    for name, digest in TOOLS.items():
        pinned(tools / name, digest)
    stage3_inputs(stage)
    images = stage / "images"
    binaries = tools / "out/host/linux-x86/bin"
    avb = tools / "external/avb"
    key = avb / "test/data/testkey_rsa4096.pem"  # Same public AOSP development key as stage 3.
    tool = [sys.executable, "-I", avb / "avbtool.py"]
    run(*tool, "verify_image", "--image", images / "vbmeta.img", "--key", key)
    details = subprocess.check_output([*tool, "info_image", "--image", images / "vbmeta.img"],
                                      text=True, timeout=60)
    props = re.findall(r"Prop: (com\.android\.build\.vendor\.\w+) -> '([^']+)'", details)
    check({name.rsplit(".", 1)[1] for name, _ in props} == {"os_version", "fingerprint", "security_patch"}
          and len(props) == 3, "missing stage 3 vendor properties")
    output.mkdir(mode=0o700)
    for kind, version in BUILDS.items():
        dest = output / kind
        dest.mkdir()
        # Keep the AVB verification inputs together, outside the published folder.
        with TemporaryDirectory(dir=dest) as temp:
            work = Path(temp)
            for name in ("boot", "dtbo", *LAYOUT):
                file = name + ".img"
                if name == "vendor" and kind == "diagnostic":
                    copy_range(vendor, 0, work / file, vendor.stat().st_size)
                    pinned(work / file, vendor_sha256)
                    start, end, _ = LAYOUT[name]
                    args = [arg for prop, value in props for arg in ("--prop", f"{prop}:{value}")]
                    run(*tool, "add_hashtree_footer", "--image", work / file, "--partition_name", name,
                        "--partition_size", str(end - start), "--hash_algorithm", "sha1",
                        "--salt", os.urandom(32).hex(), "--do_not_generate_fec", *args)
                    check((work / file).stat().st_size == end - start, "incorrect vendor extent")
                    run(binaries / "fsck.erofs", "--extract", work / file)
                else:
                    shutil.copyfile(images / file, work / file)
                    pinned(work / file, PINS[file])
            args = []
            for path in (work / "boot.img", *(work / (n + ".img") for n in LAYOUT), stage / "dtbo.vbmeta"):
                args.extend(["--include_descriptors_from_image", path])
            vbmeta = work / "vbmeta.img"
            run(*tool, "make_vbmeta_image", "--output", vbmeta, "--algorithm", "SHA256_RSA4096",
                "--key", key, "--padding_size", "65536", "--prop", "com.haretic.version:" + version,
                "--prop", "com.haretic.style:haretic", "--prop", "com.haretic.gapps:false", *args)
            run(*tool, "verify_image", "--image", vbmeta, "--key", key)
            if kind == "restore":
                shutil.copyfile(images / "super.img", dest / "super.img")
                pinned(dest / "super.img", PINS["super.img"])
            else:
                make_super(binaries / "lpmake", work, dest / "super.img")
            vbmeta.rename(dest / "vbmeta.img")
        manifest = {name: sha(dest / name) if name in ("super.img", "vbmeta.img") else STOCK[name]
                    for name in STOCK}
        (dest / "images.json").write_text(json.dumps(manifest, indent=2) + "\n")
        print("HOST assembled", version, "pending independent package verification")


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("tools", "stage", "output"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--vendor", type=Path, required=True)
    parser.add_argument("--vendor-sha256", required=True)
    assemble(**vars(parser.parse_args()))
