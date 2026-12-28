#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")/../../../.."
lab=.local/increments/lightlab
llvm=${LLVM_BIN:-/opt/homebrew/opt/llvm/bin}
ld=${LLD:-.local/sdk/build-tools/35.0.0/lld}
name=camera.primer.lightmeter.so
"$llvm/clang" -target aarch64-linux-android35 -std=c11 -fPIC -fvisibility=hidden \
  -Wall -Wextra -Werror -O2 -fstack-protector-strong -D_FORTIFY_SOURCE=2 \
  -isystem "$lab/sdk/include" -c haretic/increments/ambient/hal/meter.c -o "$lab/meter.o"
"$ld" -flavor gnu -shared -soname "$name" -z now -z relro -z noexecstack \
  -z max-page-size=16384 --hash-style=both --build-id=sha1 -z defs \
  "$lab/meter.o" -L"$lab/systemlibs" -lnativewindow -lcamera_metadata -lc -ldl -o "$lab/$name"
"$llvm/llvm-readelf" -d --dyn-syms "$lab/$name" | grep -E 'NEEDED|SONAME| HMI$'
shasum -a 256 "$lab/$name"
