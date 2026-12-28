#!/bin/bash
# Called only by services.py in the restored checkout. Bypass Lineage roomservice.
set -e
test "$PWD" = /work/android && test "$(id -un)" = builder || exit 8
test "$#" = 5 || exit 8
ulimit -n 65536
export HOME=/home/builder GIT_TERMINAL_PROMPT=0 LC_ALL=C.UTF-8
export SOONG_NINJA=ninja GOMAXPROCS=6 GOMEMLIMIT=20GiB
# Match Haretic's services.jar R8 release marker. The offline appliance
# used the permission-only debug path, retaining thousands of extra classes.
export SYSTEM_OPTIMIZE_JAVA=true
set +e
source build/envsetup.sh || exit 9
export LINEAGE_BUILD=r1
_lunch_meat haretic_r1 cp2a user || exit 10
test "$TARGET_PRODUCT" = haretic_r1 && test "$TARGET_BUILD_VARIANT" = user || exit 11
m -j5 services "$@" || exit $?
python3 - <<'PY'
import json, re, zipfile
from pathlib import Path

config = json.loads(Path("out/soong/soong.haretic_r1.variables").read_text())
if config["VendorVars"]["ANDROID"]["SYSTEM_OPTIMIZE_JAVA"] != "true":
    raise SystemExit("unexpected services optimization configuration")
with zipfile.ZipFile("out/target/product/r1/system/framework/services.jar") as jar:
    markers = re.findall(rb'~~R8(\{[^\0]+\})\0', jar.read("classes.dex"))
if len(markers) != 1:
    raise SystemExit("unexpected R8 marker count")
actual = json.loads(markers[0])
for key, value in {"compilation-mode": "release", "min-api": 37, "r8-mode": "full",
                   "sha-1": "3bec476bbff78407704bff11caa40ea817fcb8fa"}.items():
    if actual.get(key) != value:
        raise SystemExit("R8 mismatch " + key)
PY
