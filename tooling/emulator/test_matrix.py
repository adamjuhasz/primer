import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, call, patch

import matrix

ACTIVITIES = """  topResumedActivity=ActivityRecord{cc3 u0 org.primer.book/.BookActivity t5}
  mResumedActivity: ActivityRecord{cc3 u0 org.primer.book/.BookActivity t5}
  mLockTaskModeState=LOCKED"""
WINDOWS = '  mCurrentFocus=Window{df9 u0 org.primer.book/org.primer.book.BookActivity}'
OTHER = '  mCurrentFocus=Window{ab0 u0 com.android.settings/.Settings}'


class StateTests(unittest.TestCase):
    def test_active_reader(self):
        self.assertTrue(matrix.locked(matrix.reader_state(ACTIVITIES, WINDOWS)))

    def test_reject_ambiguous_or_unsafe_state(self):
        for activity, windows in [
            (ACTIVITIES.replace('LOCKED', 'PINNED'), WINDOWS),
            (ACTIVITIES.replace('LOCKED', 'NONE'), WINDOWS),
            ('mLockTaskModeState=LOCKED', WINDOWS),
            (ACTIVITIES + '\n  ResumedActivity: ActivityRecord{ab0 u0 android/.Dialog}', WINDOWS),
            (ACTIVITIES, 'mCurrentFocus=null'),
            (ACTIVITIES, OTHER),
            (ACTIVITIES, WINDOWS + '\n' + OTHER),
            (ACTIVITIES, WINDOWS.replace('BookActivity', 'BookActivityOther')),
        ]:
            with self.subTest(activity=activity, windows=windows):
                self.assertFalse(matrix.locked(matrix.reader_state(activity, windows)))


class MatrixTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.device = Mock(serial='emulator-5584', api=34)
        self.device.name = 'validation'
        with patch.object(matrix, 'OUT', Path(temp.name)):
            self.runner = matrix.Matrix(self.device)
        mocked = patch('matrix.time.sleep')
        mocked.start()
        self.addCleanup(mocked.stop)

    def test_wrong_profile_stops_before_any_device_access(self):
        for serial, api in [('emulator-5578', 34), ('usb', 34), ('emulator-5584', 36)]:
            self.device.serial, self.device.api = serial, api
            with self.assertRaises(RuntimeError):
                self.runner.run()
            self.assertEqual(self.device.mock_calls, [])

    def test_preflight_requires_owner_and_no_accounts(self):
        baseline = ['34', 'versionName=0.1.0-dev-fault',
                    'User 0: admin=org.primer.book/org.primer.policy.PrimerAdmin,DeviceOwner',
                    'Users:\n UserInfo{0:Owner:13}', 'Accounts: 0']
        with patch.object(matrix, 'verify_kiosk') as verify:
            for index, invalid in enumerate(['33', 'versionName=debug', 'no owners',
                                             'UserInfo{0:Owner:13}\nUserInfo{10:Guest:4}', 'Accounts: 1']):
                with self.subTest(invalid=invalid):
                    replies = baseline.copy()
                    replies[index] = invalid
                    self.device.shell.side_effect = replies
                    with self.assertRaises(RuntimeError):
                        matrix.preflight(self.device)
            verify.assert_not_called()
            self.device.shell.side_effect = baseline
            matrix.preflight(self.device)
            verify.assert_called_once_with(self.device)

    def test_persistent_escape_ends_run_and_records_evidence(self):
        self.device.shell.side_effect = [OTHER, ACTIVITIES] * 3
        self.device.run.return_value = b'\x89PNG\r\n\x1a\n' + bytes(8) + bytes.fromhex('000001e000000280')
        with patch.object(matrix, 'preflight'):
            self.runner.step = 'baseline'
            with self.assertRaisesRegex(RuntimeError, 'Unsafe foreground'):
                self.runner.run()
        self.assertEqual(self.device.shell.call_args_list, [
            call('dumpsys', 'window', 'displays'), call('dumpsys', 'activity', 'activities')
        ] * 3)
        self.assertTrue((self.runner.folder / 'baseline-failure.png').exists())
        rows = [json.loads(line) for line in (self.runner.folder / 'checks.jsonl').read_text().splitlines()]
        self.assertIn('FAIL', [row.get('status') for row in rows])

    def test_recovered_escape_still_fails(self):
        self.device.shell.side_effect = [OTHER, ACTIVITIES, WINDOWS, ACTIVITIES]
        self.runner.capture = Mock(return_value=(480, 640))
        with patch.object(matrix, 'trace', return_value='draw mode=PAGE page=1 count=100'):
            self.runner.check()
        self.assertEqual(self.runner.failed, [self.runner.step])
        self.runner.capture.assert_has_calls([call('settled'), call('recheck')])

    def test_restoration_after_failure(self):
        cases = [
            (self.runner.offline, ['disabled', '', 'enabled', '', 'disabled'],
             call('cmd', 'connectivity', 'airplane-mode', 'disable')),
            (self.runner.rotation, ['lock 0', '', '', 'lock 0'], call('wm', 'user-rotation', 'lock', '0')),
            (self.runner.battery, ['level: 100', '', '', 'UPDATES STOPPED\nlevel: 12', '', 'level: 100'],
             call('dumpsys', 'battery', 'reset')),
            (self.runner.sleep, ['', 'mWakefulness=Asleep', ''], call('input', 'keyevent', 'KEYCODE_WAKEUP')),
        ]
        self.runner.check = Mock(side_effect=RuntimeError('injected failure'))
        for action, responses, cleanup in cases:
            with self.subTest(action=action):
                self.device.shell.reset_mock()
                self.device.shell.side_effect = responses
                with self.assertRaisesRegex(RuntimeError, 'injected failure'):
                    action()
                self.assertIn(cleanup, self.device.shell.call_args_list)

    def test_changed_portrait_requires_review_even_with_book_focus(self):
        prefix = b'\x89PNG\r\n\x1a\n' + bytes(8)
        portrait = prefix + bytes.fromhex('000001e000000280')
        landscape = prefix + bytes.fromhex('00000280000001e0')
        self.device.run.side_effect = [portrait, portrait, landscape, portrait + b'volume']
        for step in ('preflight', 'airplane', 'landscape', 'volume-up'):
            self.runner.step = step
            self.runner.capture('settled')
        self.assertEqual(['volume-up'], self.runner.review)

    def test_existing_battery_override_is_preserved(self):
        self.device.shell.return_value = 'UPDATES STOPPED\nlevel: 100'
        with self.assertRaises(RuntimeError):
            self.runner.battery()
        self.device.shell.assert_called_once_with('dumpsys', 'battery')
