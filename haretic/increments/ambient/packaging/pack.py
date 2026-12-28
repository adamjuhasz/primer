"""Independently pack and rehearse both updates on the host. No hardware interface."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[3] / "tooling/device")]
import assemble as build
import check_increment as checks
from base import check, sha

STAGE_DIR = checks.LOCAL / "increments/host-run/base3"


class StageThree:
    """Read only the separately pinned, previously accepted stage 3 images."""
    version = build.STAGE

    def __init__(self, stage):
        build.stage3_inputs(stage)
        self.folder = stage / "images"
        checks.verify_images(self.folder)

    def open(self, name):
        return (self.folder / (name + ".img")).open("rb")

    def read(self, name):
        with self.open(name) as stream:
            return stream.read()


def compare_metadata(old, new, version):
    check(version in build.BUILDS.values(), "unsupported update")
    # Header, verification policy, public key and padding must be identical.
    check(old[:256] == new[:256] and old[4032:] == new[4032:], "AVB header or key change")
    allowed = {"vendor"} if version == build.DIAGNOSTIC else set()
    expected = []
    for tag, body in checks.descriptors(old):
        if tag == 0:
            body = checks.expected_descriptor(tag, body, build.STAGE, version)
        expected.append((tag, checks.adjusted_tree(tag, body, allowed)))
    actual = [(tag, checks.adjusted_tree(tag, body, allowed)) for tag, body in checks.descriptors(new)]
    check(expected == actual, "unexpected AVB descriptor change")
    check(checks.ranges(new).keys() == build.LAYOUT.keys(), "unexpected partition set")


def check_manifest(api, pkg, version, recorded):
    check(version in build.BUILDS.values(), "unsupported update")
    check(pkg.version == version and 0 < pkg.size("super") <= 3 << 30, "unexpected archive")
    check(set(pkg.manifest["images"]) == {key for key, _, _ in api.package.IMAGES}, "image set")
    check(all(pkg.manifest[flag] is False for flag in ("root", "aosp", "gapps")), "wrong variant")
    for key, name, _ in api.package.IMAGES:
        expected = recorded[name]
        if name not in ("vbmeta.img", "super.img") or (version == build.RESTORE and name == "super.img"):
            check(expected == build.PINS[name], "changed protected payload " + name)
        check(pkg.manifest["images"][key]["sha256"] == expected, "archive mismatch " + name)


def validate(api, stage, reference, baseline, archive, version, recorded, vendor_sha256):
    with TemporaryDirectory() as scratch:
        pkg = api.package.Package(str(archive), unpack_root=scratch)
        check_manifest(api, pkg, version, recorded)
        check(pkg.verify(progress=lambda done, total: checks.require(done <= total)), "unpack failed")
        folder = Path(pkg.folder)
        vbmeta = pkg.read("vbmeta")
        compare_metadata(stage.read("vbmeta"), vbmeta, version)
        props, hashes = api.flow.avb_parse(vbmeta)
        check(props["com.haretic.version"] == version and props["com.haretic.style"] == "haretic"
              and props["com.haretic.gapps"] == "false", "installer AVB identity mismatch")
        for name in ("boot", "dtbo"):
            length, algorithm, salt, expected = hashes[name]
            check(algorithm == "sha256" and 0 < length <= pkg.size(name)
                  and checks.digest(salt + pkg.read(name)[:length]) == expected, "boot hash mismatch")
        checks.check_primer_verity(pkg.read("boot"), vbmeta)
        actual = checks.inspect_super(api, pkg, folder)
        changed = {"vendor": vendor_sha256} if version == build.DIAGNOSTIC else {}
        checks.compare_filesystems(reference, actual, changed)
        for partition in build.LAYOUT:
            if partition not in changed:
                file = partition + ".img"
                build.pinned(folder / file, build.PINS[file])
        checks.verify_images(folder)
        # Exercise the exact forward transition, including the return from metering.
        source = stage if version == build.DIAGNOSTIC else SimpleNamespace(version=build.DIAGNOSTIC)
        sim = checks.update(api, source, pkg)
        check(sim.order == baseline.order and sim.counts == baseline.counts, "installer operation drift")
        print("PASS HOST simulated update", source.version, "->", version, sim.order)
        print("PASS HOST vendor size, filesystem SHA-256, tree SHA-256", actual[1]["vendor"])
        return subprocess.check_output([sys.executable, "-I", checks.AVB / "avbtool.py",
                                        "calculate_vbmeta_digest", "--hash_algorithm", "sha256",
                                        "--image", folder / "vbmeta.img"], text=True, timeout=60).strip()


def pack(output, vendor_sha256, verify_only=False, stage_dir=STAGE_DIR):
    build.review(vendor_sha256)
    check(output.is_dir() and not output.is_symlink(), "unexpected output folder")
    output = output.resolve()
    api = checks.pinned_installer()
    stage = StageThree(stage_dir)
    reference = checks.inspect_super(api, stage)
    check(reference[1]["vendor"][1] == build.ORIGINAL_VENDOR, "wrong stage 3 vendor")
    stock = checks.checked_stock(api)
    baseline = checks.update(api, stock, stock)
    verified = []
    with TemporaryDirectory(dir=output) as staging:
        for kind, version in build.BUILDS.items():
            folder = output / kind
            check(folder.is_dir() and not folder.is_symlink(), "unexpected build folder")
            name = api.package.file_name(version, False, False)
            archive = folder / name
            hashes = folder / "SHA256SUMS"
            boot = folder / "bootdigest"
            recorded = json.loads((folder / "images.json").read_text())
            check(set(recorded) == set(build.STOCK), "unexpected image inventory")
            if verify_only:
                digest, filename = hashes.read_text().split()
                check(filename == name, "archive filename mismatch")
                build.pinned(archive, digest)
            else:
                check(all(not path.exists() and not path.is_symlink() for path in (archive, hashes, boot)),
                      "refusing to overwrite a package")
                files = {}
                for key, file, _ in api.package.IMAGES:
                    source = (folder if key in ("super", "vbmeta") else stage.folder) / file
                    build.pinned(source, recorded[file])
                    files[key] = str(source)
                archive = Path(staging) / name
                api.package.build(str(archive), files, version, threads=5)
                digest = sha(archive)
            bootdigest = validate(api, stage, reference, baseline, archive, version, recorded, vendor_sha256)
            check(re.fullmatch("[0-9a-f]{64}", bootdigest), "invalid boot digest")
            if verify_only:
                check(boot.read_text().strip() == bootdigest, "boot digest mismatch")
            verified.append((folder, archive, digest, bootdigest))
        for folder, archive, digest, bootdigest in verified:
            if not verify_only:
                archive.rename(folder / archive.name)
                (folder / "SHA256SUMS").write_text(f"{digest}  {archive.name}\n")
                (folder / "bootdigest").write_text(bootdigest + "\n")
            print("PASS HOST", archive.name, digest, "boot digest", bootdigest)
    print("No device actions. Both standard updates rewrite LK on both slots with identical payloads.")


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--stage-dir", type=Path, default=STAGE_DIR)
    parser.add_argument("--vendor-sha256", required=True)
    parser.add_argument("--verify-only", action="store_true")
    pack(**vars(parser.parse_args()))
