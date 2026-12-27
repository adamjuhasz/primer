import base64
import hashlib
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import primer_hosts as hosts

RAW = b"\x40\0\0\0" + bytes([1, 0, 0, 0]) + b"\xff" * 256 + bytes([1]) + bytes(255) + b"\1\0\1\0"
FIELD = base64.b64encode(RAW)
DIGEST = hashlib.sha256(RAW).hexdigest()
ROW = "FAKE123 device usb:1048576X product:haretic_r1 model:r1 device:r1 transport_id:4"
LISTING = ["List of devices attached", ROW, ""]


class HostsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "key.pub"
        self.path.write_bytes(FIELD + b" user@test\n")
        self.args = SimpleNamespace(action="add", serial="FAKE123", path=self.path,
                                    confirm=DIGEST, digest=DIGEST)
        mock = patch.object(hosts, "adb")
        self.adb = mock.start()
        self.addCleanup(mock.stop)

    def test_commands(self):
        for action, argument, response in [
            ("add", [FIELD.decode()], "added"),
            ("revoke", [DIGEST], "revoked"),
            ("list", [], "builtin"),
        ]:
            self.args.action = action
            reply = [response + " " + DIGEST]
            self.adb.side_effect = [LISTING, ["r1"], ["1"], ["true"], reply]
            self.assertEqual(hosts.execute(self.args), reply)
            self.adb.assert_called_with("-t", "4", "shell", "cmd", "adb",
                                        "primer-hosts", action, *argument)

    def test_invalid_inputs(self):
        for data in (base64.b64encode(RAW[:4] + bytes(4) + RAW[8:]),
                     base64.b64encode(RAW[:264] + bytes(256) + RAW[520:]), FIELD + b"\n" + FIELD, FIELD[:-1], b"private", FIELD + bytes(4096)):
            self.path.write_bytes(data)
            self.assertRaises(ValueError, hosts.execute, self.args)
        self.args.action = "revoke"
        self.args.confirm = "wrong"
        self.assertRaises(ValueError, hosts.execute, self.args)
        self.args.confirm = self.args.digest = "*"
        self.assertRaises(ValueError, hosts.execute, self.args)
        self.adb.assert_not_called()

    def test_guard(self):
        for row in (ROW.replace("device", "offline"), ROW.replace("device", "unauthorized"),
                    ROW.replace("usb:", "tcp:"), ROW + " transport_id:5",
                    ROW.replace("haretic_r1", "other"), ROW.replace("model:r1", "model:other"),
                    ROW.replace("device:r1", "device:other"), ROW.replace("FAKE123", "FAKE456")):
            self.adb.return_value = [LISTING[0], row, ""]
            self.assertRaises(ValueError, hosts.execute, self.args)
        for replies in ([LISTING + [ROW]], [LISTING, ["other"]], [LISTING, ["r1"], ["0"]], [LISTING, ["r1"], ["1"], ["false"]]):
            self.adb.reset_mock()
            self.adb.side_effect = replies
            self.assertRaises(ValueError, hosts.execute, self.args)
            self.assertEqual(self.adb.call_count, len(replies))

    def test_wrong_receipt(self):
        self.adb.side_effect = [LISTING, ["r1"], ["1"], ["true"], ["added " + "0" * 64]]
        self.assertRaises(ValueError, hosts.execute, self.args)
