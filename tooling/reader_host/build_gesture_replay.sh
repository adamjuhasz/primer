#!/bin/bash
# HOST ONLY. Compile a standalone test for the supervised Android runtime.
# No APK install, ADB, system action or app data. Run from the repository root.
set -euo pipefail
source tooling/env.sh
umask 077
android/gradlew -p tooling/reader_host --offline test --tests '*PrimerLinkTest*'
classes=tooling/reader_host/build/classes/kotlin/test
output=$(mktemp -d "$PRIMER_ROOT/.local/replay-XXXXXX")
stdlib=("$GRADLE_USER_HOME"/caches/modules-2/files-2.1/org.jetbrains.kotlin/kotlin-stdlib/2.2.21/*/kotlin-stdlib-2.2.21.jar)
test "${#stdlib[@]}" -eq 1 && test -f "${stdlib[0]}" || exit 1
(
    cd "$classes"
    files=()
    for stem in primer/ButtonEvent primer/ButtonGestureDetector org/primer/book/{PrimerLink,ReaderButtonGestures,DeviceGestureReplay}; do
        test -f "$stem.class"
        files+=("$stem.class")
        for file in "$stem"\$*.class; do
            if test -f "$file"; then files+=("$file"); fi
        done
    done
    jar cf "$output/sources.jar" "${files[@]}"
)
# Match the reader's Android Gradle plugin. The older build-tools D8 cannot
# decode Kotlin 2.2 metadata.
builder=("$GRADLE_USER_HOME"/caches/modules-2/files-2.1/com.android.tools.build/builder/8.13.2/*/builder-8.13.2.jar)
test "${#builder[@]}" -eq 1 && test -f "${builder[0]}" || exit 1
java -cp "${builder[0]}" com.android.tools.r8.D8 \
    --min-api 34 --lib "$ANDROID_HOME/platforms/android-36/android.jar" \
    --output "$output/replay.jar" "$output/sources.jar" "${stdlib[0]}"
shasum -a 256 "$output/replay.jar"
