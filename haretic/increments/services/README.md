# Isolated services comparison

For a completed stage 5 workspace, use the [private cache restore and verification procedure](CACHE.md). The steps below start from the earlier cold archive.

HOST only. Use a new disposable, verified Dec 27 cold restore in /work on the
original x86-64 Linux builder configuration. Keep nsjail enabled. Do not
apply the connected delta. The first build restores frameworks/base to
Haretic deae936a3562542ec9cdba9b676e2d9b4d480539. The other projects and
product configuration still come from the offline appliance. This is not a
reproduction of a published Haretic release or a deployable system.

The archived hardware-face patch removed a required library. Stage only the
[FaceUnlock framework subtree](https://github.com/haretic/android_packages_apps_FaceUnlock/tree/19271bd1333f8a804f07ba4cfda2db3e3142c831/framework)
at /work/android/packages/apps/FaceUnlock/framework. The eight Git blobs in
face.blobs include LMOFaceServer and its AIDL client. No app, overlay or
Git metadata belongs in this directory. Keep the services and button
directories together outside the Android source root.

Run as builder, with no other build running, from the services directory.

```sh
flock -n /work/.sync.lock python3 services.py
flock -n /work/.sync.lock python3 services.py --build
```

Preflight checks HEAD, the index, all changed paths and the content hashes.
cold.sha256 reconstructs the original framework, immersive, SystemUI power,
heartbeat and hardware-face patches plus the two watchdog files from the
archived source inputs. A dash indicates the deleted FaceUnlockHelper.
Unexpected differences block restoration. The build changes the restored
checkout and its output tree in place. It restores only those listed paths,
checks for a clean framework, builds services, applies the isolated button
patch and builds again. The final checkout retains that patch.

Preserve the command log and /work/services-results. The comparison records
hashes for services.jar, its DEX entries, profile and arm64 ART, ODEX and
VDEX files. A changed JAR can invalidate preoptimization and downstream
classpath assumptions. This check does not verify device compatibility or
authorize swapping any files into another build. If a baseline build fails,
preserve its results by moving the directory aside and retry with
`--from-baseline --build` only after resolving the failure. Any unrecognized
source state requires investigation.

## Third build with the connectedLab watchdog

Keep the same disposable checkout, saved results and lock. Preserve the
repository layout outside the Android tree so the helper can load
`increments/watchdog/PrimerWatchdog.java`, `watchdog/RebootGuard.java` and
`watchdog/heartbeat.patch` relative to `haretic/`. See
[stage 3](../watchdog/README.md) for the recovery behavior.

After both earlier builds succeed, run from the services directory as builder.

```sh
flock -n /work/.sync.lock python3 watchdog.py
flock -n /work/.sync.lock python3 watchdog.py --build
```

Each invocation checks the button checkout, both saved builds against
`comparison.json`, the live button outputs and the exact watchdog inputs.
The first invocation only checks prerequisites. With `--build` the helper
applies the ATM hook, adds the two pinned Java files and runs the same
services compiler. It verifies the four changed paths and their contents,
then checks the DEX for the button, watchdog classes, ATM field, recovery
thread and reservation marker. The DEX must differ from the button build.

Keep `/work/services-results/watchdog/` and its sibling `watchdog.json` with
the earlier comparison. The report records the input hashes, both output
sets and the files changed since the button build. A failure can leave
patched sources and partial outputs. Preserve the logs and start from a
fresh verified restore for a retry. These are host comparison artifacts.

Host tests from the PrimerOS repository root use the cached policy if present.

```sh
source tooling/env.sh
python3 -m unittest haretic.increments.services.test_services haretic.tests.test_button_increment haretic.tests.test_watchdog_increment -v
```

The stock R8 marker records release compilation, full mode and API 37.
The Dec 27 appliance selected `SYSTEM_OPTIMIZE_JAVA=false`, retaining
permission-only debug shrinking. The comparison builds request the stock
release mode and verify both the Soong setting and final JAR marker.
Compare class, method, external reference and resource drift with
[the DEX diagnostics](../dex/README.md). Never copy the cold tree's ODEX
artifacts across boot classpaths.

Restore the original `device/rabbit/r1/permissions/r1-hardware.xml` before
compiling. The script checks the exact cold and upstream digests and refuses
unknown or staged changes. The Android feature generator turns unavailable
features into R8 assumptions. Leaving the offline declarations in place
removed telephony and Wi-Fi Direct services even with an unchanged Java tree.
Only camera flash and compass should be unavailable through this file.
The full services.jar and profile must match the official release at the
baseline. The change to Java optimization does not guarantee this match.

## Optional fourth comparison for a supervised voice trial

After the successful watchdog build, preserve the checkout and all three
saved result directories. Keep [the relay patch](../voice/README.md) beside
the services directory. Run these commands as builder on the same disposable
Linux restore from the services directory. No earlier command enables this
experiment.

```sh
flock -n /work/.sync.lock python3 voice.py
flock -n /work/.sync.lock python3 voice.py --build
```

The first command checks the stage 3 source, restored product features,
FaceUnlock, earlier reports, reviewed JAR and profile hashes, live watchdog
outputs, patch hash and applicability. The second repeats those checks before
changing PhoneWindowManager in place. The common builder verifies the patched
policy digest and watchdog files before and after compilation. The new DEX
must include the watchdog, click, voice, sender identity and keypad markers.
Keep the saved outputs in `/work/services-results/voice/` and the adjacent
`voice.json` for review. Preserve logs on failure. Never retry from a partially
modified checkout.

Run the local fixture tests from the repository root with JDK 17.

```sh
source tooling/env.sh
python3 -B -m unittest haretic.increments.services.test_services haretic.tests.test_button_increment haretic.tests.test_watchdog_increment haretic.tests.test_voice_increment -v
```

The compiler in these builder tests is a fake. The optional comparison produces
no images, changes no packaging allowlists and never contacts a device. Review
framework compatibility and preoptimization separately before image work.

## Optional fifth comparison for raw side presses

Continue in the same disposable stage 4 checkout with all four saved builds
and reports. Keep [the stage 5 patch](../voice/STAGE5.md) alongside the prior
voice patch. Run from the services directory as builder.

```sh
flock -n /work/.sync.lock python3 raw.py
flock -n /work/.sync.lock python3 raw.py --build
```

The first command verifies the stage 4 source, hardware declarations, FaceUnlock,
four JAR and profile pairs, their reports and live voice outputs, then checks
the pinned patch. The second repeats preflight and builds only after applying
the delta. The new services DEX must retain watchdog and sender identity markers,
include SIDE_KEY_V2, previousDown, continueUntil and confirm, and exclude both legacy delivery actions. Preserve
`/work/services-results/raw/`, `/work/services-results/raw.json` and the build's
`out/target/product/r1/system/framework/framework-res.apk` for the
[offline comparison](../dex/README.md#stage-5-raw-button-comparison).
On failure keep the logs and restore the verified predecessor before retrying.
These commands leave image allowlists and deployment untouched.
