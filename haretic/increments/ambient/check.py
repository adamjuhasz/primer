"""Offline motor and light-signal tests. No APK, device I/O or vendor writes."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import tempfile

PINS = {
    "camera_device.cpp": "35c0b1383d59693e3cf42a242d67fc97b6f5dfef04a587a57870f2f1d970e80a",
    "camera_hal_config.cpp": "73bc00022a6f298ea24639e44610501a27f72e47c8d4730a3d7d7bc40cec08c3",
    "ms35774.c": "94a46159247de3524741d03960da3841542201c546353e528b8d19262cc9c747",
    "camera_hal.yaml": "e8363636f2a5f1c612e1c5093dc327ef7a2a274495200f1f40c9be902d326f9b",
    "swstats_cpu.cpp": "437173f03cf9039dc3162eebb574eaede56c0ca1d7d18d8fde0ca8f3d72d272e",
    "swisp_stats.h": "b185cd7b5816ce0335edde4be9a0c7fd8d1ea7af420832dccc1bdb038a1a5140",
    "awb.cpp": "3684ce934149c9668e908065ffe9e20e5a801c8763350f318ddabc8fa3fc1fa2",
}


def verified(directory, name):
    path = directory / name
    if path.stat().st_size > 128 * 1024:
        raise ValueError("oversized " + name)
    data = path.read_bytes()
    if sha256(data).hexdigest() != PINS[name]:
        raise ValueError("unreviewed input " + name)
    return data.decode()


def lines(source, first, last):
    # Line ranges are valid only for the exact SHA-256 above.
    return "\n".join(source.splitlines()[first-1:last])


def check(directory):
    inputs = {name: verified(directory, name) for name in PINS}
    hal, config = inputs["camera_device.cpp"], inputs["camera_hal_config.cpp"]
    kernel, layout = inputs["ms35774.c"], inputs["camera_hal.yaml"]
    cpu, stats, awb = inputs["swstats_cpu.cpp"], inputs["swisp_stats.h"], inputs["awb.cpp"]
    # Read the known, pinned view targets. Image rotation and motor angle are distinct.
    angles = re.findall(r"- location: (front|back)\s+rotation: \d+\s+position: (\d+)", layout)
    park, = re.findall(r"park_position: (\d+)", layout)
    if angles != [("back", "180"), ("front", "0")] or park != "90":
        raise ValueError("unexpected camera layout")

    excerpts = {
        "defines": lines(kernel, 25, 26) + "\n" + lines(kernel, 33, 33),
        "worker": lines(kernel, 128, 158),
        "probe": lines(kernel, 313, 314),
        "read_position": lines(config, 142, 142),
        "initialize": lines(hal, 392, 396),
        "open": lines(hal, 545, 545),
        "configure": lines(hal, 705, 708),
        "close": lines(hal, 570, 571),
        "park": lines(hal, 579, 586),
    }
    run("motion", excerpts, park, dict(angles)["back"], dict(angles)["front"])
    run("signal", {
        "bins": lines(stats, 37, 41),
        "accumulate": lines(cpu, 177, 202),
        "weighted": lines(awb, 141, 149),
        "subtract": lines(awb, 152, 153),
        "normalize": lines(awb, 158, 161),
    })


def run(name, excerpts, *args):
    source = Path(__file__).with_name(name + ".cpp.in").read_text()
    for key, code in excerpts.items():
        source = source.replace("@" + key + "@", code)
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / name
        subprocess.run(["c++", "-std=c++17", "-UNDEBUG", "-Wall", "-Wextra", "-Werror", "-x", "c++",
                        "-", "-o", exe], input=source, text=True, check=True, timeout=30)
        subprocess.run([exe, *args], check=True, timeout=5)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source_directory", type=Path)
    check(parser.parse_args().source_directory)
