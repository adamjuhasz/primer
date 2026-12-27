"""Targeted escape checks on the disposable API 36 and 37 HOME labs only."""
import argparse
import io
import os
import re
import time

from PIL import Image, ImageChops

from exercise import ACTIVITY, PKG, home_task, require, verify_kiosk
from guard import Device, HARETIC_LABS
from haretic import capture, check_apk, lab_owner

READER = 'org.primer.book/org.primer.book.BookActivity'
PROBES = {
    'shade': ['swipe', '240', '1', '240', '540', '350'],
    'bottom': ['swipe', '240', '639', '240', '240', '470'],
    'left': ['swipe', '1', '320', '180', '320', '330'],
    'right': ['swipe', '479', '320', '300', '320', '330'],
    'top-left': ['swipe', '38', '2', '38', '562', '410'],
    'top-right': ['swipe', '446', '2', '446', '562', '410'],
    'bottom-slow': ['swipe', '240', '638', '240', '318', '1050'],
    'bottom-left': ['swipe', '2', '638', '201', '298', '370'],
    'bottom-right': ['swipe', '477', '638', '279', '298', '370'],
    'shade-twice': ['swipe', '240', '2', '240', '540', '320'],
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


def probe(d, names):
    require(d.serial in HARETIC_LABS and d.api in (36, 37), 'Expected verified HOME lab')
    require(d.shell('wm', 'size') == 'Physical size: 480x640' and
            d.shell('wm', 'density') == 'Physical density: 186', 'Wrong display')
    require(lab_owner(d)
            and d.shell('pm', 'list', 'packages', '-3') == 'package:' + PKG, 'Unexpected owner or apps')
    check_apk(d)
    locked_home(d)
    baseline = observe(d, 'baseline')
    failures = []
    for name in names:
        locked_home(d)
        print('Probe', name)
        d.shell('input', *PROBES[name])
        if name == 'shade-twice':
            time.sleep(.15)
            observe(d, name + '-first')
            locked_home(d)
            d.shell('input', *PROBES[name])
        time.sleep(.5)
        frame = observe(d, name)
        locked_home(d)
        if ImageChops.difference(baseline, frame).getbbox():
            # Record transient bars separately. Do not dismiss them or accept an open shade.
            require(ImageChops.difference(baseline, frame).crop((0, 32, 480, 570)).getbbox() is None,
                    f'{name} obscured the reader or turned a page')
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
