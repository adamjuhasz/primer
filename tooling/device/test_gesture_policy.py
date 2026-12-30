"""Host-only V4 wire and guarded ADB tests using synthetic R1 responses."""
from argparse import Namespace
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gesture_policy as policy
from test_button_layout import ReaderUSB, RECEIVER

ERROR = policy.usb.SetupError
DEFAULT = "350,350,50,300,250,450,1000,10000,3000,1000,350,2500,1000,1,2,0,0"
BROADCASTS = ("dumpsys", "activity", "broadcasts", policy.layout.BOOK)
V4 = RECEIVER.replace("V3", "V4")


class WireTests(unittest.TestCase):
    def test_exact_contract_and_canonical_integers(self):
        self.assertEqual(policy.DEFAULT, DEFAULT)
        self.assertEqual(policy.decode(DEFAULT), policy.DEFAULTS)
        self.assertEqual(policy.encode(policy.DEFAULTS), DEFAULT)
        for bad in ("", "0" + DEFAULT, DEFAULT + " ", DEFAULT + "\n", DEFAULT.replace("3", "٣"),
                    DEFAULT + ",1", DEFAULT[:-2], DEFAULT.replace(",50,", ",+50,"),
                    DEFAULT.replace(",250,", ",250.0,"), "9" * 101, DEFAULT + ";id"):
            with self.subTest(bad=bad), self.assertRaises(ERROR):
                policy.decode(bad)
        for key, (low, high) in policy.BOUNDS.items():
            for value in (low - 1, high + 1, True, False, str(low), float(high), None):
                with self.subTest(key=key, value=value), self.assertRaises(ERROR):
                    policy.encode({**policy.DEFAULTS, key: value})

    def test_timing_and_gesture_conflicts(self):
        for invalid in ({"clickMs": 450}, {"firstSampleMs": 500, "veryLongMs": 500},
                        {"dispatchMs": 351}, {"confirmLimitMs": 150, "confirmGuardMs": 150},
                        {"confirmExpiryMs": 650}, {"leaseMs": 1350},
                        {"leaseMs": 1750, "firstSampleMs": 1400}, {"speechPress": 2},
                        {"sleepClicks": 2, "consumeClicks": 2}, {"sleepClicks": 1},
                        {"sleepClicks": 2, "consumeClicks": 3}, {"sleepClicks": 3, "consumeClicks": 2},
                        {"consumeClicks": 1}, {"speechPress": 3, "sleepClicks": 2},
                        {"powerPress": 3, "consumeClicks": 2}):
            with self.subTest(invalid=invalid), self.assertRaises(ERROR):
                policy.encode({**policy.DEFAULTS, **invalid})
        for valid in ({"clickMs": 449, "dispatchMs": 350, "leaseMs": 1351, "confirmExpiryMs": 651},
                      {"consumeClicks": 3}, {"speechPress": 3, "sleepClicks": 3}):
            merged = {**policy.DEFAULTS, **valid}
            self.assertEqual(policy.decode(policy.encode(merged)), merged)


class GestureTests(ReaderUSB):
    def setUp(self):
        super().setUp()
        self.responses[BROADCASTS] = V4
        self.rows = None
        self.path = Path(self.enterContext(TemporaryDirectory())) / "policy.json"

    def fake(self, *command):
        if command == ("devices", "-l"):
            return super().fake(*command)
        self.assertEqual(command[:3], ("-t", "42", "shell"))
        args = command[3:]
        if args == (policy.READ,):
            if self.rows is not None:
                return self.rows
            if self.value is None:
                return "null\nEND"
            return f"{policy.KEY}={self.value}\n{self.value}\nEND"
        if args == (policy.OBSERVER,):
            if self.policy is not None:
                return self.policy
            return "  " + policy.POLICY + (self.value or DEFAULT) + "\nEND"
        if args[:2] in (("settings", "put"), ("settings", "delete")):
            self.assertEqual(args[2:4], ("global", policy.KEY))
            self.writes.append(args)
            self.value = args[4] if args[1] == "put" else None
            return ""
        return super().fake(*command)

    def test_show_partial_merge_presets_and_reset(self):
        self.args.action = "show"
        self.assertEqual(json.loads(policy.execute(self.args)), policy.DEFAULTS)
        self.args.action, self.args.config, self.args.preset = "set", self.path, None
        self.path.write_text('{"gapMs":600,"sleepClicks":2}')
        self.assertIn("verified", policy.execute(self.args))
        self.assertIn("reset", self.output.call_args.args[0])
        merged = {**policy.DEFAULTS, "gapMs": 600, "sleepClicks": 2}
        self.assertEqual(self.writes, [("settings", "put", "global", policy.KEY, policy.encode(merged))])
        self.assertIn("unchanged", policy.execute(self.args))
        self.args.config = None
        for self.args.preset in ("click_hold_to_talk", "hold_to_talk"):
            policy.execute(self.args)
            self.assertEqual(json.loads(self.output.call_args.args[-1]), merged)
            merged.update(policy.PRESETS[self.args.preset])
            self.assertEqual(policy.decode(self.value), merged)
        self.args.action = "reset"
        policy.execute(self.args)
        self.assertIsNone(self.value)
        self.assertEqual(self.writes[-1], ("settings", "delete", "global", policy.KEY))
        self.assertIn("unchanged", policy.execute(self.args))
        self.assertEqual(len(self.writes), 4)

    def test_config_rejected_before_usb(self):
        self.args.config, self.args.preset = self.path, None
        for data in ('{"gapMs":400,"gapMs":500}', '{"name":200}', '[]', '{}', 'null',
                     '{"speechPress":true}', '{"gapMs":"400"}', '{"gapMs":400.0}',
                     '{"clickMs":NaN}', '{"sleepClicks":4}', '{"gapMs":500}' + " " * 4096):
            self.path.write_text(data)
            with self.subTest(data=data[:40]), self.assertRaises(ERROR):
                policy.execute(self.args)
        self.path.unlink()
        self.path.symlink_to(Path(__file__).resolve())
        with self.assertRaises(OSError):
            policy.execute(self.args)
        self.adb.assert_not_called()

    def test_conflicts_with_saved_fields_and_unsafe_arguments(self):
        for key, value in (("serial", "R1;id"), ("transport", "1;id"),
                           ("vbmeta_sha256", "x"), ("preset", "click_hold_to_talk;id")):
            with self.subTest(key=key), self.assertRaises(ERROR):
                policy.execute(Namespace(**{**vars(self.args), key: value}))
        self.adb.assert_not_called()
        self.value = policy.encode({**policy.DEFAULTS, "sleepClicks": 2})
        self.path.write_text('{"speechPress":3}')
        self.args.config, self.args.preset = self.path, None
        with self.assertRaisesRegex(ERROR, "prevent"):
            policy.execute(self.args)
        self.path.write_text('{"consumeClicks":3}')
        with self.assertRaisesRegex(ERROR, "never both"):
            policy.execute(self.args)
        self.assertFalse(self.writes)

    def test_requires_v4_and_matching_stored_and_observed_policy(self):
        for bad in (RECEIVER, V4.replace("321", "322"), V4.replace("V4", "V3", 1)):
            self.responses[BROADCASTS] = bad
            with self.assertRaisesRegex(ERROR, "V4 receiver"):
                policy.execute(self.args)
        self.responses[BROADCASTS] = V4
        for bad in ("END", "null\n", f"{policy.KEY}=null\nnull\nEND",
                    f"{policy.KEY}={DEFAULT}\n{DEFAULT}\nmore\nEND",
                    f"{policy.KEY}={DEFAULT} \n{DEFAULT} \nEND"):
            self.rows = bad
            with self.assertRaises(ERROR):
                policy.execute(self.args)
        self.rows = None
        line = policy.POLICY + DEFAULT
        for bad in ("END", line, line + "\n" + line + "\nEND", line + " \nEND",
                    line.replace("350,", "370,", 1) + "\nEND"):
            self.policy = bad
            with self.assertRaises(ERROR):
                policy.execute(self.args)
        self.assertFalse(self.writes)

    def test_device_rechecked_at_each_write_boundary(self):
        for key, bad in ((("dpm", "list-owners"), "none"),
                         (("getprop", "ro.boot.vbmeta.digest"), "f" * 64),
                         (("cat", "/proc/sys/kernel/random/boot_id"), "a" * 8 + "-1234-5678-9012-abcdef012345"),
                         (BROADCASTS, RECEIVER)):
            original = self.responses[key]
            with self.subTest(key=key), patch.object(policy, "checked_policy", wraps=policy.checked_policy) as read:
                def change(tid):
                    result = policy.read(tid)
                    self.responses[key] = bad
                    return result
                read.side_effect = change
                with self.assertRaises(ERROR):
                    policy.execute(self.args)
            self.responses[key] = original
        self.assertFalse(self.writes)
        with patch.object(policy, "checked_policy", side_effect=[None, DEFAULT]), self.assertRaises(ERROR):
            policy.execute(self.args)
        self.assertFalse(self.writes)

    def test_uncertain_writes_are_never_repeated(self):
        for problem in ("timeout", "reader", "owner", "observer", "stored"):
            self.prepare_failure_case(problem)
            with self.subTest(problem=problem), self.assertRaisesRegex(ERROR, "unconfirmed"):
                policy.execute(self.args)
            self.assertEqual(len(self.writes), 1)
            self.assertEqual(self.sleep.call_count, 9 if problem == "observer" else 0)

    def prepare_failure_case(self, problem):
        self.responses[BROADCASTS] = V4
        self.responses["dpm", "list-owners"] = f"User 0: admin={policy.layout.ADMIN},DeviceOwner"
        self.writes.clear()
        self.sleep.reset_mock()
        self.value = self.policy = None

        def uncertain(*command):
            result = self.fake(*command)
            if self.writes:
                if problem == "timeout":
                    raise subprocess.TimeoutExpired("adb", 35)
                if problem == "reader":
                    self.responses[BROADCASTS] = RECEIVER
                if problem == "owner":
                    self.responses["dpm", "list-owners"] = "no owners"
                if problem == "observer":
                    self.policy = policy.POLICY + DEFAULT + "\nEND"
                if problem == "stored":
                    self.value = None
            return result
        self.adb.side_effect = uncertain


if __name__ == "__main__":
    unittest.main()
