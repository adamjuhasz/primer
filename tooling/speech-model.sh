#!/bin/bash
# Fetch a single pinned offline recognizer model. Only the opt-in voice APK needs it.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
dir=.local/speech
name=vosk-model-small-en-us-0.15.zip
sha=30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498
mkdir -p "$dir"
check_model() { printf '%s  %s\n' "$sha" "$1" | shasum -a 256 -c -; }
if [[ -e "$dir/$name" ]]; then
    check_model "$dir/$name"
    exit
fi
part=$(mktemp "$dir/download.XXXXXX")
trap 'rm -f "$part"' EXIT
curl -fSL --proto '=https' --proto-redir '=https' --max-filesize 41205931 \
    --connect-timeout 15 --max-time 300 "https://alphacephei.com/vosk/models/$name" -o "$part"
check_model "$part"
mv "$part" "$dir/$name"
