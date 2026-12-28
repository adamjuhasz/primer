import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import primer_wifi as wifi

SERIAL = "SYNTHETIC01"
CONFIG = dict(ssid="Book ' corner; $(test)", security="wpa3",
              serial_sha256=hashlib.sha256(SERIAL.encode()).hexdigest(), vbmeta_sha256="a" * 64)
ROW = SERIAL + " device usb:123X product:haretic_r1 model:rabbit_r1 device:r1 transport_id:88"
HEADER = "List of devices attached"
SECRET = """example-only '$() " & ; \\"""
PROPS = {"sys.boot_completed": "1", "ro.adb.secure": "1", "ro.kernel.qemu": "",
         "ro.product.device": "r1", "ro.primer.usb_enrolled_only": "true",
         "ro.boot.vbmeta.digest": CONFIG["vbmeta_sha256"]}
BOOT = "12345678-1234-4123-8123-123456789abc"
HARETIC = PROPS | {"ro.primer.usb_enrolled_only": "", "ro.haretic.version": "haretic-20261222-1654-nightly",
                   "ro.boot.serialno": SERIAL, "ro.boot.slot_suffix": "_a", "ro.boot.slot": "",
                   "init.svc.bootanim": "stopped", "ro.boot.verifiedbootstate": "orange"}


class WifiSetup(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "profile"
        self.file.write_text(json.dumps(CONFIG))
        self.file.chmod(0o600)

    def test_private_profile_only(self):
        self.assertEqual(wifi.profile(self.file), CONFIG)
        self.file.chmod(0o644)
        with self.assertRaises(wifi.SetupError):
            wifi.profile(self.file)
        link = self.file.with_name("symlink")
        link.symlink_to(self.file)
        with self.assertRaises(OSError):
            wifi.profile(link)

    def test_reject_bad_profile(self):
        for item in (dict(ssid="☀" * 11), dict(ssid="foo\nbar"), dict(security="open"),
                     dict(password=SECRET), dict(serial_sha256=""), dict(vbmeta_sha256="z"*64)):
            self.file.write_text(json.dumps(CONFIG | item))
            with self.assertRaises(wifi.SetupError) as exc:
                wifi.profile(self.file)
            self.assertNotIn(SECRET, str(exc.exception))
        for data in ('{"ssid":"1","ssid":"2"}', "x"*4097, "not JSON"):
            self.file.write_text(data)
            with self.assertRaises(wifi.SetupError):
                wifi.profile(self.file)

    def test_secret_never_in_host_arguments_or_output(self):
        data = wifi.command(CONFIG, SECRET)
        self.assertEqual(shlex.split(data.decode()), ["cmd", "wifi", "connect-network",
                                                    CONFIG["ssid"], "wpa3", SECRET])
        with patch.dict(os.environ, {}, clear=True), patch.object(subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, SECRET.encode(), SECRET.encode())
            self.assertEqual(wifi.adb("-t", "88", "shell", "-T", "sh", "-s", payload=data), "")
            self.assertNotIn(SECRET, str(run.call_args.args))
            self.assertEqual(run.call_args.kwargs["input"], data)
            run.return_value.returncode = 1
            with self.assertRaises(wifi.SetupError) as exc:
                wifi.adb("-t", "88", "shell", "-T", "sh", "-s", payload=data)
            self.assertNotIn(SECRET, str(exc.exception))
        for invalid in ("short", "bad\npassword", "x" * 64):
            with self.assertRaises(wifi.SetupError):
                wifi.command(CONFIG, invalid)

    def test_keychain_check_has_no_password_option(self):
        with patch.object(subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, b"", b"")
            self.assertIsNone(wifi.keychain(CONFIG, metadata_only=True))
            self.assertNotIn("-w", run.call_args.args[0])
            self.assertIn(CONFIG["ssid"], run.call_args.args[0])

    def test_set_password_uses_hidden_keychain_prompt(self):
        with patch.object(wifi.sys.stdin, "isatty", return_value=True), patch.object(subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0)
            wifi.set_password(CONFIG)
            args = run.call_args.args[0]
            self.assertEqual(args[-1], "-w")
            self.assertIn(wifi.SERVICE, args)
            self.assertNotIn("-A", args)

    def test_wifi_disabled_at_fresh_boot(self):
        with patch.object(wifi, "verified", return_value=("88", None)), patch.object(wifi, "target", return_value="88"), \
                patch.object(wifi, "connected", side_effect=[False, True]), patch.object(wifi.time, "sleep"), \
                patch.object(wifi, "shell", side_effect=["Wifi is disabled", "", "Wifi is enabled"]) as shell, \
                patch.object(wifi, "keychain", return_value=SECRET), patch.object(wifi, "adb") as send:
            self.assertIn("validated", wifi.apply(CONFIG))
            shell.assert_any_call("88", "cmd", "wifi", "set-wifi-enabled", "enabled")
            send.assert_called_once()

    def test_wrong_target_never_reads_keychain(self):
        for row in ("", ROW.replace(SERIAL, "OTHER"), ROW.replace("device usb", "unauthorized usb"),
                    ROW.replace("device usb", "offline usb"), ROW + "\n" + ROW,
                    ROW.replace("usb:", "tcp:"), ROW.replace("device:r1", "device:other"),
                    ROW + " transport_id:7"):
            with patch.object(wifi, "adb", return_value=HEADER + "\n" + row), \
                    patch.object(wifi, "keychain") as get, self.assertRaises(wifi.SetupError):
                wifi.apply(CONFIG)
            get.assert_not_called()

    def test_wrong_build(self):
        with patch.object(wifi, "target", return_value="88"), patch.object(wifi, "shell") as shell:
            shell.side_effect = lambda t, cmd, key: (PROPS | {"ro.boot.vbmeta.digest": "b"*64})[key]
            with self.assertRaises(wifi.SetupError):
                wifi.verified(CONFIG, 0)

    def test_haretic_requires_explicit_opt_in_and_exact_boot(self):
        def fake(tid, *args):
            if args[0] == "getprop":
                return props[args[1]]
            return {("id", "-u"): uid, ("am", "get-current-user"): user,
                    ("cat", "/proc/sys/kernel/random/boot_id"): boot}[args]

        props, uid, user, boot = HARETIC, "2000", "0", BOOT
        with patch.object(wifi, "adb", return_value=HEADER + "\n" + ROW), \
                patch.object(wifi, "shell", side_effect=fake), patch.object(wifi, "keychain") as get:
            self.assertEqual(wifi.verified(CONFIG, 0, haretic=True), ("88", BOOT))
            with self.assertRaises(wifi.SetupError):
                wifi.apply(CONFIG)
            for key, value in (("ro.haretic.version", "other"), ("ro.boot.serialno", "OTHER"),
                               ("ro.boot.slot_suffix", "_b"), ("ro.boot.slot", "b"),
                               ("ro.boot.verifiedbootstate", "green"),
                               ("init.svc.bootanim", "running"), ("sys.boot_completed", "0"),
                               ("ro.adb.secure", "0"), ("ro.kernel.qemu", "1"),
                               ("ro.boot.vbmeta.digest", "b" * 64)):
                props = HARETIC | {key: value}
                with self.subTest(key=key), self.assertRaises(wifi.SetupError):
                    wifi.apply(CONFIG, haretic=True)
            props = HARETIC
            for uid, user, boot in (("0", "0", BOOT), ("2000", "10", BOOT), ("2000", "0", "")):
                with self.assertRaises(wifi.SetupError):
                    wifi.apply(CONFIG, haretic=True)
            get.assert_not_called()

    def test_reboot_during_prompt_on_same_transport(self):
        with patch.object(wifi, "verified", side_effect=[("88", BOOT), ("88", "new")]), \
                patch.object(wifi, "connected", return_value=False), \
                patch.object(wifi, "shell", return_value="Wifi is enabled"), \
                patch.object(wifi, "keychain", return_value=SECRET), patch.object(wifi, "adb") as adb:
            with self.assertRaises(wifi.SetupError):
                wifi.apply(CONFIG, haretic=True)
            adb.assert_not_called()

    def test_reconnect_during_prompt(self):
        with patch.object(wifi, "verified", side_effect=[("88", None), ("89", None)]), \
                patch.object(wifi, "connected", return_value=False), \
                patch.object(wifi, "shell", return_value="Wifi is enabled"), \
                patch.object(wifi, "keychain", return_value=SECRET), patch.object(wifi, "adb") as adb:
            with self.assertRaises(wifi.SetupError):
                wifi.apply(CONFIG)
            adb.assert_not_called()

    def test_only_once_and_idempotent(self):
        writes = []

        def fake(*args, payload=None):
            if args == ("devices", "-l"):
                return HEADER + "\n" + ROW
            self.assertEqual(args[:3], ("-t", "88", "shell"))
            command = args[3:]
            if command[0] == "getprop":
                return PROPS[command[1]]
            if command == ("id", "-u"):
                return "2000"
            if command == ("am", "get-current-user"):
                return "0"
            if command == ("cmd", "wifi", "status"):
                return "Wifi is enabled" + (f'\nWifi is connected to "{CONFIG["ssid"]}"' if writes else "")
            if command == ("dumpsys", "connectivity"):
                return "Transports: WIFI Capabilities: INTERNET&VALIDATED"
            self.assertEqual(command, ("-T", "sh", "-s"))
            writes.append(payload)
            return ""

        with patch.object(wifi, "adb", side_effect=fake), patch.object(wifi, "keychain", return_value=SECRET) as get:
            self.assertIn("validated", wifi.apply(CONFIG))
            self.assertIn("Already", wifi.apply(CONFIG))
            self.assertEqual(writes, [wifi.command(CONFIG, SECRET)])
            get.assert_called_once()

    def test_no_automatic_retry_on_captive_network(self):
        with patch.object(wifi, "verified", return_value=("88", None)), patch.object(wifi, "target", return_value="88"), \
                patch.object(wifi, "connected", return_value=False), patch.object(wifi.time, "sleep"), \
                patch.object(wifi, "shell", return_value="Wifi is enabled"), \
                patch.object(wifi, "keychain", return_value=SECRET), patch.object(wifi, "adb") as send:
            with self.assertRaises(wifi.SetupError):
                wifi.apply(CONFIG)
            send.assert_called_once()
