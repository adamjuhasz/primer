#!/bin/bash
set -eo pipefail
source tooling/env.sh
mkdir -p .local/logs bench/results
run_task() {
  case "$1" in
    doctor)
      uname -m; sw_vers; java -version; node -v; npm -v; python3 -V
      test "$(node -v)" = v24.11.1
      java -version 2>&1 | grep 'version "17\.'
      for tool in sdkmanager avdmanager emulator adb; do command -v "$tool"; done
      shasum -a256 -c <<< '81a82aaea5abcc8ff68b3dfcb58b3c3c429378efd98e7433460610fecd7ae45f  android/gradle/wrapper/gradle-wrapper.jar'
      for part in platforms/android-36 build-tools/35.0.0 platform-tools emulator system-images/android-{33,34,36}/default/arm64-v8a; do
        echo "$part"; grep Pkg.Revision "$ANDROID_HOME/$part/source.properties"
      done
      emulator -accel-check
      python3 -c 'import os; from tooling.emulator.guard import PROFILES; print("Selected AVD API", PROFILES.get(os.getenv("SERIAL"),"none"))'
      ;;
    bootstrap) bash tooling/bootstrap.sh ;;
    fixtures) npm --prefix tooling/fixtures run fixtures ;;
    test-host)
      python3 -m unittest discover -s tooling/story_eval
      python3 -B -m unittest discover -s tooling/batch_eval
      python3 -m unittest discover -s tooling/emulator
      python3 -m unittest discover -s tooling/device
      python3 -m unittest discover -s bench/power
      python3 -B -m unittest discover -s haretic/increments/ambient/packaging
      npm --prefix tooling/fixtures test
      android/gradlew -p android :core:test :content:test :illustrations:testReleaseUnitTest :speech:testReleaseUnitTest :app:testDebugUnitTest ;;
    check-docs) python3 -B tooling/check_docs.py ;;
    lint) python3 -B tooling/check_docs.py; npm --prefix tooling/fixtures run lint; android/gradlew -p android :app:lintDebug :policy:lintDebug :app:lintRelease; git diff --check ;;
    build) android/gradlew -p android :app:assembleFault :app:assembleDebug :app:assembleDebugAndroidTest :probe:assembleDebug :probe:assembleDebugAndroidTest :app:assembleRelease; python3 tooling/inspect_apk.py ;;
    build-stock-lab)
      android/gradlew -p android :app:assembleStockLab :app:assembleStockFault :app:assembleConnectedLab :app:lintConnectedLab :app:lintStockLab :app:lintStockFault
      python3 tooling/inspect_stock.py ;;
    fetch-haretic) python3 haretic/build.py --fetch ;;
    build-haretic|test-haretic)
      android/gradlew -p android --offline :app:assembleAppliance :app:assembleLab :app:lintAppliance :app:lintLab
      python3 -u haretic/build.py
      if [[ "$1" == test-haretic ]]; then
        python3 haretic/test_components.py
        python3 haretic/watchdog/test.py
        python3 haretic/power/test.py
        python3 -m unittest discover -s haretic/branding
        python3 haretic/platform_test.py
        python3 haretic/framework/test.py .local/framework
        python3 haretic/immersive/test.py .local/framework
        python3 -m unittest discover -s haretic/tests
      fi ;;
    build-os|test-os|demo-os) bash minimal/task.sh "$1" ;;
    emulator) python3 tooling/emulator/guard.py start ;;
    stop) python3 tooling/emulator/guard.py stop ;;
    test-home-escape) python3 -u tooling/emulator/home_escape.py ;;
    test-home) python3 -u tooling/emulator/haretic.py ;;
    test-matrix) python3 tooling/emulator/matrix.py ;;
    test-stress) python3 tooling/emulator/stress.py ;;
    demo|provision-kiosk|test-emulator|bench-emulator|bench-tear|test-kiosk|test-boots|test-crashes) python3 tooling/emulator/exercise.py "$1" ;;
    battery-model) python3 bench/power/model.py --output bench/results ;;
    hardware-plan) python3 tooling/device/plan.py ;;
    evidence) python3 tooling/evidence.py ;;
    *) exit 2 ;;
  esac
}
# Parse the entire dispatcher before running long jobs, including result recording.
main() {
  commit=$(git rev-parse --short HEAD)
  stamp=$(date -u +%Y%m%dT%H%M%SZ)
  log=".local/logs/$stamp-$1.log"
  echo "Log $log"
  set +e
  ( set -e; run_task "$1" ) 2>&1 | tee "$log"
  rc=${PIPESTATUS[0]}
  selected=''
  case "${SERIAL:-}" in
    emulator-557[02468]|emulator-558[02468]|emulator-559[0246]) selected="$SERIAL" ;;
  esac
  printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$stamp" "$commit" "$1" "$rc" "$log" "$selected" >>.local/history.tsv
  exit "$rc"
}
main "$@"
