#!/usr/bin/env bash
# Run after source tooling/env.sh. --live reads a key from a private pipe after compilation.
set -euo pipefail
umask 077
unset OPENROUTER_API_KEY
android/gradlew -p android --offline :illustrations:bundleLibRuntimeToJarDebug :core:jar </dev/null
jars=("$GRADLE_USER_HOME"/caches/modules-2/files-2.1/{org.jetbrains.kotlin/kotlin-stdlib/2.2.21/*/kotlin-stdlib-2.2.21.jar,com.google.code.gson/gson/2.11.0/*/gson-2.11.0.jar}
    android/core/build/libs/core.jar
    android/illustrations/build/intermediates/runtime_library_classes_jar/debug/bundleLibRuntimeToJarDebug/classes.jar)
test "${#jars[@]}" = 4
for jar in "${jars[@]}"; do test -f "$jar"; done
mkdir -p bench/results
work=$(mktemp -d bench/results/writer-class.XXXXXX)
classpath="$(IFS=:; echo "${jars[*]}")"
javac -proc:none -d "$work" -cp "$classpath" tooling/story_eval/WriterContract.java
module=writers
case "${1:-}" in
    ten) module=ten_pages; shift ;;
    branch) module=ten_branch; shift ;;
    picnic) module=writer_endurance; shift ;;
    media) module=media_trial; shift ;;
    window) module=writer_window; shift ;;
esac
python3 -B -m "tooling.story_eval.$module" --classpath "$work:$classpath" "$@"
