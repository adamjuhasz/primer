import unittest
from unittest.mock import Mock, patch

from connected_exit import launcher, reader_home
from exercise import PKG, home_component
from guard import STOCK_FIXTURE

CONTROL = 'emulator-5614'
SERVICE = PKG + '/.HeartbeatService'


class ExitTests(unittest.TestCase):
    def fixture(self, serial=STOCK_FIXTURE, beats=(4, 5), pids=('42', '43', '42', '43')):
        device = Mock(serial=serial)
        home = home_component(serial)
        state = (f'Task{{type=home I={home} visible=true}}\n'
                 f'mLockTaskModeState=LOCKED\nResumedActivity: u0 {PKG}/.BookActivity}}')
        values = {
            ('dumpsys', 'activity', 'activities'): state,
            ('dumpsys', 'window', 'displays'): f'mCurrentFocus=Window{{a u0 {PKG}/{PKG}.BookActivity}}',
            ('dumpsys', 'device_policy'): f'LockTaskPolicy {{mPackages= {PKG}; mFlags= 64 }}',
            ('cmd', 'package', 'resolve-activity', '--brief', '-a', 'android.intent.action.MAIN',
             '-c', 'android.intent.category.HOME'): home,
        }
        samples = iter(beats)
        processes = iter(pids)

        def shell(*args):
            if serial == STOCK_FIXTURE:
                if args in (('pidof', PKG), ('pidof', PKG + ':reader')):
                    return next(processes)
                if args == ('dumpsys', 'activity', 'service', SERVICE):
                    return f'Primer heartbeat armed=true beats={next(samples)}'
            return values[args]

        device.shell.side_effect = shell
        return device, values

    @patch('haretic.time.sleep')
    def test_reader_home(self, sleep):
        for serial in (CONTROL, STOCK_FIXTURE):
            device, values = self.fixture(serial)
            reader_home(device)
            key = ('dumpsys', 'activity', 'activities')
            values[key] = values[key].replace('type=home', 'type=standard')
            with self.assertRaisesRegex(RuntimeError, 'resumed book HOME'):
                reader_home(device)
        sleep.assert_called_once_with(2.6)

    @patch('haretic.time.sleep')
    def test_stock_rejects_stalled_or_replaced_reader(self, sleep):
        for beats in ((0, 1), (4, 4), (5, 4)):
            with self.assertRaisesRegex(RuntimeError, 'did not advance'):
                reader_home(self.fixture(beats=beats)[0])
        for pids in (('42', '42'), ('42', ''), ('42', '43', '42', '44')):
            with self.assertRaisesRegex(RuntimeError, 'process'):
                reader_home(self.fixture(pids=pids)[0])

    def test_launcher_requires_unbound_stock_service(self):
        device = Mock(serial=STOCK_FIXTURE)
        state = 'mLockTaskModeState=NONE\nResumedActivity: com.android.launcher3/.Launcher'
        focus = 'mCurrentFocus=com.android.launcher3/.Launcher'
        device.shell.side_effect = [state, focus, 'No services match: ' + SERVICE]
        launcher(device)
        device.shell.side_effect = [state, focus, 'Primer heartbeat armed=false beats=4']
        with self.assertRaisesRegex(RuntimeError, 'Heartbeat still bound'):
            launcher(device)
        device.serial = CONTROL
        device.shell.side_effect = [state, focus]
        launcher(device)
