"""Virtual evdev escape and liveness checks for the dedicated book VM."""

import random

KEY, REL, ABS = 1, 2, 3
LEFT, RIGHT, POWER = 105, 106, 116
CLICK, TOUCH = 272, 330
REPORT = (0, 0, 0)
CANCEL = (0, 2, 0)
# Esc, Tab, Enter, Back, Home, Menu, App switch, volume, mute, camera,
# search, sleep, wake, reboot, function keys and secondary mouse buttons.
OTHER = (1, 15, 28, 158, 102, 139, 580, 114, 115, 113, 212, 217,
         142, 143, 408, 59, 60, 88, 273, 274)
MODIFIERS = (29, 42, 56, 97, 100, 125, 126)


def pulse(code):
    return [(KEY, code, 1), (KEY, code, 0)]


def chord(modifier, code):
    return [(KEY, modifier, 1), *pulse(code), (KEY, modifier, 0)]


def swipe(axis, start, end):
    return [(ABS, axis, start), (KEY, TOUCH, 1), REPORT,
            (ABS, axis, end), REPORT, (ABS, axis, start), (KEY, TOUCH, 0)]


def multitouch(reverse):
    first, second = (1, 0) if reverse else (0, 1)
    return [(ABS, 47, 0), (ABS, 57, 4), (ABS, 53, 20), (KEY, TOUCH, 1),
            REPORT, (ABS, 47, 1), (ABS, 57, 5), (ABS, 54, 45), REPORT,
            (ABS, 47, first), (ABS, 57, -1), REPORT, (ABS, 47, second),
            (ABS, 57, -1), (KEY, TOUCH, 0), (ABS, 47, 0)]


def exercise(send):
    """Require an idle, awake page zero and a book with at least one page."""
    rng = random.Random(481)
    state = (0, False)
    events = changes = 0

    def emit(event, expected):
        nonlocal state, events, changes
        actual = send(*event)
        events += 1
        if actual != expected:
            raise AssertionError(f"event {events} {event}: expected {expected}, got {actual}")
        changes += actual != state
        state = actual

    def inert(sequence):
        for event in sequence:
            emit(event, state)

    def press(code, expected):
        emit((KEY, code, 1), expected)
        inert([(KEY, code, 2), (KEY, code, 0), REPORT])

    for code in OTHER:
        inert(pulse(code))
    for modifier in MODIFIERS:
        for code in (RIGHT, POWER, CLICK, TOUCH):
            inert(chord(modifier, code))
    for code in (CLICK, TOUCH):
        inert([(KEY, code, 1), *([REPORT] * 20), (KEY, code, 0)])
        inert([(KEY, code, 1), CANCEL, (KEY, code, 0)])
        inert([(KEY, code, 1), (KEY, code, 1), (KEY, code, 0)])
    for axis, end in ((0, 479), (1, 639)):
        inert(swipe(axis, 0, end))
        inert(swipe(axis, end, 0))
    for reverse in (False, True):
        inert(multitouch(reverse))
    inert([(KEY, CLICK, 1), (REL, 0, 13), (REL, 0, -13), (KEY, CLICK, 0)])
    inert([(KEY, TOUCH, 1), (KEY, CLICK, 1), (KEY, TOUCH, 0), (KEY, CLICK, 0)])
    inert([(KEY, 29, 1), (KEY, 56, 1), *pulse(111), (KEY, 56, 0), (KEY, 29, 0)])
    inert([(KEY, 56, 1), *pulse(15), *pulse(62), (KEY, 56, 0)])
    inert([(KEY, 29, 1), (KEY, 56, 1), *pulse(59), (KEY, 56, 0), (KEY, 29, 0)])
    press(POWER, (0, True))
    inert([*pulse(RIGHT), *pulse(TOUCH), *pulse(CLICK), (REL, 8, 1)])
    press(POWER, (0, False))

    for attempt in range(1000):
        kind = rng.randrange(8)
        pointer = rng.choice((TOUCH, CLICK))
        if kind == 0:
            inert(pulse(rng.choice(OTHER)))
        elif kind == 1:
            inert(chord(rng.choice(MODIFIERS), rng.choice((RIGHT, POWER, pointer))))
        elif kind == 2:
            inert(swipe(rng.randrange(2), 200, 200 + rng.choice((-1, 1)) * rng.randrange(13, 201)))
        elif kind == 3:
            inert(multitouch(rng.choice((False, True))))
        elif kind == 4:
            inert([(KEY, pointer, 1), CANCEL, (KEY, pointer, 0)])
        elif kind == 5:
            inert([(KEY, pointer, 1), *([REPORT] * rng.randrange(20, 30)), (KEY, pointer, 0)])
        elif kind == 6:
            inert([(KEY, rng.choice((POWER, RIGHT, pointer)), 2), (KEY, pointer, 0)])
        else:
            inert([(KEY, pointer, 1), (REL, 8, rng.choice((-1, 1))), (KEY, pointer, 0)])

        if attempt % 10 == 9:
            # Interleave successful navigation with hostile input. Leave at
            # least 100 ms between visible moves, including the return trip.
            mode = (attempt // 10) % 5
            if mode == 0:
                press(RIGHT, (1, False))
            elif mode == 1:
                emit((REL, 8, 1), (1, False))
            elif mode == 2:
                inert([(ABS, 0, 120), (KEY, TOUCH, 1), (ABS, 0, 132)])
                emit((KEY, TOUCH, 0), (1, False))
            elif mode == 3:
                inert([(KEY, CLICK, 1)])
                emit((KEY, CLICK, 0), (1, False))
            else:
                inert([(ABS, 57, 9), (ABS, 53, 150)])
                emit((ABS, 57, -1), (1, False))
            inert([REPORT] * 3)
            if mode % 2:
                press(LEFT, (0, False))
            else:
                emit((REL, 8, -1), (0, False))
            inert([REPORT] * 3)
    return {"attempts": 1000, "events": events, "changes": changes}
