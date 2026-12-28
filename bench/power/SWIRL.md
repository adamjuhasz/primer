# R1 page-turn power comparison

Use the physical R1 fuel gauge to compare the original bitmap renderer and the
current mesh with its color change and return. Both use the same two predecoded
pictures, fullscreen hardware Canvas, manual brightness and locked reader. The
measurement includes display, system and sampler overhead. It excludes network
generation, image decoding, audio and user pauses. Back-to-back cached turns
are a controlled load. Use a separate mixed-use test for endurance.

## Build without changing the installed reader

From the repo root, provide two different trusted, nonpersonal 480 × 640 PNGs.
Keep the original signed lab APK for rollback. The disposable build needs
the same source, build tools, signing configuration and identity.

```sh
source tooling/env.sh
umask 077
android/gradlew -p android --offline :app:assembleConnectedLab
python3 bench/power/build_swirl.py "$START_PNG" "$END_PNG" .local/swirl-run
python3 -B -m unittest discover -s bench/power
```

The build copies Android into a new local folder. It adds the overlay, the
androidTest copy of the previous renderer and a shell-only measurement path
there. It verifies equality of all ZIP contents except classes.dex and the two
extra assets. Nothing in the build script installs an app or talks to a device.

## Supervised capture

Verify the intended USB device, authenticated transport, stage, user, current
lab APK digest, rollback, signer, TEST_ONLY owner, locked foreground reader
and idle ledger. Check manual brightness, battery and thermal state. Use the
normal guarded lab update procedure. Keep the device supervised throughout any
admin transition. Recheck owner, HOME, lock task, installed hash and unchanged
story before running. Never disable charging, spoof disconnection, enable
wireless debugging or change thermal settings.

The temporary build extends the existing shell UID and DUMP guarded setup
provider. Each operation targets only the reverified transport.

| Operation under `content://org.primer.book.setup/` | Effect |
| --- | --- |
| Query `trial-pilot` | Eight-second plugged test for gauge availability, framing and file transfer. Discard pilot readings. |
| Query `trial-check` | State, active flag and file size. |
| Read `trial-data` | Fetch the completed CSV from the private cache. Verify the reported length and a second read before cleanup. |
| Query `trial-clean` | Delete only the temporary CSV when inactive. Clear the pilot before arming. |
| Query `trial-start` | Wait up to three minutes for actual disconnection. Unplug at the on-screen prompt and leave the R1 stationary. |

A power reconnection during sampling aborts the test. So do loss of the active
reader, insufficient battery, high temperature or elevated thermal status.
The overlay requests screen-on only while active. It saves readings once at
completion and briefly displays a reconnect message. Reverify identity after
replugging, since the transport ID can change. Collect and verify the CSV,
clear the temporary capture and restore the exact regular APK. Revalidate
owner, HOME, lock task, story and ledger. Preserve evidence privately.

## Interpretation

- The schedule comprises 20 seconds of warmup, a static image, eight pairs
  of animation blocks, and the same static image. Each measured block is
  about 20 seconds. The pair order is ABBABAAB, with A meaning old then new
  and B meaning new then old. A block renders ten two-second turns.
- Both versions request delayed frame callbacks during the wait. The new
  renderer requests every display frame during the final 560 ms. Frame
  counts are onDraw calls. They do not measure photon timing.
- A background thread samples [Android battery current](https://developer.android.com/reference/android/os/BatteryManager#BATTERY_PROPERTY_CURRENT_NOW)
  with jittered intervals to reduce aliasing. The Android sign convention is
  negative on discharge. Each row records elapsed milliseconds, block, mode,
  frame count, signed µA, charge counter in µAh, last reported mV, tenths °C,
  plugged state, percent and thermal status. A shared boundary appears twice.
- Run `python3 bench/power/swirl.py capture.csv > comparison.json`.
  The analyzer rejects powered samples, excludes warmup, integrates current
  and instantaneous power over time and normalizes to a two-second turn.
  Positive old-minus-new values favor the new renderer. Static consumption
  is reported separately. Charge-counter endpoints provide a cross-check.
- The 95% paired t intervals use eight differences. They describe variation
  within the run and exclude systematic sensor error. Inspect individual
  blocks, cadence, current changes and charge-counter consistency. Report
  inconclusive results when direction is unresolved. Do not equate process
  CPU savings with battery savings.
