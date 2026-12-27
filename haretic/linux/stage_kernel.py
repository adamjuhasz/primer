"""Prepare a build-only R1 kernel directory from the recorded cross-compile.

Never installs on a device. No DTBO, Android DT table, or radio firmware is
synthesized here. The Health selector is bound to the actual embedded config.
"""
import argparse
import hashlib
import io
from pathlib import Path
import tarfile
import tempfile

if __package__:
    from . import check_kernel as kernel, check_modules as modules
else:
    import check_kernel as kernel
    import check_modules as modules

# Local engineering evidence, not a vendor signature. Revisit on every kernel update.
HASHES = {
    "Image.gz": "4b3a03730fce2608d3319b86a11e14366d94e06fa4339044d33ff5cd4848cb1b",
    "kernel.config": "82cb9ef5c8007c195a61541cbc4d01e135bfb75fcf4930380780344ece82a3fc",
    "mt6765-rabbit-r1.dtb": "51423333fd6b17eac2136684125075dac0985388ab1486ce1bbe981f069e66ad",
    "modules.tar.gz": "ce997238c1885d7e8c8322f8f863f4596fd9fc43303b7023efa2a82f0cd61d68",
}


def health(config, digest=HASHES["Image.gz"]):
    kernel.check_config(config)
    soc = [line.split(b"=", 1)[1] for line in config.splitlines()
           if line.startswith(b"CONFIG_BATTERY_MT6357_R1_SOC=")]
    kernel.require(soc == [b"y"], "requires verified R1 SOC support")
    return (f"# Derived from Image.gz SHA-256 {digest}\n"
            "R1_INSTALLED_HEALTH_PRODUCT := haretic_r1\n"
            f"R1_PREBUILT_SOC_CONFIG := {soc[0].decode('ascii')}\n")


def stage(source, output):
    kernel.require(not output.exists() and not output.is_symlink(), "destination already exists")
    data = {}
    for name, expected in HASHES.items():
        item = kernel.read(source / name, kernel.LIMIT)
        kernel.require(hashlib.sha256(item).hexdigest() == expected, f"unrecognized {name}")
        data[name] = item
    kernel.check_image(data["Image.gz"], data["kernel.config"])
    kernel.check_dtb(data["mt6765-rabbit-r1.dtb"])
    selector = health(data["kernel.config"])
    inventory = modules.inspect_archive(data["modules.tar.gz"])
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        target = Path(tmp) / "prebuilt"
        target.mkdir()
        (target / "Image.gz").write_bytes(data["Image.gz"])
        (target / "health-prebuilt.mk").write_text(selector)
        with tarfile.open(fileobj=io.BytesIO(data["modules.tar.gz"]), mode="r:gz") as archive:
            for member in archive:
                path = member.name.removeprefix("./")
                kernel.require(path in inventory and member.isfile(), "unexpected path")
                if Path(path).name == "r1-md-probe.ko":
                    continue
                with (target / Path(path).name).open("xb") as out:
                    out.write(archive.extractfile(member).read())
        kernel.require(len(list(target.glob("*.ko"))) == len(inventory)-1, "missing modules")
        target.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    stage(args.source, args.output)
    print("Staged measured kernel, Health metadata and 13 modules. Device image inputs incomplete.")
