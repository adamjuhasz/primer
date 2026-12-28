#!/bin/bash
# Called only by services.py in the restored checkout. Bypass Lineage roomservice.
set -e
test "$PWD" = /work/android && test "$(id -un)" = builder || exit 8
test "$#" = 5 || exit 8
ulimit -n 65536
export HOME=/home/builder GIT_TERMINAL_PROMPT=0 LC_ALL=C.UTF-8
export SOONG_NINJA=ninja GOMAXPROCS=6 GOMEMLIMIT=20GiB
set +e
source build/envsetup.sh || exit 9
export LINEAGE_BUILD=r1
_lunch_meat haretic_r1 cp2a user || exit 10
test "$TARGET_PRODUCT" = haretic_r1 && test "$TARGET_BUILD_VARIANT" = user || exit 11
m -j5 services "$@"
