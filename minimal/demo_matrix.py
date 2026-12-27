"""Exercise the default VM using guest monotonic time and verified scanout."""

import random
import struct
import subprocess
import time

from matrix import (ABS, CANCEL, CLICK, KEY, LEFT, MODIFIERS, OTHER, POWER,
                    REL, RIGHT, TOUCH, chord, multitouch, pulse, swipe)
from test_vm import guest, require


def exercise(vm):
    rng = random.Random(481)
    events = 0

    def send(event, expected=(0, False)):
        nonlocal events
        # The demo timestamps arrival itself. Leave the test-only clock field zero.
        vm.child.stdin.write(struct.pack("<HHiq", *event, 0))
        vm.child.stdin.flush()
        actual = vm.receive()
        events += 1
        require(actual == expected, f"event {events} {event}: {actual} != {expected}")

    def inert(sequence):
        for event in sequence:
            send(event)

    def round_trip(forward):
        time.sleep(0.12)
        inert(forward[:-1])
        send(forward[-1], (1, False))
        if forward[-1] == (KEY, RIGHT, 1):
            send((KEY, RIGHT, 0), (1, False))
        time.sleep(0.12)
        send((KEY, LEFT, 1))
        send((KEY, LEFT, 0))

    for code in OTHER:
        inert(pulse(code))
    for mod in MODIFIERS:
        for code in (POWER, RIGHT, CLICK, TOUCH):
            inert(chord(mod, code))
    inert([(KEY, 29, 1), (KEY, 56, 1), *pulse(111), (KEY, 56, 0), (KEY, 29, 0)])
    inert(chord(56, 15))
    inert(chord(56, 62))
    for axis, edge in ((0, 479), (1, 639)):
        inert(swipe(axis, 0, edge))
        inert(swipe(axis, edge, 0))
    for reverse in (True, False):
        inert(multitouch(reverse))
    inert([(KEY, CLICK, 1), (REL, 0, 15), (REL, 0, -15), (KEY, CLICK, 0)])
    inert([(KEY, TOUCH, 1), CANCEL, (KEY, TOUCH, 0)])
    send((KEY, TOUCH, 1))
    time.sleep(0.55)
    send((KEY, TOUCH, 0))
    round_trip(pulse(CLICK))
    round_trip(pulse(TOUCH))
    round_trip([(REL, 8, 1)])
    round_trip([(KEY, RIGHT, 1)])

    for attempt in range(1000):
        kind = rng.randrange(8)
        if kind < 3:
            inert(pulse(rng.choice(OTHER)))
        elif kind == 3:
            inert(chord(rng.choice(MODIFIERS), rng.choice((RIGHT, POWER, CLICK, TOUCH))))
        elif kind == 4:
            inert([(KEY, rng.choice((RIGHT, POWER, CLICK, TOUCH)), 2)])
        elif kind == 5:
            inert(swipe(rng.randrange(2), 0, rng.randrange(13, 480)))
        elif kind == 6:
            inert(multitouch(rng.choice((True, False))))
        else:
            pointer = rng.choice((CLICK, TOUCH))
            inert([(KEY, pointer, 1), CANCEL, (KEY, pointer, 0)])
        if attempt % 200 == 199:
            round_trip(pulse(CLICK))

    for asleep in (True, False):
        for event in pulse(POWER):
            send(event, (0, asleep))
        if asleep:
            for event in [*pulse(RIGHT), *pulse(CLICK), (REL, 8, 1)]:
                send(event, (0, True))
    round_trip(pulse(TOUCH))
    return events


def main():
    started = time.monotonic()
    lines = subprocess.check_output(["go", "run", "./cmd/golden"], cwd="minimal",
                                    timeout=60, text=True).splitlines()
    golden = {int(i): sha for i, sha in map(str.split, lines)}
    require(set(golden) == set(range(101)), "incomplete reference")
    with guest(golden) as vm:
        events = exercise(vm)
        print("PASS default VM, 1000 seeded attempts plus explicit checks,",
              events, "events,", vm.frame_count, "verified frames,",
              round(time.monotonic() - started, 2), "seconds")


if __name__ == "__main__":
    main()
