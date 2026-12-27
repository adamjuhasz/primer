"""Exercise the connected HOME on a guarded API 37 control. Never supply a real key."""
import os
import time
from zipfile import ZipFile

from exercise import PKG, awake, focused, require
from guard import CONNECTED_FIXTURES, CONNECTED_OS, Device
from haretic import check_stock_lock_policy, lab_apk, live_home, setup


def status(device):
    return device.shell('content', 'query', '--user', '0', '--uri', 'content://org.primer.book.setup/status')


def verify(device):
    live_home(device)
    check_stock_lock_policy(device.shell('dumpsys', 'device_policy'))
    require(focused(device), 'Reader lost focus')
    require(device.shell('pidof', PKG).isdecimal(), 'Missing reader')


def test(device):
    require(device.serial in CONNECTED_OS, 'Expected a dedicated connected AVD')
    with ZipFile(lab_apk(device)) as apk:
        code = apk.read('classes.dex')
        fixture = device.serial in CONNECTED_FIXTURES
        require((b'openrouter.ai' in code) != fixture and
                (b'offline fixture received' in code) == fixture, 'Wrong transport for this AVD')
        require(not any(x in code for x in (b'HeartbeatService', b'HomeActivity', b'TEST_STALL')),
                'Unexpected stock or fault components')
    setup(device)
    verify(device)
    print('PASS two cold starts, owner HOME, foreground and locked policy')
    print(status(device))
    if not fixture:
        require('keyStored=false' in status(device), 'Expected unprovisioned AVD')
        device.shell('input', 'tap', '232', '368')
        time.sleep(.8)
        require('pages=0 pending=false spendMicros=0' in status(device), 'Unexpected generation')
        verify(device)
    device.shell('input', 'keyevent', 'KEYCODE_SLEEP')
    time.sleep(1)
    require('mWakefulness=Asleep' in device.shell('dumpsys', 'power'), 'Expected sleep')
    awake(device)
    time.sleep(2)
    verify(device)
    print('PASS sleep and wake')


if __name__ == '__main__':
    test(Device(os.getenv('SERIAL')))
