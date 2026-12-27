"""Exercise the exact VM frame stream. No ADB, USB, physical devices or network."""
import hashlib
from pathlib import Path
import os
import select
import struct
import subprocess
import time
from contextlib import contextmanager

from matrix import exercise

OUT = Path(".local/minimal")
CAPTURES = Path(".local/evidence/minimal")
SIZE = 480 * 640 * 4
BLACK = bytes([0, 0, 0, 255]) * (480 * 640)
NEUTRAL = bytes([215, 231, 240, 255]) * (480 * 640)


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def read(stream, count):
    deadline = time.monotonic() + 10
    buf = bytearray()
    while len(buf) < count:
        if not select.select([stream], [], [], max(0, deadline - time.monotonic()))[0]:
            raise TimeoutError(f"VM stalled at {len(buf)}/{count}")
        chunk = os.read(stream.fileno(), count - len(buf))
        require(chunk, f"VM exited at {len(buf)}/{count}")
        buf.extend(chunk)
    return buf


def capture(name, frame):
    # Preserve exact guest scanout for visual inspection. No screen capture of the Mac.
    path = CAPTURES / (name + ".bgra")
    path.write_bytes(frame)


class VM:
    def __init__(self, process, profile, golden):
        self.child = process
        self.corrupt = profile == "--corrupt"
        self.golden = golden
        self.clock = 0
        self.generation = 2 if self.corrupt else 1
        self.state = None
        self.frame = None
        self.frame_count = 0

    def receive(self, force=False):
        magic, page, flags, generation, size = struct.unpack("<4sHHII", read(self.child.stdout, 16))
        asleep = bool(flags & 1)
        state = page, asleep
        require(magic == b"PRM1" and page <= 100, "unexpected output or page")
        require(flags >> 1 == self.corrupt, f"unexpected flags {flags}")
        require(generation == self.generation, f"unexpected renderer {generation}")
        require(size == (SIZE if force or state != self.state else 0), f"invalid frame size {size}")
        if size:
            frame = read(self.child.stdout, size)
            if asleep:
                require(frame == BLACK, "sleep pixels")
            elif self.corrupt:
                require(frame == NEUTRAL, "fallback pixels")
            else:
                require(hashlib.sha256(frame).hexdigest() == self.golden[page], f"page {page} pixels")
            self.frame = frame
            self.frame_count += 1
        self.state = state
        return state

    def write(self, kind, code, value):
        self.clock += 25
        self.child.stdin.write(struct.pack("<HHiq", kind, code, value, self.clock))
        self.child.stdin.flush()

    def send(self, kind, code, value):
        self.write(kind, code, value)
        return self.receive()

    def power(self):
        page, asleep = self.state
        require(self.send(1, 116, 1) == (page, not asleep), "sleep toggle")
        require(self.send(1, 116, 0) == (page, not asleep), "power up")

    def shutdown(self, real=False):
        self.send(1, 116, 1)
        if real:
            time.sleep(2.1)
        self.clock += 2000
        self.write(1, 116, 0)
        require(self.child.wait(timeout=5) == 0, "guest failed to power off")
        require(not self.child.stdout.read(1), "output after shutdown")

    def fault(self, code):
        previous = self.state
        self.write(0xfffe, code, 0)
        self.generation += 1
        require(self.receive(force=True) == previous, "lost bookmark")


@contextmanager
def guest(golden, profile=""):
    args = [OUT / "vz"] + ([profile] if profile else [])
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        try:
            vm = VM(process, profile, golden)
            require(vm.receive() == (0, False), "first frame")
            yield vm
        finally:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)


def main():
    CAPTURES.mkdir(parents=True, exist_ok=True)
    lines = subprocess.check_output(["go", "run", "./cmd/golden"], cwd="minimal",
                                    timeout=60, text=True).splitlines()
    golden = {int(i): sha for i, sha in map(str.split, lines)}
    require(set(golden) == set(range(101)), "incomplete reference")
    started = time.monotonic()
    for _ in range(20):
        with guest(golden) as vm:
            for code in (1, 2):
                require(vm.send(0xfffe, code, 0) == (0, False), "demo accepted fault command")
            require(vm.send(2, 8, 1) == (1, False), "dead after cold boot")
    print("20 demo cold boots with correct opening and navigation, fault commands inert",
          round(time.monotonic() - started, 2), "seconds total")
    with guest(golden, "--fault") as vm:
        capture("opening", vm.frame)
        print("Linux ARM64 VM", exercise(vm.send))
        for index in range(1, 101):
            vm.clock += 100
            require(vm.send(2, 8, 1) == (index, False), "wheel sequence")
        capture("ending", vm.frame)
        for _ in range(1000):
            vm.send(1, 330, 1)
            require(vm.send(1, 330, 0) == (100, False), "end restarted")
        vm.clock += 100
        require(vm.send(2, 8, -1) == (99, False), "revisit")
        print("100 pictures, end, 1000 terminal taps, reverse navigation")
        for _ in range(100):
            vm.power()
            vm.power()
        print("100 logical sleep/wake cycles on page 99")
        for _ in range(20):
            vm.fault(1)
        start = time.monotonic()
        vm.fault(2)
        elapsed = time.monotonic()-start
        print("20 SIGKILL recoveries, one SIGSTOP recovery in", round(elapsed, 3), "s")
        require(1.5 <= elapsed <= 3, "freeze recovery outside 1.5 to 3 seconds")
        require(vm.send(2, 8, -1) == (98, False), "stuck after recovery")
        require(not select.select([vm.child.stdout], [], [], 1)[0], "unrequested idle output")
        print(vm.frame_count, "validated complete frames, no output over one idle second")
        vm.shutdown()
    with guest(golden, "--fault") as vm:
        vm.send(1, 116, 1)
        vm.send(0, 3, 0)
        vm.clock += 3000
        require(vm.send(1, 116, 0) == (0, True), "shutdown after SYN_DROPPED")
        require(vm.send(2, 8, 1) == (0, True), "stream loss")
    with guest(golden, "--corrupt") as vm:
        capture("fallback", vm.frame)
        require(vm.send(2, 8, 1) == (0, False), "fallback navigation")
        vm.power()
        vm.power()
        vm.shutdown(real=True)
    with guest(golden) as vm:
        vm.shutdown(real=True)
    print("PASS virtual power-off, dropped stream, bounded corrupt-boot fallback, no foreign frames")


if __name__ == "__main__":
    main()
