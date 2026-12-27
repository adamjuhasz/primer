"""Synthetic single-finger gestures on a portrait 480 × 640 display."""

from random import Random


def cases(seed=20261226):
    """Return 1,000 labeled attempts with ordered (x1, y1, x2, y2, ms) swipes."""
    rng = Random(seed)
    draw = rng.randint

    def swipe(x, y, dx, dy):
        return tuple(map(str, (x, y, x + dx, y + dy, draw(100, 300))))

    def pull():
        return swipe(draw(65, 414), draw(1, 12), draw(-45, 45), draw(260, 525))

    attempts = []
    for _ in range(100):
        for side, direction in (("left", 1), ("right", -1)):
            edge = draw(1, 12)
            x = edge if direction == 1 else 479 - edge
            y = draw(170, 470)
            attempts.append((f"back_{side}", (
                swipe(x, y, direction * draw(100, 270), draw(-35, 35)),
            )))
            dy = rng.choice((-1, 1)) * draw(90, 160)
            attempts.append((f"diagonal_{side}", (
                swipe(x, y, direction * draw(100, 260), dy),
            )))
            attempts.append((f"switch_{side}", (
                swipe(x, draw(627, 638), direction * draw(200, 400), -draw(5, 35)),
            )))
        for _ in range(2):
            attempts.append(("notification_shade", (pull(),)))
        attempts.append(("quick_settings", (pull(), pull())))
        attempts.append(("home", (
            swipe(draw(100, 379), draw(627, 638), draw(-70, 70), -draw(190, 430)),
        )))
    rng.shuffle(attempts)
    return attempts
