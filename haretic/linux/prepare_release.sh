#!/usr/bin/env bash
# Offline. Use only in a disposable Linux checkout with the matching authorized archive.
set -euo pipefail
[[ $# == 3 && $(uname -sm) == 'Linux x86_64' && $EUID != 0 ]] || {
    echo 'Usage as a non-root builder: prepare_release.sh RELEASE.tar.xz NEW_WORK_DIRECTORY ANDROID_ROOT' >&2
    exit 2
}
bundle=$(dirname "$(dirname "$(realpath "$0")")")
archive=$(realpath "$1")
android=$(realpath "$3")
[[ -d "$android/device/rabbit/r1" && -f "$archive" ]]
pin=$(python3 -c 'import sys,json; print(json.load(open(sys.argv[1]))["privateRelease"]["sha256"])' "$bundle/sources.json")
[[ $(sha256sum < "$archive" | cut -d' ' -f1) == "$pin" ]] || {
    echo "Wrong Haretic archive" >&2
    exit 1
}
umask 077
mkdir -- "$2"
cd -- "$2"
tar --extract --xz --no-same-owner --no-same-permissions --file="$archive" -- manifest.json boot.img dtbo.img super.img
echo '31d01658f2e0f27ef9b7073bb53fc4ba121119b170e6162c5aba4a52102687d5  super.img' | sha256sum -c -
simg2img super.img super.raw
python3 -B "$bundle/linux/extract_release.py" .
fsck.erofs --extract="$PWD/vendor" --no-preserve verified/vendor.img
python3 -B "$bundle/linux/stage_release.py" . "$android"
python3 -B "$bundle/linux/import_vendor.py" vendor "$android"
python3 -B "$bundle/linux/import_pvr.py" vendor "$android"
(cd "$android" && sha256sum -c "$bundle/release-inputs.sha256")
