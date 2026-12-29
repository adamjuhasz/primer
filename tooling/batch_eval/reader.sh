#!/usr/bin/env bash
# Run at the repository root after sourcing tooling/env.sh. Only --live sends requests.
set -euo pipefail
umask 077
test "$#" = 1
case "$1" in --live|--check) ;; *) exit 2 ;; esac
unset OPENROUTER_API_KEY
android/gradlew -p android --offline :illustrations:bundleLibRuntimeToJarDebug :core:jar </dev/null
jars=("$GRADLE_USER_HOME"/caches/modules-2/files-2.1/{org.jetbrains.kotlin/kotlin-stdlib/2.2.21/*/kotlin-stdlib-2.2.21.jar,com.google.code.gson/gson/2.11.0/*/gson-2.11.0.jar}
    android/core/build/libs/core.jar
    android/illustrations/build/intermediates/runtime_library_classes_jar/debug/bundleLibRuntimeToJarDebug/classes.jar)
test "${#jars[@]}" = 4
for jar in "${jars[@]}"; do test -f "$jar"; done
classpath="$(IFS=:; echo "${jars[*]}")"
mkdir -p bench/results
work=$(mktemp -d bench/results/reader-class.XXXXXX)
javac -proc:none -d "$work" -cp "$classpath" tooling/batch_eval/ReaderTrial.java
if [[ "$1" = --live ]]; then
    # stdin is a private pipe. Keep the key out of arguments and child environments.
    java -Djava.awt.headless=true -Dsun.net.http.retryPost=false -cp "$work:$classpath" ReaderTrial --live
fi
