import unittest
from plan import mock_inventory


class Inventory(unittest.TestCase):
    def test_guard(self):
        header = "List of devices attached\n"
        target = "FAKE123 device usb:1-2 model:rabbit_r1"
        listing = header + target
        commands = mock_inventory(True, "FAKE123", listing)
        self.assertTrue(all(c[:4] == ("adb", "-s", "FAKE123", "shell") for c in commands))
        for invalid in (header, listing + "\n" + target, listing.replace("device", "offline"),
                        listing.replace(" device ", " unauthorized "), listing.replace("usb:", "tcp:"),
                        listing.replace("rabbit_r1", "other"), listing + " model:other"):
            with self.assertRaises(ValueError):
                mock_inventory(True, "FAKE123", invalid)
        for mode, serial in ((False, "FAKE123"), (True, ""), (True, "OTHER123"),
                             (True, "emulator-5554"), (True, "FAKE123;")):
            with self.assertRaises(ValueError):
                mock_inventory(mode, serial, listing)
