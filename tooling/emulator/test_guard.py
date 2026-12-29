import unittest
from unittest.mock import Mock
from guard import CONNECTED_FIXTURES, Device, inventory, verify

SERIAL='emulator-5570'
GOOD=[SERIAL,'device','product:sdk','transport_id:3']

class GuardTests(unittest.TestCase):
    def test_window_fixture_is_a_dedicated_guarded_android17_profile(self):
        serial = 'emulator-5620'
        d = Device(serial)
        self.assertEqual((d.api, d.name, CONNECTED_FIXTURES[serial]), (37, 'primer-r1-api37-window', '-window'))
        target = [serial, 'device', 'transport_id:16']
        for rows in ([target + ['usb:1']], [target, GOOD], [GOOD], [[serial, 'offline']]):
            with self.assertRaises(RuntimeError):
                verify(rows, serial)
        self.assertEqual(verify([target], serial), '16')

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
            d.local_profile=Mock()
            d.devices=Mock(side_effect=[[GOOD], [GOOD[:-1]+['transport_id:4']] if changed else [GOOD]])
            d.raw=Mock(side_effect=[names,qemu])
            with self.assertRaises(RuntimeError):
                d.run('install','test.apk')
            self.assertNotIn('install',str(d.raw.call_args_list))

    def test_success_uses_exact_transport(self):
        d=Device(SERIAL)
        d.local_profile=Mock()
        d.devices=Mock(return_value=[GOOD])
        d.raw=Mock(side_effect=[b'primer-r1-api33\nOK',b'1',b'success'])
        self.assertEqual(d.run('install','test.apk'),b'success')
        d.raw.assert_called_with('-t','3','install','test.apk')

    def test_local_marker(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from unittest.mock import patch
        with TemporaryDirectory() as tmp, patch('guard.AVDS',Path(tmp).resolve()):
            d=Device(SERIAL)
            d.path.mkdir()
            (d.path/'config.ini').touch()
            d.marker.write_text(SERIAL)
            descriptor=d.path.with_suffix('.ini')
            descriptor.write_text('path='+str(d.path)+'\n')
            d.local_profile()
            descriptor.write_text(descriptor.read_text()+'path=/other\n')
            with self.assertRaises(RuntimeError):
                d.local_profile()
            d.marker.unlink()
            d.marker.symlink_to(descriptor)
            with self.assertRaises(RuntimeError):
                d.local_profile()

    def test_android17_target_repair_is_narrow(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from unittest.mock import patch
        with TemporaryDirectory() as tmp, patch('guard.AVDS', Path(tmp).resolve()):
            device = Device('emulator-5598')
            self.assertEqual(device.api, 37)
            device.path.mkdir()
            config = device.path / 'config.ini'
            image = 'image.sysdir.1=system-images/android-37.0/default/arm64-v8a/\n'
            config.write_text(image)
            descriptor = device.path.with_suffix('.ini')
            prefix = f'path={device.path}\n'
            old = prefix + 'target=android-0\n'
            descriptor.write_text(old)
            device.marker.write_text('emulator-5596')
            with self.assertRaises(RuntimeError):
                device.prepare_android17()
            device.marker.write_text(device.serial)
            for bad in [image.replace('37.0', '36'), image * 2, image + 'image.sysdir.2=other']:
                config.write_text(bad)
                with self.assertRaises(RuntimeError):
                    device.prepare_android17()
                self.assertEqual(descriptor.read_text(), old)
            config.write_text(image)
            for bad in [prefix, prefix + 'target=android-36', old + 'target =android-0']:
                descriptor.write_text(bad)
                with self.assertRaises(RuntimeError):
                    device.prepare_android17()
                self.assertEqual(descriptor.read_text(), bad)
            descriptor.write_text(old)
            device.prepare_android17()
            config.write_text(image.replace('=', ' = '))
            device.prepare_android17()
            self.assertEqual(descriptor.read_text(), prefix + 'target=android-37\n')
