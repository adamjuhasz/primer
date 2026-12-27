"""Synthetic archive tests. The dummy AVB header is not a signed image."""
from io import BytesIO
from pathlib import Path
import struct
import sys
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import audit_image as gate


class ImageTests(unittest.TestCase):
    def setUp(self):
        header = bytearray(768)
        header[:4] = b"AVB0"
        struct.pack_into(">QQI", header, 12, 256, 256, 1)
        self.files = {
            "META/misc_info.txt": "avb_enable=true\n",
            "META/apkcerts.txt": 'name="PrimerBook.apk" certificate="PRESIGNED"',
            "IMAGES/vbmeta.img": header,
            "SYSTEM/build.prop": "ro.build.type=user\nro.build.tags=release-keys\n"
                                 "ro.debuggable=0\nro.secure=1\nro.adb.secure=1\n",
            "SYSTEM_EXT/etc/build.prop": "ro.system_ext.build.type=user",
            "PRODUCT/etc/build.prop": "ro.product.build.type=user",
            "VENDOR/build.prop": "ro.vendor.build.type=user",
            gate.PRIMER: b"fixture",
            **{f"VENDOR/lib/modules/{m}": b"fixture" for m in gate.REQUIRED_MODULES},
        }

    def audit(self, *paths):
        stream = BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            for name, value in self.files.items():
                archive.writestr(name, value)
        with zipfile.ZipFile(stream) as archive:
            gate.audit(archive, {gate.PRIMER, *paths})

    def test_inventory(self):
        self.audit()
        path = "SYSTEM/priv-app/SystemUI/SystemUI.apk"
        self.files[path] = b"fixture"
        with self.assertRaises(ValueError):
            self.audit()
        self.audit(path)

    def test_modules(self):
        self.assertTrue({'wlan_drv_gen4m.ko', 'btmtk_wmt.ko', 'crc8.ko'} <= set(gate.REQUIRED_MODULES))
        for service in ('cameraserver', 'wpa_supplicant', 'hostapd'):
            self.files[f'SYSTEM/bin/{service}'] = b'fixture'
        self.audit()
        for path in ('VENDOR/lib/modules/wlan.ko', 'VENDOR/lib/modules/r1-md-probe.ko', 'VENDOR_DLKM/lib/modules/md.ko.zst',
                     'BOOT/RAMDISK/lib/modules/extra.ko.xz'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.files[path] = b'fixture'
                try:
                    self.audit()
                finally:
                    del self.files[path]

    def test_missing_evidence(self):
        for name in list(self.files):
            with self.subTest(name=name), self.assertRaises((KeyError, ValueError)):
                value = self.files.pop(name)
                try:
                    self.audit()
                finally:
                    self.files[name] = value

    def test_blocked_even_if_allowed(self):
        for path in ("SYSTEM_EXT/app/Launcher3.apk", "PRODUCT/app/R1WebDesk.apk",
                     "VENDOR/app/Browser2.apk", "SYSTEM/bin/su", "RECOVERY/RAMDISK/adb_keys",
                     "VENDOR_BOOT/RAMDISK/sbin/adbd", "SYSTEM/bin/r1-wheeld",
                     "SYSTEM/apex/com.android.adbd.apex", "SYSTEM/apex/com.android.adbd@123.capex",
                     "PRODUCT/app/AuroraStore/AuroraStore.apk",
                     "SYSTEM/app/HTMLViewer/HTMLViewer.apk", "SYSTEM/app/OpenCamera/OpenCamera.apk",
                     "DATA/app/../app/Extra.apk"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.files[path] = b"fixture"
                try:
                    self.audit(path)
                finally:
                    del self.files[path]

    def test_unsafe_metadata(self):
        for name, value in (
            ("SYSTEM/build.prop", "ro.debuggable=1"),
            ("VENDOR/etc/build.prop", "service.adb.listen_addrs=vsock:8382"),
            ("PRODUCT/etc/build.prop", "ro.product.build.tags=test-keys"),
            ("VENDOR/build.prop", "ro.vendor.build.type=userdebug"),
            ("BOOT/RAMDISK/prop.default", "persist.sys.usb.config=mtp,adb"),
            ("META/apkcerts.txt", 'name="PrimerBook.apk" certificate="testkey"'),
            ("META/misc_info.txt", "avb_enable=true\navb_vbmeta_args=--flags 1"),
            ("META/misc_info.txt", "avb_enable=false"),
            ("IMAGES/vbmeta.img", b"AVB0"),
        ):
            with self.subTest(name=name), self.assertRaises(ValueError):
                old = self.files.get(name)
                self.files[name] = value
                try:
                    self.audit()
                finally:
                    if old is None:
                        del self.files[name]
                    else:
                        self.files[name] = old

    def test_chained_flags(self):
        for flags in (1, 2, 3):
            header = self.files["IMAGES/vbmeta.img"].copy()
            struct.pack_into(">I", header, 120, flags)
            self.files["IMAGES/vbmeta_system.img"] = header
            with self.assertRaises(ValueError):
                self.audit()
