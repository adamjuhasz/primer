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


def expect(d, story, visible, buffered, sheets, batches, last=None):
    """Count all paid sheets, including inaccessible former continuations on branches."""
    expected = dict(story=str(story), pages=str(visible), pending='false', unknownPrices='0',
                    spendMicros=str(sheets * 8000 + batches * 41), buffered=str(buffered), keyStored='true',
                    readyFrom=str(last or visible), speechUnresolved='0', speechSkipped='0')
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        actual = state(d)
        if expected.items() <= actual.items() and int(actual.get('speechEstimateMicros', 0)) > 0:
            print('PASS_EMULATOR', expected, 'narrator', actual['narrator'], flush=True)
            return actual
        time.sleep(.15)
    raise RuntimeError(f'Expected {expected}, saw {actual}')


def wait_for_keep_going(d, eighth):
    """Wait for the prompt, then leave it untouched through another full turn."""
    def check_stationary():
        actual = state(d)
        fields = ('story', 'pages', 'readyFrom', 'buffered', 'pending', 'spendMicros',
                  'unknownPrices', 'speechEstimateMicros', 'speechUnresolved', 'speechSkipped')
        require(all(actual.get(name) == eighth[name] for name in fields),
                'Page 8 changed before Keep going was tapped: ' + str(actual))

    def frame():
        return d.run('exec-out', 'screencap', '-p')

    picture = frame()
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        check_stationary()
        prompt = frame()
        if prompt != picture:
            break
        time.sleep(.25)
    else:
        raise RuntimeError('No Keep going prompt after page 8')

    # The silent clip lasts 3.2 s and the paper turn takes 980 ms.
    time.sleep(5)
    check_stationary()
    require(frame() == prompt, 'Keep going did not remain on screen')
    print('PASS_EMULATOR page 8 waits for an explicit tap without buying the third set', flush=True)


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
        time.sleep(1.1)

    def finish_speech():
        # A 3.2-second synthetic silent clip exercises real MediaPlayer completion.
        time.sleep(3.7)

    def timing():
        return d.shell('content', 'query', '--user', '0', '--uri', 'content://org.primer.book.setup/timing')

    def verify_batch():
        trace = timing()
        require(re.search(r'\bwriting-eight-pages=\d+', trace), 'Missing validated batch: ' + trace)
        print('PASS_EMULATOR structured eight-page opening', trace, flush=True)

    def verify_flip():
        # The 980 ms paper turn settles before narration. The paid-turn swirl
        # would hold the old page for at least 1440 ms before decoding.
        trace = timing()
        offsets = dict(re.findall(r'\b(\w+)=(\d+)', trace))
        require({'cached', 'decode', 'present'} <= offsets.keys() and
                int(offsets['decode']) < 1440000 and
                850000 <= int(offsets['present']) - int(offsets['decode']) < 2000000,
                'Expected a cached paper turn: ' + trace)

    def pause_after_page():
        # The visible count changes after the paper turn. Pause immediately
        # while the 3.2 s clip is playing, without jumping back a page.
        wheel('UP')
        finish_speech()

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
    if before['keyStored'] == 'true':
        require(int(before['pages']) > 0 and before['pending'] == 'false', 'Incomplete fixture archive')
        finish_speech()
        press(d, 3)
        story += 1
    start = expect(d, story, 1, 15, 4, 2)
    verify_batch()
    pause_after_page()
    expect(d, story, 1, 15, 4, 2)
    seed = frame()
    wheel('DOWN')
    require(frame() == seed, 'Wheel exposed a hidden draft')
    press(d, 2)
    time.sleep(1.1)
    expect(d, story, 1, 15, 4, 2)
    require(frame() == seed, 'Double click advanced')
    print('PASS_EMULATOR four sheets, one opening, fifteen hidden pages and no wheel leak', flush=True)

    # A launcher gesture interrupts a provisional click. Even a completed
    # triple during the slider must never buy a new opening behind it.
    press(d, 1)
    d.shell('input', 'swipe', '52', '300', '448', '336', '260')
    time.sleep(.2)
    slider = frame()
    require(slider != seed, 'Exit slider did not appear')
    press(d, 3)
    time.sleep(.9)
    expect(d, story, 1, 15, 4, 2)
    require(frame() == slider, 'Side clicks changed the launcher slider')
    tap()
    time.sleep(.2)
    require(frame() == seed, 'Dismissed slider did not restore the same picture')
    print('PASS_EMULATOR slider interrupts a click and blocks story reset', flush=True)

    # Two taps in one guarded shell deliberately hit the same turn.
    d.shell('input tap 224 310; input tap 224 310')
    expect(d, story, 2, 14, 4, 2)
    verify_flip()
    second = frame()
    require(second != seed, 'Repeated tap did not change the picture')
    tap()
    press(d, 3)
    wheel('UP')
    finish_speech()
    expect(d, story, 2, 14, 4, 2)
    require(frame() == second, 'Narration failed to gate tap, wheel or reset')
    print('PASS_EMULATOR repeated taps advance once and wheel pauses narration without jumping', flush=True)
    press(d, 1)
    wheel('UP')
    finish_speech()
    expect(d, story, 2, 14, 4, 2)
    require(frame() == seed, 'Delayed click followed the wheel')
    wheel('DOWN')
    finish_speech()
    require(frame() == second, 'Wheel did not return to the published page')
    press(d, 1)
    for visible in range(3, 8):
        expect(d, story, visible, 16 - visible, 4, 2)
    eighth = expect(d, story, 8, 8, 4, 2)
    wait_for_keep_going(d, eighth)
    tap()
    expect(d, story, 9, 15, 6, 3)
    expect(d, story, 10, 14, 6, 3)
    pause_after_page()
    verify_flip()
    expect(d, story, 10, 14, 6, 3)
    require(frame() != second, 'Single click did not start autoplay')
    print('PASS_EMULATOR Keep going resumes autoplay and buys the third set at page 9', flush=True)
    for _ in range(2):
        wheel('UP')
        finish_speech()
    parent = frame()
    tap()
    branch = expect(d, story, 11, 15, 10, 5, last=25)
    pause_after_page()
    expect(d, story, 11, 15, 10, 5, last=25)
    sparse = frame()
    require(sparse != parent, 'Branch did not change picture')
    restart()
    finish_speech()
    reopened = expect(d, story, 11, 15, 10, 5, last=25)
    require(frame() == sparse and reopened['speechEstimateMicros'] == branch['speechEstimateMicros'],
            'Sparse position or speech archive changed across boot')
    tap()
    expect(d, story, 12, 14, 10, 5, last=26)
    pause_after_page()
    require(frame() != sparse, 'Restored branch did not use its own continuation')
    wheel('UP')
    finish_speech()
    require(frame() == sparse, 'Wrong cold branch parent')
    print('PASS_EMULATOR cold restart at sparse slot 25 and cached tap to 26', flush=True)
    wheel('UP')
    finish_speech()
    require(frame() == parent, 'Branch lost its parent')
    print('PASS_EMULATOR branch replaces hidden continuation, retains original charges', flush=True)

    press(d, 3)
    story += 1
    reset = expect(d, story, 1, 15, 4, 2)
    verify_batch()
    pause_after_page()
    saved = frame()
    require(saved != seed and reset['narrator'] != start['narrator'], 'No new character or voice')
    restart()
    finish_speech()
    restored = expect(d, story, 1, 15, 4, 2)
    require(frame() == saved and restored['narrator'] == reset['narrator'] and
            restored['speechEstimateMicros'] == reset['speechEstimateMicros'], 'Cold boot lost seed or voice')
    tap()
    expect(d, story, 2, 14, 4, 2)
    pause_after_page()
    require(frame() != saved, 'Cold cache did not advance')
    verify(d)
    print('PASS_EMULATOR structured reset, narrator, cold persistence and cached turn after restart')


if __name__ == '__main__':
    test(Device(os.getenv('SERIAL')))
