"""Fetch only the pinned Android headers required by this arm64 camera ABI probe."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
from urllib.request import urlopen

root = Path(__file__).resolve().parents[4]
include = root / ".local/increments/lightlab/sdk/include"
pins = {row[0]: row[1:3] for line in (root / "haretic/resolved.lock").read_text().splitlines()
        if len(row := line.split()) >= 3}


def fetch(name):
    target = include / name
    if target.exists():
        return
    if name == "linux/compiler.h":
        # Bionic's generated signal-defs.h includes this private kernel header
        # but requires no declarations from it. It is absent from the UAPI tree.
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("#pragma once\n")
        return
    if name.startswith("hardware/"):
        repo, prefix = "hardware/libhardware", "include_all"
    elif name.startswith("cutils/"):
        repo, prefix = "system/core", "libcutils/include"
    elif name.startswith("system/camera_"):
        repo, prefix = "system/media", "camera/include"
    elif name.startswith("system/"):
        repo, prefix = "system/core", "libsystem/include"
    elif name.startswith("vndk/"):
        repo, prefix = "frameworks/native", "libs/nativewindow/include"
    elif name == "android/rect.h":
        repo, prefix = "frameworks/native", "libs/arect/include"
    elif name in ("android/hardware_buffer.h", "android/data_space.h"):
        repo, prefix = "frameworks/native", "libs/nativewindow/include"
    else:
        repo = "bionic"
        if name.startswith("asm/"):
            prefix = "libc/kernel/uapi/asm-arm64"
        elif name.startswith(("linux/", "asm-generic/")):
            prefix = "libc/kernel/uapi"
        else:
            prefix = "libc/include"
    project, rev = pins[repo]
    url = f"https://raw.githubusercontent.com/{project}/{rev}/{prefix}/{name}"
    with urlopen(url, timeout=15) as response:
        data = response.read(1024 * 1024)
    if len(data) >= 1024 * 1024:
        raise ValueError("Oversized header")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


HEADERS = """
bits/fortify/fcntl.h
bits/fortify/poll.h
bits/fortify/stat.h
bits/fortify/stdio.h
bits/fortify/stdlib.h
bits/fortify/string.h
bits/fortify/strings.h
bits/fortify/unistd.h
alloca.h
android/api-level.h
android/data_space.h
android/hardware_buffer.h
android/legacy_unistd_inlines.h
android/rect.h
android/versioning.h
asm-generic/bitsperlong.h
asm-generic/errno-base.h
asm-generic/errno.h
asm-generic/fcntl.h
asm-generic/hugetlb_encode.h
asm-generic/int-ll64.h
asm-generic/ioctl.h
asm-generic/ioctls.h
asm-generic/mman-common.h
asm-generic/mman.h
asm-generic/poll.h
asm-generic/posix_types.h
asm-generic/resource.h
asm-generic/siginfo.h
asm-generic/signal-defs.h
asm-generic/signal.h
asm-generic/termbits-common.h
asm-generic/termbits.h
asm-generic/termios.h
asm-generic/types.h
asm/bitsperlong.h
asm/errno.h
asm/fcntl.h
asm/ioctl.h
asm/ioctls.h
asm/mman.h
asm/poll.h
asm/posix_types.h
asm/resource.h
asm/sigcontext.h
asm/siginfo.h
asm/signal.h
asm/sve_context.h
asm/termbits.h
asm/termios.h
asm/types.h
asm/unistd.h
asm/unistd_64.h
assert.h
bits/fcntl.h
bits/flock.h
bits/flock64.h
bits/fortify/string.h
bits/fortify/strings.h
bits/getentropy.h
bits/getopt.h
bits/glibc-syscalls.h
bits/ioctl.h
bits/lockf.h
bits/page_size.h
bits/posix_limits.h
bits/pthread_types.h
bits/seek_constants.h
bits/signal_types.h
bits/strcasecmp.h
bits/sysconf.h
bits/timespec.h
bits/wait.h
bits/wchar_limits.h
cutils/compiler.h
cutils/native_handle.h
dlfcn.h
errno.h
fcntl.h
hardware/camera3.h
hardware/camera_common.h
hardware/fb.h
hardware/gralloc.h
hardware/hardware.h
inttypes.h
limits.h
linux/compiler.h
linux/errno.h
linux/fadvise.h
linux/falloc.h
linux/fcntl.h
linux/ioctl.h
linux/limits.h
linux/memfd.h
linux/mman.h
linux/openat2.h
linux/poll.h
linux/posix_types.h
linux/prctl.h
linux/resource.h
linux/sched.h
linux/sched/types.h
linux/signal.h
linux/stat.h
linux/stddef.h
linux/termios.h
linux/time.h
linux/time_types.h
linux/tty.h
linux/types.h
linux/uio.h
linux/wait.h
malloc.h
math.h
poll.h
pthread.h
sched.h
signal.h
stdint.h
stdio.h
stdlib.h
string.h
strings.h
sys/cdefs.h
sys/ioctl.h
sys/mman.h
sys/prctl.h
sys/resource.h
sys/select.h
sys/stat.h
sys/syscall.h
sys/system_properties.h
sys/time.h
sys/types.h
sys/ucontext.h
sys/user.h
sys/wait.h
system/camera.h
system/camera_metadata.h
system/camera_metadata_tags.h
system/camera_vendor_tags.h
system/graphics-base-v1.0.h
system/graphics-base-v1.1.h
system/graphics-base-v1.2.h
system/graphics-base.h
system/graphics-sw.h
system/graphics.h
time.h
unistd.h
vndk/hardware_buffer.h
xlocale.h
""".split()

PROBE = """#include <hardware/camera3.h>
#include <android/hardware_buffer.h>
#include <system/camera_metadata.h>
#include <cutils/native_handle.h>
_Static_assert(sizeof(camera_module_t) == 344, "camera_module_t ABI");
#include <vndk/hardware_buffer.h>
#include <sys/system_properties.h>
#include <unistd.h>
#include <pthread.h>
#include <dlfcn.h>
"""


if __name__ == "__main__":
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(fetch, HEADERS))
    sdk = include.parent
    source = sdk / "probe.c"
    source.write_text(PROBE)
    subprocess.run(["/opt/homebrew/opt/llvm/bin/clang", "-target", "aarch64-linux-android35",
                    "-std=c11", "-fPIC", "-isystem", include, "-c", source,
                    "-o", sdk / "probe.o"], check=True)
