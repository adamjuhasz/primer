"""Synthetic USB and Android responses. No access to ADB or devices."""
from argparse import Namespace
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import button_layout as layout

SERIAL = "R1TEST123"
DIGEST = "a" * 64
USB = ("List of devices attached\n"
       f"{SERIAL} device usb:1-2 product:haretic_r1 model:r1 device:r1 transport_id:42")
RECEIVER = '''ACTIVITY MANAGER BROADCAST STATE
  Registered Receivers:
  * ReceiverList{abcd 321 org.primer.book:reader/10123/u0 remote:123}
    Filter #0: BroadcastFilter{xyz}
      Action: "org.primer.book.SIDE_KEY_V3"
  Receiver Resolver Table:
      Action: "org.primer.book.SIDE_KEY_V3"
'''


class ReaderUSB(unittest.TestCase):
    def setUp(self):
        self.args = Namespace(transport="42", serial=SERIAL, vbmeta_sha256=DIGEST,
                              action="set", preset=layout.PRESETS[1], config=None)
        self.value = None
        self.writes = []
        self.policy = None
        self.sleep = self.enterContext(patch.object(layout.time, "sleep"))
        self.responses = {
            ("devices", "-l"): USB,
            ("getprop", "sys.boot_completed"): "1",
            ("getprop", "init.svc.bootanim"): "stopped",
            ("cat", "/proc/sys/kernel/random/boot_id"): "abcdef01-1234-5678-9012-abcdef012345",
            ("getprop", "ro.boot.serialno"): SERIAL,
            ("getprop", "ro.boot.slot_suffix"): "_a",
            ("getprop", "ro.boot.slot"): "a",
            ("getprop", "ro.boot.verifiedbootstate"): "orange",
            ("getprop", "ro.adb.secure"): "1",
            ("getprop", "ro.kernel.qemu"): "",
            ("getprop", "ro.product.device"): "r1",
            ("getprop", "ro.haretic.version"): "haretic-20261222-1654-nightly",
            ("getprop", "ro.boot.vbmeta.digest"): DIGEST,
            ("id", "-u"): "2000",
            ("am", "get-current-user"): "0",
            ("dpm", "list-owners"): f"User 0: admin={layout.ADMIN},DeviceOwner",
            ("dumpsys", "activity", "activities"):
                "mLockTaskModeState=LOCKED\nResumedActivity: u0 org.primer.book/.BookActivity}",
            ("dumpsys", "window", "displays"):
                "mCurrentFocus=Window{1 u0 org.primer.book/org.primer.book.BookActivity}",
            ("dumpsys", "power"): "mWakefulness=Awake",
            ("pidof", "org.primer.book:reader"): "321",
            ("dumpsys", "activity", "broadcasts", layout.BOOK): RECEIVER,
        }
        self.adb = self.enterContext(patch.object(layout.usb, "adb", side_effect=self.fake))
        self.output = self.enterContext(patch("builtins.print"))

    def fake(self, *command):
        if command == ("devices", "-l"):
            return self.responses[command]
        self.assertEqual(command[:3], ("-t", "42", "shell"))
        args = command[3:]
        if args == (layout.READ_LAYOUT,):
            return "END" if self.value is None else layout.KEY + "=" + self.value + "\nEND"
        if args == ("dumpsys", "window", "policy"):
            if self.policy is not None:
                return self.policy
            return "  " + layout.POLICY + (self.value or layout.PRESETS[0])
        if args[:2] in (("settings", "put"), ("settings", "delete")):
            self.assertEqual(args[2:4], ("global", layout.KEY))
            self.writes.append(args)
            self.value = args[4] if args[1] == "put" else None
            return ""
        return self.responses[args]


class LayoutTests(ReaderUSB):
    def test_show_set_noop_and_reset(self):
        self.args.action = "show"
        self.assertEqual(layout.execute(self.args), "hold_to_talk (default)")
        self.args.action = "set"
        self.assertEqual(layout.execute(self.args), "click_hold_to_talk (verified)")
        self.assertEqual(self.output.call_args.args[-1], "reset")
        self.assertEqual(layout.execute(self.args), "click_hold_to_talk (unchanged)")
        self.args.action = "reset"
        self.assertEqual(layout.execute(self.args), "hold_to_talk (default) (verified)")
        self.assertEqual(self.output.call_args.args[-1], "set click_hold_to_talk")
        self.assertEqual(self.writes, [
            ("settings", "put", "global", layout.KEY, "click_hold_to_talk"),
            ("settings", "delete", "global", layout.KEY),
        ])

    def test_bad_identity_and_unsafe_arguments_never_write(self):
        for field, value in (("serial", "x;reboot"), ("transport", "42;id"),
                             ("vbmeta_sha256", "bad"), ("preset", "hold_to_talk;id")):
            with self.subTest(field=field), self.assertRaises(layout.usb.SetupError):
                layout.execute(Namespace(**{**vars(self.args), field: value}))
        self.adb.assert_not_called()
        for row in (USB + "\nother offline", USB.replace("device usb", "unauthorized usb"),
                    USB.replace("usb:1-2", "wifi:1"), USB.replace("transport_id:42", "transport_id:43"),
                    USB.replace(SERIAL, "OTHER123"), USB.replace("haretic_r1", "generic")):
            self.responses["devices", "-l"] = row
            with self.assertRaises(layout.usb.SetupError):
                layout.execute(self.args)
        self.assertFalse(self.writes)

    def test_reader_guards(self):
        for key, bad in [
            (("getprop", "ro.boot.vbmeta.digest"), "b" * 64),
            (("getprop", "ro.boot.serialno"), "OTHER123"),
            (("getprop", "ro.kernel.qemu"), "1"),
            (("am", "get-current-user"), "10"),
            (("dpm", "list-owners"), "no owners"),
            (("dumpsys", "activity", "activities"), "mLockTaskModeState=PINNED"),
            (("dumpsys", "window", "displays"), "mCurrentFocus=launcher"),
            (("dumpsys", "power"), "mWakefulness=Asleep"),
            (("pidof", "org.primer.book:reader"), "321 322"),
            (("dumpsys", "activity", "broadcasts", layout.BOOK), RECEIVER.replace("V3", "V2", 1)),
            (("dumpsys", "activity", "broadcasts", layout.BOOK), RECEIVER.replace("321", "322")),
            (("dumpsys", "activity", "broadcasts", layout.BOOK), RECEIVER.replace(":reader", "")),
        ]:
            original = self.responses[key]
            self.responses[key] = bad
            with self.subTest(key=key), self.assertRaises(layout.usb.SetupError):
                layout.execute(self.args)
            self.responses[key] = original
        self.assertFalse(self.writes)

    def test_unknown_values_and_stale_reader_fail_closed(self):
        for bad in ("null", "unknown", " hold_to_talk", "hold_to_talk "):
            self.value = bad
            with self.assertRaises(layout.usb.SetupError):
                layout.execute(self.args)
        self.value = None
        with patch.object(layout, "verify", side_effect=[("42", "321"), ("42", "322")]):
            with self.assertRaisesRegex(layout.usb.SetupError, "before write"):
                layout.execute(self.args)
        self.assertFalse(self.writes)

    def test_requires_exact_policy_for_every_action(self):
        line = layout.POLICY + layout.PRESETS[0]
        for action in ("show", "set", "reset"):
            self.args.action = action
            for policy in ("", line + "\n" + line, layout.POLICY + "unknown",
                           layout.POLICY + layout.PRESETS[1], line + " "):
                self.policy = policy
                with self.subTest(action=action, policy=policy), self.assertRaises(layout.usb.SetupError):
                    layout.execute(self.args)
        self.assertFalse(self.writes)

    def test_observer_poll_is_bounded_and_does_not_retry_write(self):
        self.policy = layout.POLICY + layout.PRESETS[0]
        self.sleep.side_effect = lambda _: setattr(self, "policy", None)
        self.assertEqual(layout.execute(self.args), "click_hold_to_talk (verified)")
        self.sleep.assert_called_once_with(0.2)
        self.args.action = "reset"
        self.policy = layout.POLICY + layout.PRESETS[1]
        self.sleep.side_effect = None
        self.sleep.reset_mock()
        with self.assertRaisesRegex(layout.usb.SetupError, "unconfirmed"):
            layout.execute(self.args)
        self.assertEqual(self.sleep.call_count, 9)
        self.assertEqual(len(self.writes), 2)

    def test_uncertain_write_not_retried(self):
        for error in (False, True):
            self.value = None
            self.writes.clear()

            def uncertain(*args):
                result = self.fake(*args)
                if self.writes:
                    if error:
                        raise subprocess.TimeoutExpired("adb", 35)
                    self.value = None
                return result

            self.adb.side_effect = uncertain
            with self.assertRaisesRegex(layout.usb.SetupError, "unconfirmed"):
                layout.execute(self.args)
            self.assertEqual(len(self.writes), 1)

    def test_layout_file_is_bounded_and_strict(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "layout.json"
            self.args.config = path
            for bad in ('{"layout":"hold_to_talk","layout":"click_hold_to_talk"}',
                        '{"layout":"hold_to_talk","extra":1}', '{"layout":"bad"}', " " * 257):
                path.write_text(bad)
                with self.assertRaises(layout.usb.SetupError):
                    layout.execute(self.args)
            self.adb.assert_not_called()
            path.write_text('{"layout":"hold_to_talk"}')
            layout.execute(self.args)
            self.assertEqual(self.value, "hold_to_talk")


if __name__ == "__main__":
    unittest.main()
