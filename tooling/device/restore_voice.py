"""HOST only. A forward return to the exact stage 4 filesystems after stage 5."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_increment as checks
from haretic.increments.base import LAYOUT, STOCK, VERSIONS, check, sha

STAGE = checks.LOCAL / "increments/host-run/base4"
OUTPUT = checks.LOCAL / "raw-build/rollback"
SOURCE = VERSIONS[5]
RETURN = "haretic-20261229-1800-restored"
PINS = {**STOCK,
        "super.img": "1b6eee515f7fcb2d80ea8493af69feaeb106d431b23f09ccb630afba74606f1d",
        "vbmeta.img": "a83abd3215195a8de2fb39b41eb58fb6e9037e6850ed29bfdcff4994b382663f"}
PARTS = {
    "system.img": "28c2d368aefda8def35362022c0bfacda86cc4801d03188d528584c01caa45d1",
    "system_ext.img": "a4ee75c12a35d9c92bea981292f4c35999a55f2091e54226eed81d28a7bfd795",
    "product.img": "569bbe8298fe930d44da66c0391c6f0a531f557601f5f76b520af78c4996e6b4",
    "vendor.img": "44d92a7e6d1dfc15565a863265b9066ab972439882073410262249ee8beadaeb",
}
AVB = checks.AVB / "avbtool.py"
KEY = checks.AVB / "test/data/testkey_rsa4096.pem"


def pinned(path, expected):
    check(path.resolve() == path and path.is_file() and sha(path) == expected, "Wrong input " + path.name)


def metadata(old, new):
    check(old[:256] == new[:256] and old[4032:] == new[4032:], "Changed AVB header, key or padding")
    expected = [(tag, checks.expected_descriptor(tag, body, VERSIONS[4], RETURN) if tag == 0 else body)
                for tag, body in checks.descriptors(old)]
    check(expected == list(checks.descriptors(new)), "Unexpected AVB descriptor change")
    check(checks.ranges(new).keys() == LAYOUT.keys(), "Changed logical partition set")


def inputs():
    for name, digest in {**PINS, **PARTS}.items():
        pinned(STAGE / "images" / name, digest)
    pinned(STAGE / "dtbo.vbmeta", "5e803c01c8012f624ef7b2a28c458f49d2b739f27166fc7f96a94df1d0f1cb95")
    # The existing verifier pins avbtool and the public AOSP development test key.
    checks.verify_images(STAGE / "images")


def assemble(api, folder):
    images = STAGE / "images"
    args = []
    for path in (images / "boot.img", *(images / (p + ".img") for p in LAYOUT), STAGE / "dtbo.vbmeta"):
        args.extend(["--include_descriptors_from_image", path])
    vb = folder / "vbmeta.img"
    subprocess.run([sys.executable, "-IB", AVB, "make_vbmeta_image", "--output", vb,
                    "--algorithm", "SHA256_RSA4096", "--key", KEY, "--padding_size", "65536",
                    "--prop", "com.haretic.version:" + RETURN, "--prop", "com.haretic.style:haretic",
                    "--prop", "com.haretic.gapps:false", *args], check=True, timeout=120)
    metadata((images / "vbmeta.img").read_bytes(), vb.read_bytes())
    shutil.copyfile(images / "super.img", folder / "super.img")
    pinned(folder / "super.img", PINS["super.img"])
    record = {**PINS, "vbmeta.img": sha(vb)}
    (folder / "images.json").write_text(json.dumps(record, indent=2) + "\n")
    files = {key: str((folder if key in ("super", "vbmeta") else images) / name)
             for key, name, _ in api.package.IMAGES}
    archive = folder / api.package.file_name(RETURN, False, False)
    print("HOST packing verified stage 4 inputs", archive.name, flush=True)
    api.package.build(str(archive), files, RETURN, threads=5)
    return archive


def manifest(api, pkg, record):
    check(pkg.version == RETURN and all(pkg.manifest[f] is False for f in ("root", "gapps", "aosp")),
          "Wrong version or variant")
    check(set(record) == set(PINS) and set(pkg.manifest["images"]) == {k for k, _, _ in api.package.IMAGES},
          "Image set mismatch")
    for key, name, _ in api.package.IMAGES:
        check(pkg.manifest["images"][key]["sha256"] == record[name], "Manifest mismatch " + name)
        if key != "vbmeta":
            check(record[name] == PINS[name], "Protected image changed " + name)


def simulate(api, pkg):
    stock = checks.checked_stock(api)
    baseline = checks.update(api, stock, stock)
    sim = checks.update(api, SimpleNamespace(version=SOURCE), pkg)
    check(sim.order == baseline.order and sim.counts == baseline.counts, "Update operation drift")
    print("PASS HOST simulated update", SOURCE, "->", RETURN, len(sim.order), sim.order)


def verify(api, archive, digest):
    folder = archive.parent
    pinned(archive, digest)
    record = json.loads((folder / "images.json").read_text())
    pinned(folder / "super.img", PINS["super.img"])
    pinned(folder / "vbmeta.img", record["vbmeta.img"])
    with TemporaryDirectory(dir=folder) as temp:
        pkg = api.package.Package(str(archive), unpack_root=temp)
        manifest(api, pkg, record)
        check(pkg.verify(progress=lambda done, total: checks.require(done <= total)), "Unpack failed")
        vb = pkg.read("vbmeta")
        metadata((STAGE / "images/vbmeta.img").read_bytes(), vb)
        props, _ = api.flow.avb_parse(vb)
        check(props["com.haretic.version"] == RETURN, "Wrong AVB version")
        checks.check_primer_verity(pkg.read("boot"), vb)
        unpacked = Path(pkg.folder)
        _, partitions = checks.inspect_super(api, pkg, unpacked)
        for name, pin in PARTS.items():
            pinned(unpacked / name, pin)
        for name, summary in partitions.items():
            print("PASS HOST", name, "payload bytes, SHA-256, tree SHA-256", summary)
        checks.verify_images(unpacked)
        boot = subprocess.check_output([sys.executable, "-IB", AVB, "calculate_vbmeta_digest",
                                        "--hash_algorithm", "sha256", "--image", unpacked / "vbmeta.img"],
                                       text=True, timeout=60).strip()
        check(re.fullmatch("[a-f0-9]{64}", boot), "Invalid boot digest")
        simulate(api, pkg)
    pinned(archive, digest)
    return boot


def run(expected=None):
    check(os.getuid() != 0 and OUTPUT.resolve() == OUTPUT, "Use private unprivileged host paths")
    os.umask(0o077)
    api = checks.pinned_installer()
    check(api.flow.version_date(RETURN) > api.flow.version_date(SOURCE), "Recovery must be newer")
    name = api.package.file_name(RETURN, False, False)
    if expected is None:
        OUTPUT.mkdir(mode=0o700)
    inputs()
    if expected is None:
        with TemporaryDirectory(dir=OUTPUT) as staging:
            archive = assemble(api, Path(staging))
            digest = sha(archive)
            boot = verify(api, archive, digest)
            for filename in ("super.img", "vbmeta.img", "images.json", name):
                (archive.parent / filename).rename(OUTPUT / filename)
            (OUTPUT / "bootdigest").write_text(boot + "\n")
            (OUTPUT / "SHA256SUMS").write_text(f"{digest}  {name}\n")
    else:
        digest = expected
        boot = verify(api, OUTPUT / name, digest)
        check((OUTPUT / "bootdigest").read_text().strip() == boot and
              (OUTPUT / "SHA256SUMS").read_text().split() == [digest, name], "Receipt mismatch")
    print("PASS HOST", name, digest, "boot", boot)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-sha256", help="Recheck an existing archive against an independent digest")
    run(parser.parse_args().verify_sha256)
