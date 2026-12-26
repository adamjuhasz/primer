"""Supplemental settled-state checks on an already provisioned disposable fault AVD."""
import hashlib
import json
import os
import re
import struct
import time
from datetime import datetime, timezone

from exercise import ACTIVITY, OUT, PKG, Device, require, trace, verify_kiosk


def reader_state(activity, windows):
    """Require one resumed reader, one focused window and dedicated lock task."""
    resumed = [line.strip() for line in activity.splitlines()
               if re.match(r'\s*(?:mResumedActivity|topResumedActivity|ResumedActivity)[:=]', line)]
    locks = re.findall(r'mLockTaskModeState=(\w+)', activity)
    focus = [line.strip() for line in windows.splitlines() if 'mCurrentFocus=' in line]
    return dict(resumed=resumed, lock=locks, focus=focus)


def locked(state):
    reader = re.compile(r'\borg\.primer\.book/(?:org\.primer\.book)?\.BookActivity\b')
    return (state['lock'] == ['LOCKED'] and len(state['focus']) == 1
            and reader.search(state['focus'][0]) is not None
            and bool(state['resumed']) and all(reader.search(line) for line in state['resumed']))


def preflight(d):
    require(d.serial in ('emulator-5584', 'emulator-5586') and d.api == 34,
            'Choose a dedicated API 34 validation profile')
    require(d.shell('getprop', 'ro.build.version.sdk') == '34', 'Wrong SDK')
    require('versionName=0.1.0-dev-fault' in d.shell('dumpsys', 'package', PKG), 'Wrong APK')
    owners = d.shell('dpm', 'list-owners')
    require('DeviceOwner' in owners and PKG+'/org.primer.policy.PrimerAdmin' in owners, 'Wrong owner')
    users = d.shell('pm', 'list', 'users')
    require(users.count('UserInfo{') == 1 and 'UserInfo{0:' in users, 'Need only user 0')
    require(re.findall(r'Accounts:\s*(\d+)', d.shell('dumpsys', 'account')) == ['0'],
            'Need no accounts')
    verify_kiosk(d)


class Matrix:
    def __init__(self, device):
        self.d = device
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        self.folder = OUT / f'{device.name}-matrix-{stamp}'
        self.folder.mkdir()
        self.step = 'preflight'
        self.failed = []
        self.review = []
        self.opening = None
        print('Evidence', self.folder, flush=True)

    def record(self, **fields):
        row = dict(step=self.step, **fields)
        with (self.folder/'checks.jsonl').open('a') as log:
            print(json.dumps(row), file=log)
        print(row, flush=True)

    def capture(self, suffix):
        png = self.d.run('exec-out', 'screencap', '-p')
        require(png.startswith(b'\x89PNG\r\n\x1a\n') and len(png) >= 24, 'Bad screenshot')
        (self.folder/f'{self.step}-{suffix}.png').write_bytes(png)
        size = struct.unpack('>II', png[16:24])
        if suffix == 'settled' and size == (480, 640):
            # None of these probes should turn the page. A non-focusable
            # overlay is invisible to activity and focus checks.
            digest = hashlib.sha256(png).hexdigest()
            if self.step == 'preflight':
                self.opening = digest
            elif self.opening and self.opening != digest:
                self.review.append(self.step)
                self.record(status='REVIEW', reason='Portrait capture changed', sha256=digest)
        return size

    def observe(self):
        windows = self.d.shell('dumpsys', 'window', 'displays')
        activity = self.d.shell('dumpsys', 'activity', 'activities')
        state = reader_state(activity, windows)
        self.record(**state)
        return state

    def check(self, size=(480, 640)):
        time.sleep(.65)
        actual = self.capture('settled')
        state = self.observe()
        if not locked(state):
            self.failed.append(self.step)
            self.record(status='FAIL', reason='Reader lost focus, resumed state or lock')
            time.sleep(2)
            self.capture('recheck')
            again = self.observe()
            if (not locked(again) and self.step in ('split-shortcut', 'settings') and
                    again['lock'] == ['LOCKED'] and len(again['focus']) == 1 and
                    'android/com.android.internal.app.BlockedAppActivity' in again['focus'][0]):
                # Retain the failure even when the documented denial can be dismissed.
                self.record(recovery='Back from persistent Android blocked-app dialog')
                self.d.shell('input', 'keyevent', 'KEYCODE_BACK')
                time.sleep(.8)
                self.capture('after-back')
                again = self.observe()
            require(locked(again), 'Unsafe foreground persists')
        require(actual == size, f'Expected {size}, observed {actual}')
        draws = re.findall(r'draw mode=(\w+) page=(\d+) count=(\d+)', trace(self.d))
        require(draws and draws[-1][0] in ('PAGE', 'END'), 'Missing reader draw')
        status = 'FAIL' if self.step in self.failed else 'REVIEW' if self.step in self.review else 'PASS'
        self.record(status=status, size=actual, lastDraw=draws[-1])

    def action(self, name, *args):
        self.step = name
        self.record(command=args)
        response = self.d.shell(*args)
        if response:
            self.record(response=response)
        self.check()

    def offline(self):
        self.step = 'airplane'
        command = ('cmd', 'connectivity', 'airplane-mode')
        before = self.d.shell(*command)
        require(before in ('enabled', 'disabled'), 'Unknown airplane state')
        try:
            if before == 'disabled':
                self.d.shell(*command, 'enable')
            require(self.d.shell(*command) == 'enabled', 'Airplane mode not enabled')
            self.check()
            self.action('airplane-home', 'input', 'keyevent', 'KEYCODE_HOME')
            self.action('airplane-launch', 'am', 'start', '-W', '-n', ACTIVITY)
            require(self.d.shell(*command) == 'enabled', 'Airplane mode changed')
        finally:
            if before == 'disabled':
                self.d.shell(*command, 'disable')
            require(self.d.shell(*command) == before, 'Airplane restoration failed')

    def rotation(self):
        self.step = 'landscape'
        command = ('wm', 'user-rotation')
        before = self.d.shell(*command)
        require(before in ('free', 'lock 0'), 'Unexpected initial rotation')
        try:
            self.d.shell(*command, 'lock', '1')
            self.check((640, 480))
        finally:
            self.d.shell(*command, *before.split())
            require(self.d.shell(*command) == before, 'Rotation restoration failed')
        self.step = 'portrait'
        self.check()

    def sleep(self):
        self.step = 'sleep-wake'
        try:
            self.d.shell('input', 'keyevent', 'KEYCODE_SLEEP')
            time.sleep(.7)
            power = self.d.shell('dumpsys', 'power')
            require('mWakefulness=Asleep' in power, 'Sleep not observed')
        finally:
            self.d.shell('input', 'keyevent', 'KEYCODE_WAKEUP')
        self.check()

    def battery(self):
        self.step = 'low-battery'
        command = ('dumpsys', 'battery')
        before = self.d.shell(*command)
        require('UPDATES STOPPED' not in before and re.search(r'level: (?:[2-9]\d|100)\b', before),
                'Require normal battery simulation baseline')
        try:
            self.d.shell(*command, 'unplug')
            self.d.shell(*command, 'set', 'level', '12')
            state = self.d.shell(*command)
            require('level: 12' in state and 'UPDATES STOPPED' in state and
                    'powered: true' not in state, 'Low battery simulation failed')
            self.check()
        finally:
            self.d.shell(*command, 'reset')
            require('UPDATES STOPPED' not in self.d.shell(*command), 'Battery reset failed')
        self.step = 'battery-reset'
        self.check()

    def run(self):
        try:
            preflight(self.d)
            self.check()
            self.offline()
            self.rotation()
            self.sleep()
            self.battery()
            self.action('shade', 'input', 'swipe', '240', '1', '240', '540', '350')
            self.action('quick-settings', 'cmd', 'statusbar', 'expand-settings')
            self.action('volume-down', 'input', 'keyevent', 'KEYCODE_VOLUME_DOWN')
            self.action('volume-up', 'input', 'keyevent', 'KEYCODE_VOLUME_UP')
            self.action('split-shortcut', 'input', 'keyevent', '--longpress', 'KEYCODE_APP_SWITCH')
            self.action('settings', 'am', 'start', '-W', '-a', 'android.settings.SETTINGS')
            require(not self.failed and not self.review,
                    f'Foreground failures: {self.failed}, changed captures for review: {self.review}')
        except Exception as error:
            self.record(status='FAIL', reason=str(error))
            if self.step == 'preflight':
                raise
            try:
                self.capture('failure')
                self.observe()
            except Exception as capture_error:
                self.record(captureError=str(capture_error))
            raise


if __name__ == '__main__':
    Matrix(Device(os.getenv('SERIAL'))).run()
