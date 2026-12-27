import unittest
from unittest.mock import Mock

from guard import Device
from haretic import ADMIN, lab_owner

EMPTY = """Current Device Policy Manager state:
  mHasFeature=true
  Device Owner Type: -1
  Enabled Device Admins (User 0, provisioningState: 0):"""


class OwnerTests(unittest.TestCase):
    def owner(self, serial, *results):
        device = Device(serial)
        device.shell = Mock(side_effect=results)
        return lab_owner(device)

    def test_different_android_owner_formats(self):
        owner16 = '1 owner:\nUser  0: admin=' + ADMIN + ',DeviceOwner,Affiliated'
        owner17 = 'User 0: admin=' + ADMIN + ',DeviceOwner'
        for serial, correct, other in [('emulator-5596', owner16, owner17),
                                       ('emulator-5598', owner17, owner16)]:
            self.assertTrue(self.owner(serial, correct))
            for bad in [other, correct.replace(ADMIN, 'example/.Admin'), correct + '\n' + correct]:
                with self.assertRaises(RuntimeError):
                    self.owner(serial, bad, EMPTY)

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
