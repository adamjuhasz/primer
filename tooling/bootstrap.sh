#!/bin/bash
set -eu
source tooling/env.sh
[[ ${APPROVE_SETUP:-} == yes && $(uname -sm) == "Darwin arm64" ]] || { echo 'Requires Apple Silicon and APPROVE_SETUP=yes including SDK license approval'; exit 1; }
mkdir -p "$ANDROID_HOME/cmdline-tools" "$ANDROID_AVD_HOME" .local/logs
if [[ ! -x "$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager" ]]; then
  curl -fsSL https://dl.google.com/android/repository/commandlinetools-mac-13114758_latest.zip -o .local/cmd.zip
  echo '5673201e6f3869f418eeed3b5cb6c4be7401502bd0aae1b12a29d164d647a54e  .local/cmd.zip' | shasum -a 256 -c -
  unzip -q .local/cmd.zip -d .local
  mv .local/cmdline-tools "$ANDROID_HOME/cmdline-tools/latest"
fi
sdkmanager --list >.local/logs/sdk-list
for package in platform-tools 'build-tools;35.0.0' 'platforms;android-36' emulator 'system-images;android-33;default;arm64-v8a' 'system-images;android-34;default;arm64-v8a' 'system-images;android-36;default;arm64-v8a'; do
  grep -Fq "$package " .local/logs/sdk-list || exit 1
  echo "Installing $package"
  yes | sdkmanager --install "$package" >".local/logs/sdk-$package"
done
if [[ ${SDK_ONLY:-} != yes ]]; then
  npm ci --prefix tooling/fixtures
  android/gradlew -p android :core:test
fi
