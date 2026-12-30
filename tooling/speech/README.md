# Offline synthetic speech test

Run from the repository root on macOS with the local Samantha voice, ffmpeg,
Python 3.12, uv and the model ZIP in `.local/speech`. The [voice build guide](../../docs/PUSH_TO_TALK.md#build-and-check) explains how to obtain the model. For an offline install, cache the wheel and its dependencies first.

```sh
uv venv --offline --no-python-downloads .local/speech/venv
UV_CACHE_DIR=.local/speech/cache uv pip install --offline --python .local/speech/venv/bin/python --only-binary :all: vosk==0.3.41
.local/speech/venv/bin/python tooling/speech/host_smoke.py
```

The test verifies the ZIP and extracts it if needed. It reads the Android story vocabulary and phrase lists and prints only synthetic
examples. Timings measure local decoding of 100 ms chunks without real-time
pacing, synthesis or conversion. Silence must produce an empty transcript.
Compare the printed finals with the expected phrases to inspect recognition errors.

## Host checks for the stage 5 reader

Run from the repository root with the project tools and cached dependencies.

```sh
source tooling/env.sh
android/gradlew -p android --offline :core:test :speech:testDebugUnitTest :app:testConnectedLabUnitTest :app:testVoiceLabUnitTest
python3 -B -m unittest haretic.tests.test_voice_increment haretic.tests.test_raw_button
```

The Kotlin tests exercise physical release times, tap ordering, bounded recognition
segments and missed button updates. The policy harness uses test doubles. On the
[stage 5 R1](../../docs/HARDWARE_SESSION.md), the
reader booted with the speech model ready and the microphone idle. Physical button
routing and capture still need verification. **Release the second press before eight
seconds** during supervised tests. A fresh ten-second hold requests shutdown.

## Optional Android test

Stage and build the dedicated test APK from the repository root.

```sh
.local/speech/venv/bin/python tooling/speech/stage_android.py
source tooling/env.sh
android/gradlew -p android --offline -PspeechSmoke=true :speech:testDebugUnitTest :speech:assembleDebugAndroidTest
```

Only the test APK uses the staged assets. With the disposable API 37 speech
AVD running as the sole online device, run the guarded test from the same shell.
Disconnect physical devices first.

```sh
SERIAL=emulator-5618 python3 tooling/emulator/speech.py
```

The test checks permission denial, the filtered dinosaur, bears and rain directions, and silence.
A separate decoder test feeds 24 seconds of synthetic silence and then the rain
phrase to check that recognition still works across multiple eight-second
segments. It runs without a live button or microphone.

The timing test simulates 50 ms microphone frames and the 350 ms release buffer. The dinosaur sentence must
produce a usable partial before simulated release. The SpeechSmoke log reports interactive
state, setup, first allowed words, finalization and time after release. A negative first time
means the decoder supplied no useful partial before finalization. These timings exclude the
microphone, button relay and story service. See the [voice guide](../../docs/PUSH_TO_TALK.md) for how the reader handles taps before and after release. See the [R1 boot record](../../docs/HARDWARE_SESSION.md).
