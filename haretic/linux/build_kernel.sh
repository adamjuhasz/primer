#!/usr/bin/env bash
# Offline, compile-only reproduction using the archived source identified in sources.json.
set -euo pipefail
[[ $# = 2 && $(uname -sm) = 'Linux x86_64' && $EUID != 0 ]] || {
    echo 'Usage on Linux x86_64 as a non-root builder: build_kernel.sh SOURCE.tar.gz NEW_DIRECTORY' >&2
    exit 2
}
here=$(cd "$(dirname "$0")" && pwd)
archive=$(realpath "$1")
pin=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["kernelExperiment"]["archiveSha256"])' "$here/../sources.json")
[[ $(sha256sum < "$archive" | cut -d' ' -f1) = "$pin" ]] || { echo 'Wrong source archive' >&2; exit 1; }
mkdir -- "$2"
cd -- "$2"
mkdir linux out results
tar -xzf "$archive" --strip-components=1 -C linux
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu-
export KBUILD_BUILD_USER=primer KBUILD_BUILD_HOST=linux
export KBUILD_BUILD_TIMESTAMP='Mon Dec 21 16:57:00 UTC 2026'
make -C linux O="$PWD/out" rabbit_r1_defconfig
linux/scripts/config --file out/.config -e BATTERY_MT6357_R1_SOC
make -C linux O="$PWD/out" olddefconfig
grep -x 'CONFIG_BATTERY_MT6357_R1_SOC=y' out/.config
grep -x 'CONFIG_INPUT_OCH1970=y' out/.config
make -C linux O="$PWD/out" -j4 mediatek/mt6765-rabbit-r1.dtb
# GNU Make jobserver can expose a bare -j to pahole. Bound BTF memory separately.
make -C linux O="$PWD/out" JOBS=1 -j2 Image.gz modules
cp out/.config results/kernel.config
cp out/arch/arm64/boot/{Image.gz,dts/mediatek/mt6765-rabbit-r1.dtb} out/{modules.order,Module.symvers} results/
(
    cd out
    find . -type f -name '*.ko' | LC_ALL=C sort > ../results/modules.list
    while read -r module; do
        echo "$module $(modinfo -F depends "$module") $(modinfo -F vermagic "$module")"
    done < ../results/modules.list > ../results/modules.info
    tar -czf ../results/modules.tar.gz -T ../results/modules.list
)
python3 "$here/check_kernel.py" results
(cd results && sha256sum * >SHA256SUMS)
