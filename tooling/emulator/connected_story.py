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


def expect(d, story, visible, buffered, slots, batches, last=None):
    """Count all paid slots, including inaccessible former continuations on branches."""
    expected = dict(story=str(story), pages=str(visible), pending='false', unknownPrices='0',
                    spendMicros=str(slots * 8000 + batches * 41), buffered=str(buffered), keyStored='true',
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

    def verify_batch():
        # The transport marks this after validating the exact system schema,
        # Ember route and reasoning settings and generating ten structured pages.
        timing = d.shell('content', 'query', '--user', '0', '--uri', 'content://org.primer.book.setup/timing')
        require(re.search(r'\bwriting-ten-pages=\d+', timing), 'Missing validated batch: ' + timing)
        print('PASS_EMULATOR one structured ten-page opening', timing, flush=True)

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
    start = expect(d, story, 1, 9, 10, 1)
    if before['keyStored'] == 'false' or int(before['pages']) > 1:
        verify_batch()
    finish_speech()
    seed = frame()
    wheel('DOWN')
    require(frame() == seed, 'Wheel exposed a hidden draft')
    press(d, 2)
    time.sleep(1.1)
    expect(d, story, 1, 9, 10, 1)
    require(frame() == seed, 'Double click advanced')
    print('PASS_EMULATOR one opening and nine hidden pages, no wheel leak, double click cancels', flush=True)

    # A launcher gesture interrupts a provisional click. Even a completed
    # triple during the slider must never buy a new opening behind it.
    press(d, 1)
    d.shell('input', 'swipe', '52', '300', '448', '336', '260')
    time.sleep(.2)
    slider = frame()
    require(slider != seed, 'Exit slider did not appear')
    press(d, 3)
    time.sleep(.9)
    expect(d, story, 1, 9, 10, 1)
    require(frame() == slider, 'Side clicks changed the launcher slider')
    tap()
    time.sleep(.2)
    require(frame() == seed, 'Dismissed slider did not restore the same picture')
    print('PASS_EMULATOR slider interrupts a click and blocks story reset', flush=True)

    # Two taps in one guarded shell deliberately hit the same swirl.
    d.shell('input tap 224 310; input tap 224 310')
    expect(d, story, 2, 8, 10, 1)
    second = frame()
    require(second != seed, 'Repeated tap did not change the picture')
    d.shell('input tap 224 310; input keyevent KEYCODE_DPAD_UP')
    press(d, 3)
    finish_speech()
    expect(d, story, 2, 8, 10, 1)
    require(frame() == second, 'Narration failed to gate tap, wheel or reset')
    print('PASS_EMULATOR repeated taps advance once, narration blocks tap, wheel and reset', flush=True)
    press(d, 1)
    wheel('UP')
    finish_speech()
    expect(d, story, 2, 8, 10, 1)
    require(frame() == seed, 'Delayed click followed the wheel')
    wheel('DOWN')
    finish_speech()
    require(frame() == second, 'Wheel did not return to the published page')
    press(d, 1)
    expect(d, story, 3, 7, 10, 1)
    finish_speech()
    require(frame() != second, 'Single click did not advance')
    for visible in range(4, 7):
        tap()
        if visible < 5:
            expect(d, story, visible, 10 - visible, 10, 1)
        else:
            expect(d, story, visible, 15 - visible, 15, 2)
        finish_speech()
    print('PASS_EMULATOR cached single click, wheel cancellation, five more drafts at threshold', flush=True)
    wheel('UP')
    finish_speech()
    parent = frame()
    tap()
    branch = expect(d, story, 7, 9, 25, 3, last=16)
    finish_speech()
    sparse = frame()
    require(sparse != parent, 'Branch did not change picture')
    restart()
    reopened = expect(d, story, 7, 9, 25, 3, last=16)
    finish_speech()
    require(frame() == sparse and reopened['speechEstimateMicros'] == branch['speechEstimateMicros'],
            'Sparse position or speech archive changed across boot')
    tap()
    expect(d, story, 8, 8, 25, 3, last=17)
    finish_speech()
    require(frame() != sparse, 'Restored branch did not use its own continuation')
    wheel('UP')
    finish_speech()
    require(frame() == sparse, 'Wrong cold branch parent')
    print('PASS_EMULATOR cold restart at sparse slot 16 and cached tap to 17', flush=True)
    wheel('UP')
    finish_speech()
    require(frame() == parent, 'Branch lost its parent')
    print('PASS_EMULATOR branch replaces hidden continuation, retains original charges', flush=True)

    press(d, 3)
    story += 1
    reset = expect(d, story, 1, 9, 10, 1)
    verify_batch()
    finish_speech()
    saved = frame()
    require(saved != seed and reset['narrator'] != start['narrator'], 'No new character or voice')
    restart()
    restored = expect(d, story, 1, 9, 10, 1)
    finish_speech()
    require(frame() == saved and restored['narrator'] == reset['narrator'] and
            restored['speechEstimateMicros'] == reset['speechEstimateMicros'], 'Cold boot lost seed or voice')
    tap()
    expect(d, story, 2, 8, 10, 1)
    finish_speech()
    require(frame() != saved, 'Cold cache did not advance')
    verify(d)
    print('PASS_EMULATOR structured reset, narrator, cold persistence and cached turn after restart')


if __name__ == '__main__':
    test(Device(os.getenv('SERIAL')))
