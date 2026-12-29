# Offline synthetic speech test

Run from the repository root on macOS with the local Samantha voice, ffmpeg,
Python 3.12 and the model ZIP in `.local/speech`. Install the wheel once.

```sh
uv venv --offline --no-python-downloads .local/speech/venv
UV_CACHE_DIR=.local/speech/cache uv pip install --python .local/speech/venv/bin/python --only-binary :all: vosk==0.3.41
.local/speech/venv/bin/python tooling/speech/host_smoke.py
```

The test verifies the ZIP and extracts it if needed. It reads the Android story vocabulary and phrase lists and prints only synthetic
examples. Timings measure local decoding of 100 ms chunks without real-time
pacing, synthesis or conversion. Silence must produce an empty transcript.
Compare the printed finals with the expected phrases to inspect recognition errors.

## Optional Android test

Stage and build the dedicated test APK from the repository root.

```sh
.local/speech/venv/bin/python tooling/speech/stage_android.py
source tooling/env.sh
android/gradlew -p android --offline -PspeechSmoke=true :speech:testDebugUnitTest :speech:assembleDebugAndroidTest
```

Only the test APK uses the staged assets. With the disposable API 37 speech
AVD running as the sole online device, run the guarded test.

```sh
SERIAL=emulator-5618 python3 tooling/emulator/speech.py
```

The test checks permission denial, the filtered dinosaur, bears and rain directions, and silence.
It simulates 50 ms microphone frames and the 350 ms release buffer. The dinosaur sentence must
produce a usable partial before simulated release. The SpeechSmoke log reports interactive
state, setup, first allowed words, finalization and time after release. A negative first time
means the decoder supplied no useful partial before finalization. These timings exclude the
microphone, button relay and story service. See the [R1 measurements](../../docs/HARDWARE_SESSION.md).
