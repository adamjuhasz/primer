"""Run synthetic page and side-click checks on the no-INTERNET fixture only."""
import os
import re
import time
from zipfile import ZipFile

from connected_os import verify, status
from exercise import awake, PKG, require
from guard import CONNECTED_FIXTURES, Device
from haretic import check_apk, lab_apk, lab_owner


def press(d, count):
    # Simulate completed short presses with device uptime in the same ADB shell.
    # This tests receiver behavior. The OS relay itself is checked on the host.
    command = 'for i in ' + ' '.join(str(i) for i in range(count)) + '''; do
        read s unused < /proc/uptime
        t=${s%.*}; f=${s#*.}
        u=$((t*1000 + (1$f-100)*10))
        am broadcast --user 0 --receiver-registered-only -p org.primer.book \
            -a org.primer.book.SIDE_CLICK --el down $((u-40)) --el up "$u"
        sleep 0.1
    done'''
    require(d.shell(command).count('result=0') == count, 'Failed simulated presses')


def state(d):
    text = status(d)
    result = re.search(r'pages=(\d+) pending=(\w+) spendMicros=(\d+) unknownPrices=0 story=(\d+)', text)
    require(result, 'Missing archive status')
    return int(result[4]), int(result[1]), result[2], int(result[3])


def expect(d, story, count):
    expected = (story, count, 'false', count * 8000 + max(0, count - 1) * 41)
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        if state(d) == expected:
            time.sleep(.8)
            verify(d)
            print('PASS_EMULATOR story', story, 'pages', count)
            return
        time.sleep(.3)
    raise RuntimeError('Unexpected fixture state ' + status(d))


def test(d):
    require(d.serial in CONNECTED_FIXTURES and lab_owner(d), 'Use the isolated fixture AVD')
    check_apk(d)
    with ZipFile(lab_apk(d)) as apk:
        dex = apk.read('classes.dex')
        require(b'offline fixture received' in dex and b'openrouter.ai' not in dex, 'Unexpected transport')
    require('android.permission.INTERNET' not in d.shell('dumpsys', 'package', PKG), 'Network permission')
    awake(d)
    time.sleep(2)
    verify(d)
    if 'keyStored=false' in status(d):
        require(state(d) == (0, 0, 'false', 0), 'Dirty first run')
        d.run('shell', '-T', 'content', 'write', '--user', '0', '--uri',
              'content://org.primer.book.setup/maple-credential', data=b'sk-or-v1-' + b'0'*64)
        expect(d, 0, 1)
    story, count, pending, _ = state(d)
    require(pending == 'false' and count > 0, 'Fixture unsettled')
    if count != 1 or story % 2:
        press(d, 3)
        story += 1
        expect(d, story, 1)
        if story % 2:
            press(d, 3)
            story += 1
            expect(d, story, 1)

    def frame():
        return d.run('exec-out', 'screencap', '-p')

    def wheel(direction):
        d.shell('input', 'keyevent', 'KEYCODE_DPAD_' + direction)
        time.sleep(.6)

    seed = frame()
    d.shell('input', 'tap', '224', '310')
    d.shell('input', 'tap', '224', '310')
    require('396900' in d.shell('dumpsys', 'media.audio_flinger'), 'No Firefly sample')
    expect(d, story, 2)
    second = frame()
    require(seed != second, 'Tap did not change the picture')
    d.shell('input', 'tap', '224', '310')
    expect(d, story, 3)
    require(frame() != second, 'Missing next scene')
    wheel('UP')
    require(frame() == second, 'Previous page mismatch')
    d.shell('input', 'tap', '224', '310')
    expect(d, story, 4)
    wheel('UP')
    require(frame() == second, 'Branch parent mismatch')
    press(d, 2)
    time.sleep(1.1)
    expect(d, story, 4)
    press(d, 1)
    wheel('UP')
    time.sleep(.6)
    expect(d, story, 4)
    require(frame() == seed, 'Delayed click followed the wheel to another page')
    wheel('DOWN')
    require(frame() == second, 'Wheel did not return to the branch point')
    press(d, 1)
    time.sleep(1)
    require(state(d)[2] == 'true', 'Single click did not start generation')
    d.shell('input', 'tap', '224', '310')
    press(d, 1)
    expect(d, story, 5)
    require(frame() != second, 'Single click did not change the picture')
    wheel('UP')
    require(frame() == second, 'Side click did not generate from the displayed page')
    print('PASS_EMULATOR single click, double cancellation, wheel cancellation and shared tap pacing')
    press(d, 3)
    expect(d, story + 1, 1)
    require(frame() != second, 'Reset did not replace picture')
    saved = frame()
    d.stop()
    d.boot()
    time.sleep(4)
    check_apk(d)
    expect(d, story + 1, 1)
    require(frame() == saved and 'keyStored=true' in status(d), 'Seed or enrollment lost across boot')
    d.shell('input', 'tap', '224', '310')
    expect(d, story + 1, 2)
    print('PASS_EMULATOR seed import, tap pacing, wheel, branching, simulated reset and cold persistence')


if __name__ == '__main__':
    test(Device(os.getenv('SERIAL')))
