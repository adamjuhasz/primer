"""Lab HOME integration on disposable AOSP only. Never an R1 firmware test."""
import hashlib
import io
import os
import re
import time
import zipfile
from datetime import datetime, timezone

from PIL import Image, ImageChops, ImageStat
from exercise import ACTIVITY, APK, OUT, PACK, PKG, awake, focused, home_component, home_task, require, verify_kiosk
from guard import STOCK_FIXTURE, Device, HARETIC_LABS, CONNECTED_OS, LOCAL

ADMIN = PKG + '/org.primer.policy.PrimerAdmin'
LAB = APK / 'lab/app-lab.apk'
STOCK_LAB = APK / 'stockLab/app-stockLab.apk'


def lab_apk(d):
    if d.serial in CONNECTED_OS:
        require(d.api == 37 and d.name == 'primer-r1-api37' + CONNECTED_OS[d.serial],
                'Unexpected connected profile')
        name = 'PrimerBook.apk' if d.serial == 'emulator-5606' else 'PrimerFixture.apk'
        return LOCAL / 'do/connected' / name
    require(d.serial in HARETIC_LABS and d.name == f'primer-r1-api{d.api}' + HARETIC_LABS[d.serial],
            'Expected disposable HOME profile')
    if d.serial == 'emulator-5602':
        require(d.api == 37, 'Expected API 37 stock control')
        return STOCK_LAB
    if d.serial == STOCK_FIXTURE:
        return LOCAL / 'do/connected/StockFixture.apk'
    return LAB


def capture(d, label):
    timestamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    path = OUT / f'{d.name}-{label}-{timestamp}.png'
    frame = d.run('exec-out', 'screencap', '-p')
    with path.open('xb') as output:
        output.write(frame)
    print('Screenshot', path, flush=True)
    return frame


def acknowledge_tutorial(d):
    # Adult provisioning only. Never dismiss anything after the cold boot under test.
    if os.getenv('PROVISION') != 'yes' or focused(d):
        return
    state = d.shell('dumpsys', 'activity', 'activities')
    require('mLockTaskModeState=LOCKED' in state and
            any('ResumedActivity:' in line and ACTIVITY in line for line in state.splitlines()),
            'Expected locked reader behind tutorial')
    windows = d.shell('dumpsys', 'window', 'windows')
    dialog = re.findall(r'Window #\d+ Window\{[a-f0-9]+ u0 ImmersiveModeConfirmation\}:(.*?)(?=\n  Window #|\Z)',
                        windows, re.S)
    require(len(dialog) == 1 and all(token in dialog[0] for token in (
        'mDisplayId=0 ', 'package=com.android.systemui ', 'IMMERSIVE_CONFIRMATION_WINDOW',
        'Requested w=480 h=640', 'touchable region=SkRegion((0,0,480,276))',
    )), 'Unexpected tutorial window')
    frame = Image.open(io.BytesIO(capture(d, 'tutorial'))).convert('RGB')
    require(frame.size == (480, 640) and frame.getpixel((385, 219)) == (73, 93, 146),
            'Unexpected tutorial button')
    current = [s.strip() for s in d.shell('dumpsys', 'window', 'displays').splitlines()
               if 'mCurrentFocus=' in s]
    require(len(current) == 1 and re.fullmatch(
        r'mCurrentFocus=Window\{[a-f0-9]+ u0 ImmersiveModeConfirmation\}', current[0]),
        'Tutorial lost focus')
    d.shell('input', 'tap', '411', '219')
    time.sleep(1)
    print('Acknowledged Android full-screen tutorial before boot', flush=True)


def check_apk(d):
    paths = d.shell('pm', 'path', PKG).splitlines()
    require(len(paths) == 1 and re.fullmatch(r'package:/data/app/[a-zA-Z0-9_~=/.-]+/base.apk', paths[0]),
            'Expected one installed base APK')
    remote = d.shell('sha256sum', paths[0][8:]).split()[0]
    require(remote == hashlib.sha256(lab_apk(d).read_bytes()).hexdigest(), 'Lab binary mismatch')
    print('Installed lab SHA-256', remote, flush=True)


def check_stock_lock_policy(dump):
    # Android 17 prints both the admin's and the resolved lock-task policy.
    # Only BLOCK_ACTIVITY_START_IN_TASK (64) is allowed. Adding 16 exposes power actions.
    policies = [line.strip() for line in dump.splitlines() if 'LockTaskPolicy {' in line]
    require(set(policies) == {f'LockTaskPolicy {{mPackages= {PKG}; mFlags= 64 }}'},
            'Expected only Primer and no global actions in lock task')


def live_home(d):
    verify_kiosk(d)
    if d.serial == 'emulator-5602':
        check_stock_lock_policy(d.shell('dumpsys', 'device_policy'))
    state = d.shell('dumpsys', 'activity', 'activities')
    resumed = [line for line in state.splitlines() if 'ResumedActivity:' in line]
    require(home_task(state, d.serial) and len(resumed) == 1 and ACTIVITY in resumed[0],
            'Expected exactly one resumed book HOME')


def lab_owner(d):
    require(d.serial in (HARETIC_LABS | CONNECTED_OS) and d.api in (36, 37), 'Expected disposable HOME profile')
    owners = d.shell('dpm', 'list-owners')
    if d.api == 37:
        if owners == f'User 0: admin={ADMIN},DeviceOwner':
            return True
        # Android 17 emits only individual owner lines. Do not trust silence alone.
        state = d.shell('dumpsys', 'device_policy')
        require(not owners and state.startswith('Current Device Policy Manager state:')
                and 'mHasFeature=true' in state and 'Device Owner Type: -1' in state
                and re.findall(r'Enabled Device Admins .*', state)
                == ['Enabled Device Admins (User 0, provisioningState: 0):']
                and not any(marker in state for marker in ('ComponentInfo{', 'Profile Owner (', 'Device Owner:')),
                'Cannot establish empty device policy')
        return False
    if owners == 'no owners':
        return False
    require(owners == f'1 owner:\nUser  0: admin={ADMIN},DeviceOwner,Affiliated',
            'Unexpected Android 16 owner')
    return True


def setup(d):
    require(d.serial in (HARETIC_LABS | CONNECTED_OS) and d.api in (36, 37), 'Use dedicated Haretic lab AVD')
    version = {36: '16', 37: '17'}[d.api]
    require(d.shell('getprop', 'ro.build.version.sdk') == str(d.api)
            and d.shell('getprop', 'ro.build.fingerprint').startswith(
                f'Android/sdk_phone64_arm64/emu64a:{version}/')
            and d.shell('wm','size') == 'Physical size: 480x640'
            and d.shell('wm','density') == 'Physical density: 186', 'Unexpected AVD')
    users = d.shell('pm','list','users')
    require(users.count('UserInfo{') == 1 and 'UserInfo{0:' in users and
            re.findall(r'Accounts:\s*(\d+)', d.shell('dumpsys','account')) == ['0'], 'Need empty owner')
    apps = d.shell('pm','list','packages','-3').splitlines()
    if not lab_owner(d):
        require(os.getenv('PROVISION') == 'yes' and apps in ([], ['package:' + PKG]),
                'Fresh lab only, requires PROVISION=yes')
        awake(d)
        if not apps:
            require(b'Success' in d.run('install','--no-incremental','-t',str(lab_apk(d)),timeout=60),
                    'Lab install failed')
        check_apk(d)
        reply = d.shell('dpm','set-device-owner',ADMIN)
        print(reply, flush=True)
        require('Success' in reply and lab_owner(d), 'Owner refused')
        require('Status: ok' in d.shell('am','start','-W','-n',home_component(d.serial)), 'Initial start failed')
        time.sleep(3)
        # The explicit admin launch establishes persistent HOME. Android can still
        # classify this as a standard task. Keep it inside supervised enrollment.
        acknowledge_tutorial(d)
        verify_kiosk(d)
        state = d.shell('dumpsys','activity','activities')
        resumed = [line for line in state.splitlines() if 'ResumedActivity:' in line]
        require(len(resumed) == 1 and ACTIVITY in resumed[0], 'Unexpected enrollment foreground')
        print('Supervised enrollment only. Live HOME before boot:', home_task(state, d.serial), flush=True)
        d.stop()
        d.boot()
        time.sleep(4)
        check_apk(d)
    else:
        require(apps == ['package:' + PKG],
                'Unexpected lab owner or applications')
        check_apk(d)
    acknowledge_tutorial(d)
    live_home(d)
    d.stop()
    d.boot()
    time.sleep(4)
    check_apk(d)
    live_home(d)


def check_heartbeat(d, awake=True):
    require(d.serial in ('emulator-5602', STOCK_FIXTURE), 'Expected stock lab or stock fixture')
    def sample():
        return d.shell('dumpsys', 'activity', 'service', PKG + '/.HeartbeatService')
    if not awake:
        # Stay off for longer than the watchdog timeout, without sending a wake event.
        time.sleep(13)
        require(sample().startswith('No services match: ' + PKG + '/.HeartbeatService'),
                'Watchdog is still bound in sleep')
        require('mWakefulness=Asleep' in d.shell('dumpsys','power'), 'Unexpected wake')
        print('Watchdog unbound at 13-second sleep check', flush=True)
        return
    def count():
        found = re.findall(r'Primer heartbeat armed=true beats=(\d+)', sample())
        require(len(found) == 1, 'No active heartbeat')
        return int(found[0])
    main = d.shell('pidof', PKG)
    reader = d.shell('pidof', PKG + ':reader')
    require(main.isdecimal() and reader.isdecimal() and main != reader, 'Expected distinct processes')
    before = count()
    time.sleep(2.6)
    after = count()
    require(0 < before < after, 'Reader heartbeat did not advance')
    require(d.shell('pidof', PKG) == main and d.shell('pidof', PKG + ':reader') == reader,
            'HOME or reader process changed during heartbeat sample')
    print('Reader and HOME separate, foreground heartbeat', before, 'to', after, flush=True)


def test(d):
    require(d.serial in HARETIC_LABS, 'Expected lab edition')
    setup(d)
    with zipfile.ZipFile(PACK) as archive:
        def check(label, page):
            time.sleep(.65)
            frame = d.run('exec-out','screencap','-p')
            (OUT / f'{d.name}-{label}.png').write_bytes(frame)
            live_home(d)
            image = Image.open(io.BytesIO(frame)).convert('RGB')
            reference = Image.open(io.BytesIO(archive.read(f'pages/page-{page:03}.jpg'))).convert('RGB')
            require(image.size == reference.size == (480,640), 'Wrong frame dimensions')
            error = ImageStat.Stat(ImageChops.difference(image,reference)).mean
            print(label, 'expected page', page, 'mean absolute RGB error', error, flush=True)
            require(max(error) < 2, 'Frame differs from expected book page')
        check('boot',1)
        if d.serial == 'emulator-5602':
            check_heartbeat(d)
        for code, page in [('DOWN',2),('UP',1)]:
            d.shell('input','keyevent','KEYCODE_DPAD_'+code)
            check(code,page)
        d.shell('input','tap','240','320')
        check('tap',2)
        # A single short press of the R1 side key with the wheel UI off.
        d.shell('input','keyevent','KEYCODE_POWER')
        try:
            time.sleep(.8)
            require('mWakefulness=Asleep' in d.shell('dumpsys','power'), 'No sleep')
            if d.serial == 'emulator-5602':
                check_heartbeat(d, awake=False)
        finally:
            if 'mWakefulness=Asleep' in d.shell('dumpsys', 'power'):
                d.shell('input','keyevent','KEYCODE_POWER')
        time.sleep(1)
        check('wake',2)
        if d.serial == 'emulator-5602':
            check_heartbeat(d)
        d.shell('input','keyevent','KEYCODE_DPAD_UP')
        check('reset',1)


if __name__ == '__main__':
    device = Device(os.getenv('SERIAL'))
    try:
        test(device)
    except Exception:
        if device.serial in HARETIC_LABS:
            try:
                capture(device, 'failure')
            except Exception as error:
                print('Failure screenshot unavailable:', error, flush=True)
        raise
