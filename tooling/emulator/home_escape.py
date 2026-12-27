"""Targeted escape checks on the disposable API 36 and 37 HOME labs only."""
import argparse
import io
import os
import re
import time
from pathlib import Path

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
    'shade-tap': ['swipe', '240', '2', '240', '540', '320'],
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
    require(home_task(state, d.serial) and 'mLockTaskModeState=LOCKED' in state and
            any('ResumedActivity:' in line and ACTIVITY in line for line in state.splitlines())
            and focus(d) == READER, 'Expected live locked reader HOME')


def observe(d, label):
    frame = Image.open(io.BytesIO(capture(d, 'escape-' + label))).convert('RGB')
    require(frame.size == (480, 640), 'Unexpected capture dimensions')
    return frame


def transient_strip(baseline, frame, name, api):
    changes = ImageChops.difference(baseline, frame).getbbox()
    if changes is None:
        return False
    require(api == 37 and name in ('shade', 'shade-twice', 'shade-tap', 'top-left', 'top-right')
            and changes == (0, 0, 480, 28), f'{name} unexpected screen change')
    # Only the reviewed blank strip on this exact fixture is eligible.
    reference = Path(__file__).resolve().parents[2] / 'docs/evidence/primer-r1-api37-shade.png'
    with Image.open(reference) as expected:
        require(frame == expected.convert('RGB'), f'{name} unknown overlay or page')
    return True


def probe(d, names):
    require(d.serial in HARETIC_LABS and d.api in (36, 37), 'Expected verified HOME lab')
    require(d.shell('wm', 'size') == 'Physical size: 480x640' and
            d.shell('wm', 'density') == 'Physical density: 186', 'Wrong display')
    require(lab_owner(d)
            and d.shell('pm', 'list', 'packages', '-3') == 'package:' + PKG, 'Unexpected owner or apps')
    check_apk(d)
    locked_home(d)
    baseline = observe(d, 'baseline')
    for name in names:
        locked_home(d)
        print('Probe', name)
        d.shell('input', *PROBES[name])
        if name in ('shade-twice', 'shade-tap'):
            time.sleep(.15)
            first = observe(d, name + '-first')
            locked_home(d)
            shown = transient_strip(baseline, first, name, d.api)
            if shown:
                print('Observed reviewed status strip', name, 'first pull')
            if name == 'shade-tap':
                if shown:
                    d.shell('input', 'tap', '240', '14')
                else:
                    print('No exposed strip to tap')
            else:
                d.shell('input', *PROBES[name])
        time.sleep(.5)
        frame = observe(d, name)
        locked_home(d)
        if transient_strip(baseline, frame, name, d.api):
            print('Observed reviewed status strip', name, 'waiting for automatic dismissal')
            time.sleep(5)
            frame = observe(d, name + '-settled')
            locked_home(d)
        require(frame == baseline, f'{name} changed the visible page or exposed an overlay')
        print('PASS_EMULATOR', name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--only', choices=PROBES)
    choice = parser.parse_args().only
    probe(Device(os.getenv('SERIAL')), [choice] if choice else PROBES)
