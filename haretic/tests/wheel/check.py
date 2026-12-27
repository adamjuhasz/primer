"""Offline HOST checks for the native R1 wheel contract.

Source at haretic/android-kernel-mt6765-rabbitr1 commit
e42080cd962bd07dab4475663e35740c281505d6:
  arch/arm64/configs/rabbit_r1_defconfig enables CONFIG_INPUT_OCH1970=y.
  arch/arm64/boot/dts/mediatek/mt6765-rabbit-r1.dts binds ocs,och1970.
  drivers/input/misc/och1970.c:185-191,340-352 names och1970-wheel and
  emits KEY_UP or KEY_DOWN, press and release with a sync after each.
  Driver SHA-256 b39a6578c9e81e44ce9b6b15f2383bc69cb8e082ac7ce7e0b6624f55f001796d.
The fixtures below check the product inputs, not a built image or hardware.
"""

from pathlib import Path
import sys
import unittest


def directives(path):
    for line in path.read_text().splitlines():
        statement = line.partition("#")[0].strip()
        if statement:
            yield statement


class WheelContract(unittest.TestCase):
    def test_raw_wheel(self):
        layout = list(directives(device / "keylayout/och1970-wheel.kl"))
        self.assertCountEqual([line.split() for line in layout], [
            ["key", "103", "DPAD_UP"],
            ["key", "108", "DPAD_DOWN"],
        ])
        settings = list(directives(device / "idc/och1970-wheel.idc"))
        self.assertEqual([line.replace(" ", "") for line in settings],
                         ["keyboard.orientationAware=0"])
        product = " ".join(directives(device / "device.mk")).split()
        for directory, suffix in (("keylayout", "kl"), ("idc", "idc")):
            path = f"{directory}/och1970-wheel.{suffix}"
            copy = f"$(LOCAL_PATH)/{path}:$(TARGET_COPY_OUT_VENDOR)/usr/{path}"
            self.assertEqual(product.count(copy), 1)

    def test_no_virtual_wheel(self):
        for path in device.rglob("*"):
            if not path.is_file() or ".git" in path.parts:
                continue
            if path.suffix not in {".mk", ".te", ".rc"} and path.name != "file_contexts":
                continue
            # The upstream source remains available outside the product.
            if path == device / "wheel/daemon/r1-wheeld.rc":
                continue
            for line in directives(path):
                for forbidden in ("r1-wheeld", "r1_wheeld", "r1_wheel_socket",
                                  "r1-wheel.", "r1-wheel-touch", "/socket/r1-wheel",
                                  "R1Wheel"):
                    self.assertNotIn(forbidden, line, f"{path}: {line}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 haretic/tests/wheel/check.py DEVICE_TREE")
    device = Path(sys.argv.pop()).resolve()
    unittest.main()
