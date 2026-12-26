"""Deterministic host action stream for a 100-page synthetic book."""
import json


def actions():
    for _ in range(30):
        yield "cold_start"
    for _ in range(100):
        yield "sleep"
        yield "wake"
    for index in range(200):
        yield "wheel_next" if index % 2 == 0 else "wheel_previous"
    yield "trim"
    yield "kill"
    yield "resume"
    yield "invalid_pack"
    for _ in range(10):
        yield "burst_tap"


if __name__ == "__main__":
    for index, action in enumerate(actions()):
        print(json.dumps(dict(kind="HOST_SYNTHETIC", action=action, index=index)))
