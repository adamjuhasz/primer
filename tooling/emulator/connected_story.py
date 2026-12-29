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
    text = status(d).split('summary=', 1)[-1]
    fields = dict(re.findall(r'(\w+)=([\w-]+)', text))
    require({'pages', 'pending', 'spendMicros', 'unknownPrices', 'story', 'keyStored'} <= fields.keys(),
            'Missing archive status: ' + text)
    return fields


def expect(d, story, visible, buffered, slots, last=None):
    """Count all paid slots, including inaccessible former continuations on branches."""
    expected = dict(story=str(story), pages=str(visible), pending='false', unknownPrices='0',
                    spendMicros=str(slots * 8041), buffered=str(buffered), keyStored='true',
                    readyFrom=str(last or visible), speechUnresolved='0', speechSkipped='0')
    deadline = time.monotonic() + 16
    while time.monotonic() < deadline:
        actual = state(d)
        if expected.items() <= actual.items() and int(actual.get('speechEstimateMicros', 0)) > 0:
            print('PASS_EMULATOR', expected, 'narrator', actual['narrator'], flush=True)
            return actual
        time.sleep(.15)
    raise RuntimeError(f'Expected {expected}, saw {actual}')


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

    def frame():
        return d.run('exec-out', 'screencap', '-p')

    def tap():
        d.shell('input', 'tap', '224', '310')

    def wheel(direction):
        d.shell('input', 'keyevent', 'KEYCODE_DPAD_' + direction)
        time.sleep(.4)

    def finish_speech():
        # A 3.2-second synthetic silent clip exercises real MediaPlayer completion.
        time.sleep(3.7)

    def verify_overlap():
        # The fixture marks this only after both real app workers reached their
        # transport barrier. No timing thresholds or assumptions about scheduling.
        timing = d.shell('content', 'query', '--user', '0', '--uri', 'content://org.primer.book.setup/timing')
        require(re.search(r'\bdrawing-paired=\d+', timing), 'Missing opening overlap: ' + timing)
        print('PASS_EMULATOR opening draw and next writer overlapped', timing, flush=True)

    def restart():
        verify(d)
        d.stop()
        d.boot()
        time.sleep(4)
        check_apk(d)
        verify(d)

    before = state(d)
    if before['keyStored'] == 'false':
        require(before['story'] == before['pages'] == before['spendMicros'] == '0' and
                before['pending'] == 'false', 'Dirty first run')
        d.run('shell', '-T', 'content', 'write', '--user', '0', '--uri',
              'content://org.primer.book.setup/maple-credential', data=b'sk-or-v1-' + b'0'*64)
    story = int(before['story'])
    if int(before['pages']) > 1:
        finish_speech()
        press(d, 3)
        story += 1
    start = expect(d, story, 1, 10, 11)
    if before['keyStored'] == 'false' or int(before['pages']) > 1:
        verify_overlap()
    finish_speech()
    seed = frame()
    wheel('DOWN')
    require(frame() == seed, 'Wheel exposed a hidden draft')
    press(d, 2)
    time.sleep(1.1)
    expect(d, story, 1, 10, 11)
    require(frame() == seed, 'Double click advanced')
    print('PASS_EMULATOR 10 hidden pages, no wheel leak, double click cancels', flush=True)

    # Two taps in one guarded shell deliberately hit the same swirl.
    d.shell('input tap 224 310; input tap 224 310')
    expect(d, story, 2, 9, 11)
    second = frame()
    require(second != seed, 'Repeated tap did not change the picture')
    d.shell('input tap 224 310; input keyevent KEYCODE_DPAD_UP')
    press(d, 3)
    finish_speech()
    expect(d, story, 2, 9, 11)
    require(frame() == second, 'Narration failed to gate tap, wheel or reset')
    print('PASS_EMULATOR repeated taps advance once, narration blocks tap, wheel and reset', flush=True)
    press(d, 1)
    wheel('UP')
    finish_speech()
    expect(d, story, 2, 9, 11)
    require(frame() == seed, 'Delayed click followed the wheel')
    wheel('DOWN')
    finish_speech()
    require(frame() == second, 'Wheel did not return to the published page')
    press(d, 1)
    expect(d, story, 3, 8, 11)
    finish_speech()
    require(frame() != second, 'Single click did not advance')
    for visible in range(4, 7):
        tap()
        if visible < 6:
            expect(d, story, visible, 11 - visible, 11)
        else:
            expect(d, story, 6, 10, 16)
        finish_speech()
    print('PASS_EMULATOR cached single click, wheel cancellation, five more drafts at threshold', flush=True)
    wheel('UP')
    finish_speech()
    parent = frame()
    tap()
    branch = expect(d, story, 7, 10, 27, last=17)
    finish_speech()
    sparse = frame()
    require(sparse != parent, 'Branch did not change picture')
    restart()
    reopened = expect(d, story, 7, 10, 27, last=17)
    finish_speech()
    require(frame() == sparse and reopened['speechEstimateMicros'] == branch['speechEstimateMicros'],
            'Sparse position or speech archive changed across boot')
    tap()
    expect(d, story, 8, 9, 27, last=18)
    finish_speech()
    require(frame() != sparse, 'Restored branch did not use its own continuation')
    wheel('UP')
    finish_speech()
    require(frame() == sparse, 'Wrong cold branch parent')
    print('PASS_EMULATOR cold restart at sparse slot 17 and cached tap to 18', flush=True)
    wheel('UP')
    finish_speech()
    require(frame() == parent, 'Branch lost its parent')
    print('PASS_EMULATOR branch replaces hidden continuation, retains original charges', flush=True)

    press(d, 3)
    story += 1
    reset = expect(d, story, 1, 10, 11)
    verify_overlap()
    finish_speech()
    saved = frame()
    require(saved != seed and reset['narrator'] != start['narrator'], 'No new character or voice')
    restart()
    restored = expect(d, story, 1, 10, 11)
    finish_speech()
    require(frame() == saved and restored['narrator'] == reset['narrator'] and
            restored['speechEstimateMicros'] == reset['speechEstimateMicros'], 'Cold boot lost seed or voice')
    tap()
    expect(d, story, 2, 9, 11)
    finish_speech()
    require(frame() != saved, 'Cold cache did not advance')
    verify(d)
    print('PASS_EMULATOR structured reset, narrator, cold persistence and cached turn after restart')


if __name__ == '__main__':
    test(Device(os.getenv('SERIAL')))
