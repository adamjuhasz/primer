"""Sample the native reader handoff on the isolated API 37 fixture, never real USB."""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import os
import time

from PIL import Image, ImageChops

from connected_os import verify
from exercise import OUT, awake, require
from guard import Device, ROOT
from haretic import check_apk, lab_owner

# Pin this whole read to one verified QEMU transport. The short capture window
# may miss an intermediate frame on a slow host. Never infer a pass in that case.
SAMPLE = """i=0
while ! pidof org.primer.book >/dev/null && [ $i -lt 300 ]; do sleep 0.04; i=$((i+1)); done
i=0
while [ $i -lt 60 ]; do
 echo PRIMERFRAME
 screencap -p
 sleep .018
 i=$((i+1))
done"""


def sample(device):
    device.stop()
    with ThreadPoolExecutor(1) as pool:
        boot = pool.submit(device.boot)
        for _ in range(600):
            time.sleep(.15)
            rows = device.devices()
            if not rows or (len(rows) == 1 and rows[0][:2] == [device.serial, 'offline']):
                continue
            break
        data = device.run('exec-out', 'sh', '-c', SAMPLE, timeout=50)
        boot.result()
    return [frame for frame in data.split(b'PRIMERFRAME\n') if frame.startswith(b'\x89PNG')]


def picture(data):
    source = Image.open(BytesIO(data))
    require(source.size == (480, 640), 'Unexpected frame size')
    return source.convert('RGB')


def test(device):
    require(device.serial == 'emulator-5612' and lab_owner(device), 'Use the dedicated fox fixture')
    check_apk(device)
    require('android.permission.INTERNET' not in device.shell('dumpsys', 'package', 'org.primer.book'),
            'Expected no network permission')
    awake(device)
    time.sleep(1)
    verify(device)
    page = picture(device.run('exec-out', 'screencap', '-p'))
    cover = Image.open(ROOT / 'Primer-Boot.png').convert('RGB')
    require(page.tobytes() != cover.tobytes(), 'A loaded page is required')
    frames = sample(device)
    check_apk(device)
    verify(device)
    phase = 0
    for index, raw in enumerate(frames):
        current = picture(raw)
        if phase == 0:
            if current.tobytes() != cover.tobytes():
                continue
        elif phase == 1:
            # Look for the actual page growing from the book, with the outside
            # still exactly matching the cover. A full-screen fade cannot pass.
            box = ImageChops.difference(current, cover).getbbox()
            if not box or not (0 < box[0] < 220 and 0 < box[1] < 350 and
                               260 < box[2] < 480 and 350 < box[3] < 640):
                continue
        elif current.tobytes() != page.tobytes():
            continue
        label = ('cover', 'opening', 'restored')[phase]
        path = OUT / f'{device.name}-{label}.png'
        path.write_bytes(raw)
        print('Sample', index, label, path)
        phase += 1
        if phase == 3:
            break
    require(phase == 3 and picture(frames[-1]).tobytes() == page.tobytes(),
            'Incomplete opening sequence or page mismatch')
    print('PASS_EMULATOR exact boot frame, curved reveal, same stored page and locked HOME')


if __name__ == '__main__':
    test(Device(os.getenv('SERIAL')))
