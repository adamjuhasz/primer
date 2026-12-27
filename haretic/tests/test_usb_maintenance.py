import subprocess
import tempfile
import unittest
from pathlib import Path

from haretic.linux.usb_maintenance import edit, public_keys

PRODUCT = "PRODUCT_SYSTEM_PROPERTIES += ro.adb.secure=1 ro.control_privapp_permissions=enforce\n"
CASE = """                case MESSAGE_ADB_CONFIRM -> {
                    prompts++;
                }
"""


class MaintenanceTest(unittest.TestCase):
    def test_enrollment(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = (Path(tmp) / name for name in ("a", "b"))
            for key in (a, b):
                subprocess.run(["adb", "keygen", key], check=True, capture_output=True)
            first, second = (key.with_suffix(".pub") for key in (a, b))
            expected = sorted(p.read_bytes().split()[0] for p in (first, second))
            normalized = b"".join(token + b" primer@maintenance\n" for token in expected)
            self.assertEqual(public_keys([first, second, first]), normalized)
            self.assertEqual(public_keys([second, first]), normalized)
            for invalid in ([], [a], [b], [first, b]):
                with self.assertRaises(ValueError):
                    public_keys(invalid)
            for bad in (a.read_bytes(), normalized, b" " * 720,
                        b"Q" * 700, expected[0][:20] + b"?" + expected[0][21:]):
                first.write_bytes(bad)
                with self.assertRaises(ValueError):
                    public_keys([first])

    def test_stage_once(self):
        product, manager = edit(PRODUCT, CASE)
        self.assertIn("ro.control_privapp_permissions=enforce", product)
        self.assertIn("persist.sys.usb.config=adb", product)
        self.assertIn("ro.primer.usb_enrolled_only=true", product)
        self.assertIn("com.android.adbd Shell", product)
        self.assertNotIn("ro.adb.secure=0", product)
        with self.assertRaises(ValueError):
            edit(product, manager)
        with self.assertRaises(ValueError):
            edit(PRODUCT, CASE + CASE)

    def test_unknown_host_confirmation_branch(self):
        # Compile the injected branch in a host harness, exercising both product settings.
        _, case = edit(PRODUCT, CASE)
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "Test.java"
            source.write_text("""
class Test {
    static final int MESSAGE_ADB_CONFIRM = 1;
    static boolean maintenance;
    static int prompts, denials, logs;
    static class android { static class os { static class SystemProperties {
        static boolean getBoolean(String key, boolean fallback) {
            if (fallback || !key.equals("ro.primer.usb_enrolled_only")) throw new AssertionError();
            return maintenance;
        }
    }}}
    static class AdbProtoEnums { static final int USER_DENIED = 5; }
    static void logAdbConnectionChanged(int value) {
        if (value != AdbProtoEnums.USER_DENIED) throw new AssertionError();
        logs++;
    }
    static class mThread {
        static void sendResponse(String answer) {
            if (!answer.equals("NO")) throw new AssertionError();
            denials++;
        }
    }
    static void test(int message) {
        switch (message) {
""" + case + """
        }
    }
    public static void main(String[] args) {
        maintenance = true;
        test(MESSAGE_ADB_CONFIRM);
        if (denials != 1 || prompts != 0 || logs != 1) throw new AssertionError();
        maintenance = false;
        test(MESSAGE_ADB_CONFIRM);
        if (denials != 1 || prompts != 1 || logs != 1) throw new AssertionError();
    }
}
""")
            subprocess.run(["java", source], check=True, timeout=30)
