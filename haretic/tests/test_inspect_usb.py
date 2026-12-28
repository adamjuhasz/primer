import base64
import io
import stat
import unittest
import zipfile

from haretic import inspect_usb


def fixture_key(marker):
    return base64.b64encode(b"\x40\0\0\0" + marker * 516 + b"\x01\0\x01\0")


class UsbAuditTest(unittest.TestCase):
    def setUp(self):
        self.first = fixture_key(b"A")
        self.second = fixture_key(b"B")
        self.expected = inspect_usb.keys(self.first + b" host\n" + self.second)
        self.files = {
            "SYSTEM/bin/sh": b"shell",
            "SYSTEM/priv-app/Shell/Shell.apk": b"apk",
            "SYSTEM/apex/com.android.adbd.capex": b"apex",
            "SYSTEM/build.prop": b"ro.build.type=user\nro.debuggable=0\nro.secure=1\n"
                                 b"ro.primer.usb_enrolled_only=true\n"
                                 b"ro.adb.secure=1\npersist.sys.usb.config=adb\n",
            inspect_usb.KEYS: self.second + b" other\r\n" + self.first + b"\tcomment\n",
        }

    def audit(self):
        with io.BytesIO() as buffer:
            with zipfile.ZipFile(buffer, "w") as archive:
                for name, data in self.files.items():
                    archive.writestr(name, data)
                for name in inspect_usb.LINKS:
                    link = zipfile.ZipInfo(name)
                    link.external_attr = (stat.S_IFLNK | 0o777) << 16
                    archive.writestr(link, b"/product/etc/security/adb_keys")
            with zipfile.ZipFile(buffer) as archive:
                return inspect_usb.audit(archive, self.expected)

    def test_exact_allowlist(self):
        self.assertEqual(self.audit(), [])
        for data in (self.first, self.first + b"\n" + fixture_key(b"C"),
                     self.files[inspect_usb.KEYS] + fixture_key(b"C")):
            self.files[inspect_usb.KEYS] = data
            self.assertTrue(self.audit())

    def test_missing_components(self):
        for name in list(self.files):
            with self.subTest(name=name):
                data = self.files.pop(name)
                self.assertTrue(self.audit())
                self.files[name] = data

    def test_conflicting_configuration(self):
        for value in (b"ro.adb.secure=1", b"ro.primer.usb_enrolled_only=false",
                      b"ro.adb.secure=0", b"ro.debuggable=1", b"ro.build.type=userdebug",
                      b"persist.sys.usb.config=none", b"service.adb.tcp.port=5555"):
            with self.subTest(value=value):
                self.files["VENDOR/build.prop"] = value
                self.assertTrue(self.audit())

    def test_explicit_secondary_launcher_only(self):
        reader = ("org.primer.book", "org.primer.book.BookActivity", "0")
        launcher = ("com.android.launcher3", "com.android.launcher3.uioverrides.QuickstepLauncher", "(type 0x10)0xfffffff6")
        inspect_usb.check_homes([reader], False)
        inspect_usb.check_homes([launcher, reader], True)
        with self.assertRaises(ValueError):
            inspect_usb.check_homes([reader, launcher], False)
        for homes in ([reader], [launcher], [reader, reader, launcher],
                      [reader, (*launcher[:2], "0")], [reader, launcher, ("other", "other.Home", "0")]):
            with self.assertRaises(ValueError):
                inspect_usb.check_homes(homes, True)

    def test_settings(self):
        self.files["SYSTEM_EXT/priv-app/Settings/Settings.apk"] = b"apk"
        self.assertTrue(self.audit())

    def test_recovery_properties(self):
        name = "BOOT/RAMDISK/prop.default"
        self.files[name] = self.files["SYSTEM/build.prop"]
        self.assertEqual(self.audit(), [])
        for override in (b"ro.adb.secure.recovery=0", b"persist.adb.tradeinmode=1",
                         b"ro.force.debuggable=1", b"ro.adb.secure=0"):
            self.files[name] = override
            self.assertTrue(self.audit())
        self.files[name] = self.files.pop("SYSTEM/build.prop")
        self.assertTrue(self.audit())

    def test_malformed_key(self):
        with self.assertRaises(ValueError):
            inspect_usb.keys(b"invalid")
