"""Probe touchscreen gestures on unprovisioned connected HOME and isolated swipe controls."""
import os
import time

from PIL import ImageChops
from connected_os import status, verify
from exercise import awake, require
from guard import Device
from haretic import check_apk, lab_owner
from home_escape import PROBES, observe, locked_home


def probe(device):
    require(device.serial in ('emulator-5606', 'emulator-5614') and lab_owner(device), 'Expected unseeded OS lab')
    check_apk(device)
    awake(device)
    time.sleep(2)
    verify(device)
    before = status(device)
    require('keyStored=false' in before and 'pages=0 pending=false' in before, 'Unseeded lab only')
    base = observe(device, 'connected-baseline')
    for name, gesture in PROBES.items():
        locked_home(device)
        device.shell('input', *gesture)
        if name in ('shade-tap', 'shade-twice'):
            time.sleep(.15)
            locked_home(device)
            if name == 'shade-tap':
                device.shell('input', 'tap', '240', '14')
            else:
                device.shell('input', *gesture)
        time.sleep(.5)
        locked_home(device)
        frame = observe(device, name)
        change = ImageChops.difference(base, frame).getbbox()
        if change:
            require(name.startswith(('shade', 'top-')) and change[3] <= 28,
                    f'{name} unexpected change {change}')
            time.sleep(5)
            locked_home(device)
            require(observe(device, name + '-settled') == base, f'{name} persistent change')
        print('PASS_EMULATOR', name, 'transient region', change, flush=True)
    require(status(device) == before, 'Gesture changed story state')


if __name__ == '__main__':
    probe(Device(os.getenv('SERIAL')))
