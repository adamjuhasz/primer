#!/bin/bash
# Local TEST app only. No system install, publishing, signing identity or R1 connection.
set -eo pipefail
[[ "$(uname -s)" == Darwin ]]
android/gradlew -p android --offline :virtual:installDist
mkdir -p .local/preview
out=$(mktemp -d "$PWD/.local/preview/build.XXXXXXXX")
stage="$out/input"
mkdir -p "$stage/fixtures/packs" "$stage/contracts"
cp android/virtual/build/install/virtual/lib/*.jar "$stage"
cp fixtures/packs/demo.primer "$stage/fixtures/packs/"
cp contracts/TEST.der "$stage/contracts/"
# The isolated image decoder needs a real java executable in the runtime.
jpackage --type app-image --input "$stage" --dest "$out" --name "PrimerOS Preview" \
    --main-jar virtual.jar --main-class primer.virtual.SessionKt \
    --add-modules java.desktop,jdk.crypto.ec \
    --jlink-options "--strip-debug --no-man-pages --no-header-files" \
    --java-options '-Dprimer.root=$APPDIR' \
    --java-options '-Dprimer.bookmark=$APPDIR/../../../.position' \
    --mac-package-identifier org.primer.preview
app="$out/PrimerOS Preview.app"
PACK= "$app/Contents/MacOS/PrimerOS Preview" --smoke
printf 'Local TEST preview %s\n' "$app"
