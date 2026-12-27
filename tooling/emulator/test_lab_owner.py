import hashlib
import unittest
from unittest.mock import Mock, patch

from exercise import ACTIVITY, STOCK_HOME, home_task, verify_kiosk
from guard import Device
from haretic import ADMIN, LAB, STOCK_LAB, check_apk, check_stock_lock_policy, lab_apk, lab_owner

EMPTY = """Current Device Policy Manager state:
  mHasFeature=true
  Device Owner Type: -1
  Enabled Device Admins (User 0, provisioningState: 0):"""


class OwnerTests(unittest.TestCase):
    def test_stock_power_menu_is_blocked(self):
        row = 'LockTaskPolicy {mPackages= org.primer.book; mFlags= 64 }'
        old = row.replace('64', '80')
        check_stock_lock_policy(f'  {row}\n    {row}')
        for bad in ['', old, row + '\n' + old, row.replace('64', '0'),
                    row.replace('book;', 'book, com.android.launcher3;')]:
            with self.assertRaises(RuntimeError):
                check_stock_lock_policy(bad)

    def owner(self, serial, *results):
        device = Device(serial)
        device.shell = Mock(side_effect=results)
        return lab_owner(device)

    def test_different_android_owner_formats(self):
        owner16 = '1 owner:\nUser  0: admin=' + ADMIN + ',DeviceOwner,Affiliated'
        owner17 = 'User 0: admin=' + ADMIN + ',DeviceOwner'
        for serial, correct, other in [('emulator-5596', owner16, owner17),
                                       ('emulator-5598', owner17, owner16),
                                       ('emulator-5602', owner17, owner16)]:
            self.assertTrue(self.owner(serial, correct))
            for bad in [other, correct.replace(ADMIN, 'example/.Admin'), correct + '\n' + correct]:
                with self.assertRaises(RuntimeError):
                    self.owner(serial, bad, EMPTY)

    def test_isolated_stock_binary(self):
        stock = Device('emulator-5602')
        control = Device('emulator-5598')
        self.assertEqual(stock.api, 37)
        self.assertEqual(stock.name, 'primer-r1-api37-stock-watchdog')
        self.assertEqual(lab_apk(stock), STOCK_LAB)
        self.assertEqual(lab_apk(control), LAB)
        self.assertEqual(lab_apk(Device('emulator-5596')), LAB)
        with patch('pathlib.Path.read_bytes', lambda path: path.name.encode()):
            for device, expected, wrong in [(stock, STOCK_LAB, LAB), (control, LAB, STOCK_LAB)]:
                for apk in (expected, wrong):
                    digest = hashlib.sha256(apk.name.encode()).hexdigest()
                    device.shell = Mock(side_effect=['package:/data/app/test/base.apk', digest + '  base.apk'])
                    if apk == expected:
                        check_apk(device)
                    else:
                        with self.assertRaisesRegex(RuntimeError, 'Lab binary mismatch'):
                            check_apk(device)
        stock.name = control.name
        with self.assertRaises(RuntimeError):
            lab_apk(stock)

    def test_stock_home_requires_reader_foreground(self):
        device = Device('emulator-5602')
        task = f'Task{{type=home I={STOCK_HOME} visible=true}}'
        self.assertTrue(home_task(task, device.serial))
        self.assertFalse(home_task(task, 'emulator-5598'))
        self.assertFalse(home_task(task.replace(STOCK_HOME, ACTIVITY), device.serial))
        state = f'mLockTaskModeState=LOCKED\nResumedActivity: ActivityRecord{{abc u0 {ACTIVITY} t4}}'
        focus = 'mCurrentFocus=Window{abc u0 org.primer.book/org.primer.book.BookActivity}'
        device.shell = Mock(side_effect=[state, STOCK_HOME, focus])
        verify_kiosk(device)
        for bad in [(state, ACTIVITY, focus), (state, STOCK_HOME, focus.replace('BookActivity', 'HomeActivity')),
                    (state, STOCK_HOME, focus + '\n' + focus), (state + '\n' + state, STOCK_HOME, focus)]:
            device.shell = Mock(side_effect=bad)
            with self.assertRaises(RuntimeError):
                verify_kiosk(device)

    def test_empty_requires_fresh_policy_state(self):
        self.assertFalse(self.owner('emulator-5596', 'no owners'))
        self.assertFalse(self.owner('emulator-5598', '', EMPTY))
        for bad in ['', EMPTY.replace('true', 'false'), EMPTY.replace(': -1', ': 0'),
                    EMPTY.replace('State: 0', 'State: 1'), EMPTY + '\nComponentInfo{other}',
                    EMPTY + '\nProfile Owner (User 10)', EMPTY + '\nDevice Owner:',
                    EMPTY + '\nEnabled Device Admins (User 1, provisioningState: 0):']:
            with self.assertRaises(RuntimeError):
                self.owner('emulator-5598', '', bad)
        for serial in ['emulator-5574', 'emulator-5588', 'emulator-5596']:
            with self.assertRaises(RuntimeError):
                self.owner(serial, '', EMPTY)
