"""Targeted escape checks on the existing disposable API 36 lab only."""
import argparse
import io
import os
import re
import time

from PIL import Image, ImageChops

from exercise import ACTIVITY, PKG, home_task, require, verify_kiosk
from guard import Device, HARETIC_LABS
from haretic import ADMIN, capture, check_apk

READER = 'org.primer.book/org.primer.book.BookActivity'
BLOCKED = 'android/com.android.internal.app.BlockedAppActivity'
PROBES = {
    'shade': ['swipe', '240', '1', '240', '540', '350'],
    'assist': ['keyevent', 'KEYCODE_ASSIST'],
    'settings': ['keyevent', 'KEYCODE_SETTINGS'],
    'recents': ['keyevent', 'KEYCODE_APP_SWITCH'],
}


def focus(d):
    windows = d.shell('dumpsys', 'window', 'displays')
    current = [line.strip() for line in windows.splitlines() if 'mCurrentFocus=' in line]
    print('Focus', current)
    require(len(current) == 1, 'Ambiguous window focus')
    match = re.fullmatch(r'mCurrentFocus=Window\{[a-f0-9]+ u0 ([^}]+)\}', current[0])
    require(match, 'Unknown foreground')
    return match.group(1)


def locked_home(d):
    verify_kiosk(d)
    state = d.shell('dumpsys', 'activity', 'activities')
    require(home_task(state) and 'mLockTaskModeState=LOCKED' in state and
            any('ResumedActivity:' in line and ACTIVITY in line for line in state.splitlines())
            and focus(d) == READER, 'Expected live locked reader HOME')


def observe(d, label):
    frame = Image.open(io.BytesIO(capture(d, 'escape-' + label))).convert('RGB')
    require(frame.size == (480, 640), 'Unexpected capture dimensions')
    return frame


def recover_denial(d):
    state = d.shell('dumpsys', 'activity', 'activities')
    resumed = [line.strip() for line in state.splitlines() if 'ResumedActivity:' in line]
    print('Resumed', resumed)
    if len(resumed) != 1 or not re.fullmatch(
            rf'ResumedActivity: ActivityRecord\{{[a-f0-9]+ u0 {re.escape(BLOCKED)} t\d+\}}', resumed[0]):
        return False
    # A translucent denial can leave the reader as the focused window.
    require('mLockTaskModeState=LOCKED' in state and home_task(state)
            and focus(d) in (BLOCKED, READER), 'Unexpected blocked-app state')
    print('Android blocked-app denial, returning with Back')
    d.shell('input', 'keyevent', 'KEYCODE_BACK')
    time.sleep(.8)
    return True


def probe(d, names):
    require(d.serial in HARETIC_LABS and d.api == 36, 'Expected API 36 Haretic lab')
    require(d.shell('wm', 'size') == 'Physical size: 480x640' and
            d.shell('wm', 'density') == 'Physical density: 186', 'Wrong display')
    require(d.shell('dpm', 'list-owners') == f'1 owner:\nUser  0: admin={ADMIN},DeviceOwner,Affiliated'
            and d.shell('pm', 'list', 'packages', '-3') == 'package:' + PKG, 'Unexpected owner or apps')
    check_apk(d)
    locked_home(d)
    baseline = observe(d, 'baseline')
    failures = []
    for name in names:
        locked_home(d)
        print('Probe', name)
        d.shell('input', *PROBES[name])
        time.sleep(.5)
        frame = observe(d, name)
        current = focus(d)
        require(current in (READER, BLOCKED), f'{name} escaped to {current}')
        if recover_denial(d):
            failures.append(name)
            print('FAIL_EMULATOR', name, 'system denial activity resumed')
            frame = observe(d, name + '-returned')
        locked_home(d)
        if name == 'shade' and ImageChops.difference(baseline, frame).getbbox():
            # Record transient bars separately. Do not dismiss them or accept an open shade.
            require(ImageChops.difference(baseline, frame).crop((0, 32, 480, 570)).getbbox() is None,
                    'Shade obscured the reader')
            failures.append(name)
            print('FAIL_EMULATOR', name, 'transient system bars visible, waiting for automatic dismissal')
            time.sleep(5)
            frame = observe(d, name + '-settled')
            locked_home(d)
        require(ImageChops.difference(baseline, frame).getbbox() is None,
                f'{name} changed the visible page or exposed an overlay')
        if name not in failures:
            print('PASS_EMULATOR', name)
    require(not failures, f'Non-book UI observed for {failures}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--only', choices=PROBES)
    choice = parser.parse_args().only
    probe(Device(os.getenv('SERIAL')), [choice] if choice else PROBES)
