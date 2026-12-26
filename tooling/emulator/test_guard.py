import unittest
from unittest.mock import Mock
from guard import Device, inventory, verify

SERIAL='emulator-5570'
GOOD=[SERIAL,'device','product:sdk','transport_id:3']

class GuardTests(unittest.TestCase):
    def test_inventory(self):
        self.assertEqual(verify(inventory('List of devices attached\n'+' '.join(GOOD)),SERIAL),'3')
        for bad in [[], [GOOD,GOOD], [['physical','device']], [GOOD+['usb:1']],
                    [[SERIAL,'offline']], [[SERIAL,'unauthorized']], [GOOD[:-1]],
                    [[SERIAL,'device','transport_id:x']]]:
            with self.assertRaises(RuntimeError):
                verify(bad,SERIAL)
        for invalid in [None,'','emulator-5554','physical','emulator-5570;']:
            with self.assertRaises(RuntimeError):
                Device(invalid)
        with self.assertRaises(RuntimeError):
            inventory('garbage')

    def test_no_mutation(self):
        for names, qemu, changed in [(b'other\nOK',b'1',False),(b'primer-r1-api33\nOK',b'0',False),
                                      (b'primer-r1-api33\nOK',b'1',True)]:
            d=Device(SERIAL)
            d.marker=Mock()
            d.marker.read_text.return_value=SERIAL
            d.devices=Mock(side_effect=[[GOOD], [GOOD[:-1]+['transport_id:4']] if changed else [GOOD]])
            d.raw=Mock(side_effect=[names,qemu])
            with self.assertRaises(RuntimeError):
                d.run('install','test.apk')
            self.assertNotIn('install',str(d.raw.call_args_list))
