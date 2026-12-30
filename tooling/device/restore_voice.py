"""HOST only. Forward return to the exact preceding filesystems after stages 5–7."""
import argparse
from dataclasses import dataclass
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


@dataclass(frozen=True)
class Recovery:
    stage: int
    source: str
    target: str
    base: Path
    output: Path
    pins: dict
    parts: dict

    @property
    def previous(self):
        return VERSIONS[self.stage - 1]


LEGACY = Recovery(5, SOURCE, RETURN, STAGE, OUTPUT, PINS, PARTS)
HOLD = Recovery(
    6, VERSIONS[6], "haretic-20261230-0210-primerlink",
    checks.LOCAL / "increments/host-run/base5-linked",
    checks.LOCAL / "increments/return6",
    {**STOCK,
     "super.img": "8bde30fad6c90987d479fabc65dc9f84d8c4caa93f61b32381c1501107108410",
     "vbmeta.img": "9ba39e40869c9a82faadf1b667da7a8d113f91beaa74c3aedc8859d0dba571e3"},
    {**PARTS,
     "system.img": "2dc40985f994267408507f8b081d8ae77b1038fc09e65d756b61d0fdea18b726",
     "product.img": "da8a0d3d481684971298c326d89c3a91c30ce592a530c9fa4a41a31f43a9d1f5"},
)
GESTURES = Recovery(
    7, VERSIONS[7], "haretic-20261230-0420-primerhold",
    checks.LOCAL / "increments/host-run/base6-hold",
    checks.LOCAL / "increments/return7",
    {**STOCK,
     "super.img": "c1180fbbcb8b131797718738bdc42a543b6f40ecbd5144064fb2471d2858b443",
     "vbmeta.img": "2b3861e40ccede3c41c2729f6a0352fa0187b98cad7114d34c771b69dc05a60a"},
    {**PARTS,
     "system.img": "054cd2f0c3609de25af7b1c1fb91d4618edc60625963955d0bbce69c17515bdb",
     "product.img": "b1aa58148b5550f0ef817e59b8cee74fea49b65136b4716f7bd2ac9dd2c20a04"},
)
RECOVERY = {plan.stage: plan for plan in (LEGACY, HOLD, GESTURES)}

AVB = checks.AVB / "avbtool.py"
KEY = checks.AVB / "test/data/testkey_rsa4096.pem"


def pinned(path, expected):
    check(path.resolve() == path and path.is_file() and sha(path) == expected, "Wrong input " + path.name)


def metadata(old, new, plan=LEGACY):
    check(old[:256] == new[:256] and old[4032:] == new[4032:], "Changed AVB header, key or padding")
    expected = [(tag, checks.expected_descriptor(tag, body, plan.previous, plan.target) if tag == 0 else body)
                for tag, body in checks.descriptors(old)]
    check(expected == list(checks.descriptors(new)), "Unexpected AVB descriptor change")
    check(checks.ranges(new).keys() == LAYOUT.keys(), "Changed logical partition set")


def inputs(plan=LEGACY):
    for name, digest in {**plan.pins, **plan.parts}.items():
        pinned(plan.base / "images" / name, digest)
    pinned(plan.base / "dtbo.vbmeta", "5e803c01c8012f624ef7b2a28c458f49d2b739f27166fc7f96a94df1d0f1cb95")
    # The existing verifier pins avbtool and the public AOSP development test key.
    checks.verify_images(plan.base / "images")


def assemble(api, folder, plan=LEGACY):
    images = plan.base / "images"
    args = []
    for path in (images / "boot.img", *(images / (p + ".img") for p in LAYOUT), plan.base / "dtbo.vbmeta"):
        args.extend(["--include_descriptors_from_image", path])
    vb = folder / "vbmeta.img"
    subprocess.run([sys.executable, "-IB", AVB, "make_vbmeta_image", "--output", vb,
                    "--algorithm", "SHA256_RSA4096", "--key", KEY, "--padding_size", "65536",
                    "--prop", "com.haretic.version:" + plan.target, "--prop", "com.haretic.style:haretic",
                    "--prop", "com.haretic.gapps:false", *args], check=True, timeout=120)
    metadata((images / "vbmeta.img").read_bytes(), vb.read_bytes(), plan)
    shutil.copyfile(images / "super.img", folder / "super.img")
    pinned(folder / "super.img", plan.pins["super.img"])
    record = {**plan.pins, "vbmeta.img": sha(vb)}
    (folder / "images.json").write_text(json.dumps(record, indent=2) + "\n")
    files = {key: str((folder if key in ("super", "vbmeta") else images) / name)
             for key, name, _ in api.package.IMAGES}
    archive = folder / api.package.file_name(plan.target, False, False)
    print("HOST packing verified inputs from", plan.previous, "as", archive.name, flush=True)
    api.package.build(str(archive), files, plan.target, threads=5)
    return archive


def manifest(api, pkg, record, plan=LEGACY):
    check(pkg.version == plan.target and all(pkg.manifest[f] is False for f in ("root", "gapps", "aosp")),
          "Wrong version or variant")
    check(set(record) == set(plan.pins) and set(pkg.manifest["images"]) == {k for k, _, _ in api.package.IMAGES},
          "Image set mismatch")
    for key, name, _ in api.package.IMAGES:
        check(pkg.manifest["images"][key]["sha256"] == record[name], "Manifest mismatch " + name)
        if key != "vbmeta":
            check(record[name] == plan.pins[name], "Protected image changed " + name)


def simulate(api, pkg, plan=LEGACY):
    stock = checks.checked_stock(api)
    baseline = checks.update(api, stock, stock)
    sim = checks.update(api, SimpleNamespace(version=plan.source), pkg)
    check(sim.order == baseline.order and sim.counts == baseline.counts, "Update operation drift")
    print("PASS HOST simulated update", plan.source, "->", plan.target, len(sim.order), sim.order)


def verify(api, archive, digest, plan=LEGACY):
    folder = archive.parent
    pinned(archive, digest)
    record = json.loads((folder / "images.json").read_text())
    pinned(folder / "super.img", plan.pins["super.img"])
    pinned(folder / "vbmeta.img", record["vbmeta.img"])
    with TemporaryDirectory(dir=folder) as temp:
        pkg = api.package.Package(str(archive), unpack_root=temp)
        manifest(api, pkg, record, plan)
        check(pkg.verify(progress=lambda done, total: checks.require(done <= total)), "Unpack failed")
        vb = pkg.read("vbmeta")
        metadata((plan.base / "images/vbmeta.img").read_bytes(), vb, plan)
        props, _ = api.flow.avb_parse(vb)
        check(props["com.haretic.version"] == plan.target, "Wrong AVB version")
        checks.check_primer_verity(pkg.read("boot"), vb)
        unpacked = Path(pkg.folder)
        _, partitions = checks.inspect_super(api, pkg, unpacked)
        for name, pin in plan.parts.items():
            pinned(unpacked / name, pin)
        for name, summary in partitions.items():
            print("PASS HOST", name, "payload bytes, SHA-256, tree SHA-256", summary)
        checks.verify_images(unpacked)
        boot = subprocess.check_output([sys.executable, "-IB", AVB, "calculate_vbmeta_digest",
                                        "--hash_algorithm", "sha256", "--image", unpacked / "vbmeta.img"],
                                       text=True, timeout=60).strip()
        check(re.fullmatch("[a-f0-9]{64}", boot), "Invalid boot digest")
        simulate(api, pkg, plan)
    pinned(archive, digest)
    return boot


def run(expected=None, plan=LEGACY):
    output = plan.output
    check(os.getuid() != 0 and output.resolve() == output, "Use private unprivileged host paths")
    os.umask(0o077)
    api = checks.pinned_installer()
    check(api.flow.version_date(plan.target) > api.flow.version_date(plan.source), "Recovery must be newer")
    name = api.package.file_name(plan.target, False, False)
    if expected is None:
        output.mkdir(mode=0o700)
    inputs(plan)
    if expected is None:
        with TemporaryDirectory(dir=output) as staging:
            archive = assemble(api, Path(staging), plan)
            digest = sha(archive)
            boot = verify(api, archive, digest, plan)
            for filename in ("super.img", "vbmeta.img", "images.json", name):
                (archive.parent / filename).rename(output / filename)
            (output / "bootdigest").write_text(boot + "\n")
            (output / "SHA256SUMS").write_text(f"{digest}  {name}\n")
    else:
        digest = expected
        boot = verify(api, output / name, digest, plan)
        check((output / "bootdigest").read_text().strip() == boot and
              (output / "SHA256SUMS").read_text().split() == [digest, name], "Receipt mismatch")
    print("PASS HOST", name, digest, "boot", boot)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-sha256", help="Recheck an existing archive against an independent digest")
    parser.add_argument("--stage", type=int, choices=RECOVERY, default=5)
    args = parser.parse_args()
    run(args.verify_sha256, RECOVERY[args.stage])
