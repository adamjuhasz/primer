"""Test a deliberate launcher round-trip on isolated Android 17 reader fixtures."""
import io
import os
import time
from zipfile import ZipFile

from PIL import Image

from connected_os import status
from connected_story import press
from exercise import PKG, awake, require
from guard import Device, STOCK_FIXTURE
from haretic import (capture, check_apk, check_heartbeat, check_stock_lock_policy,
                     lab_apk, lab_owner, live_home, setup)


def launcher(d):
    state = d.shell('dumpsys', 'activity', 'activities')
    windows = d.shell('dumpsys', 'window', 'displays')
    require('mLockTaskModeState=NONE' in state and
            any('ResumedActivity:' in line and 'com.android.launcher3/' in line
                for line in state.splitlines()) and
            not any('Hist ' in line and PKG in line for line in state.splitlines()) and
            any('mCurrentFocus=' in line and 'com.android.launcher3/' in line
                for line in windows.splitlines()), 'Expected focused launcher with no reader task')
    if d.serial == STOCK_FIXTURE:
        service = PKG + '/.HeartbeatService'
        require(d.shell('dumpsys', 'activity', 'service', service)
                .startswith('No services match: ' + service), 'Heartbeat still bound')


def reader_home(d):
    live_home(d)
    check_stock_lock_policy(d.shell('dumpsys', 'device_policy'))
    if d.serial == STOCK_FIXTURE:
        check_heartbeat(d)
        live_home(d)


def test(d):
    require(d.serial in ('emulator-5614', STOCK_FIXTURE), 'Use a dedicated swipe fixture')
    with ZipFile(lab_apk(d)) as apk:
        dex = apk.read('classes.dex')
        require(b'offline fixture received' in dex and b'openrouter.ai' not in dex and
                (b'HeartbeatService' in dex) == (d.serial == STOCK_FIXTURE), 'Unexpected fixture')
    if os.getenv('PROVISION') == 'yes':
        setup(d)
    require(lab_owner(d), 'Missing fixture owner')
    check_apk(d)
    require('android.permission.INTERNET' not in d.shell('dumpsys', 'package', PKG), 'Network permission')
    awake(d)
    time.sleep(2)
    reader_home(d)
    start = status(d)
    require('pending=false' in start, 'Wait for an idle story')

    def swipe(x, y, end, height):
        d.shell('input', 'swipe', *map(str, [x, y, end, height, 450]))
        time.sleep(.3)

    def frame():
        return Image.open(io.BytesIO(d.run('exec-out', 'screencap', '-p'))).convert('RGB').tobytes()

    def reveal():
        swipe(39, 243, 438, 383)
        require(frame() != page, 'Missing slider')

    page = frame()
    for stroke in [(38, 260, 307, 291), (417, 236, 48, 263), (65, 140, 423, 523)]:
        swipe(*stroke)
        require(frame() == page, 'Unexpected page or slider')
    reveal()
    slider = frame()
    press(d, 1)
    time.sleep(1)
    require(frame() == slider and status(d) == start, 'Side click generated through slider')
    swipe(95, 517, 272, 501)
    require(frame() == slider, 'Incomplete drag failed to reset')
    d.shell('input', 'tap', '272', '197')
    time.sleep(.3)
    require(frame() == page, 'Outside tap should cancel')
    reveal()
    time.sleep(8.2)
    require(frame() == page, 'Stale slider')
    for before_sleep in (reveal, lambda: press(d, 1)):
        before_sleep()
        d.shell('input', 'keyevent', 'KEYCODE_SLEEP')
        time.sleep(1.5)
        require('mWakefulness=Asleep' in d.shell('dumpsys', 'power'), 'Expected sleep')
        awake(d)
        time.sleep(2)
        live_home(d)
        require(frame() == page and status(d) == start, 'Sleep cancellation or unintended page turn')
    print('PASS_EMULATOR negative strokes, short drag, outside tap, timeout and pending click cancellation')
    reveal()
    capture(d, 'slider')
    live_home(d)
    swipe(93, 501, 398, 555)
    time.sleep(5)
    launcher(d)
    time.sleep(16)
    launcher(d)
    print('PASS_EMULATOR reader task removed, launcher retains focus, device owner retained')
    require(lab_owner(d), 'Lost owner')
    # Use the app drawer on these pinned, otherwise empty 480x640 AVDs.
    for _ in range(3):
        launcher(d)
        d.shell('input', 'swipe', '240', '515', '240', '51', '170')
        time.sleep(1)
        drawer = Image.open(io.BytesIO(capture(d, 'drawer'))).convert('RGB')
        if drawer.getpixel((46, 443)) == (0, 0, 0) and drawer.getpixel((66, 460)) == (253, 91, 15):
            break
    else:
        raise RuntimeError('Expected Primer fox in app drawer')
    d.shell('input', 'tap', '66', '460')
    time.sleep(3)
    reader_home(d)
    require(frame() == page and status(d) == start, 'Reader failed to restore')
    print('PASS_EMULATOR Primer icon relocked same page')
    reveal()
    swipe(96, 510, 380, 458)
    time.sleep(5)
    launcher(d)
    d.stop()
    d.boot()
    time.sleep(5)
    check_apk(d)
    reader_home(d)
    require(frame() == page, 'Expected restored page after cold boot')
    print('PASS_EMULATOR cold boot from launcher returns to locked reader')


if __name__ == '__main__':
    test(Device(os.getenv('SERIAL')))
