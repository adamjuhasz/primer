# Stage 5 linked side button

Apply [side-key.patch](side-key.patch) inside `frameworks/base` after the
[stage 4 patch](README.md). The resulting PhoneWindowManager requires a
reader that understands raw presses. See the [Android-style button listener](../../../docs/BUTTON_GESTURES.md) for app bindings. Existing stage 4 services, archive pins
and deployment scripts stay unchanged. Use the [stage 5 services comparison](../services/README.md#optional-fifth-comparison-for-raw-side-presses)
to apply the patch and build on a disposable checkout. It does not install
a system update.

## Routing and shutdown

After the boot guard, PhoneWindowManager accepts physical, non-injected
POWER scan 116 from the two internal R1 input devices used in stage 4.
A press that starts asleep uses Android's wake path once. Its release stays
consumed even after the screen becomes interactive. An awake press starting
in the focused, fully visible and unlocked reader bypasses Android's later
power gesture, status bar and shortcut handling. The route stays fixed for
the matching release. Other awake windows retain the existing system path.
[InputManagerService](https://github.com/haretic/android_frameworks_base/blob/deae936a3562542ec9cdba9b676e2d9b4d480539/services/core/java/com/android/server/input/InputManagerService.java#L2850-L2864)
still checks [multi-key combinations](https://github.com/haretic/android_frameworks_base/blob/deae936a3562542ec9cdba9b676e2d9b4d480539/services/core/java/com/android/server/input/KeyGestureController.java#L594-L605)
before policy sees the button. This patch leaves such combinations alone.

The input thread uses the focused window and display state to decide which
keys to consume. The policy handler checks dedicated lock task before
delivery, keeping lock-task service calls off the input thread. Consequently
a press during a transition into or out of lock task with Primer still focused
can be consumed without being delivered. Screen pinning cannot receive keys.

A lone physical hold arms orderly shutdown at ten seconds of Android uptime,
including while waking or outside the reader. A new reader press starting
1–350 ms after a completed reader press lasting at most 350 ms in the same
focus session on the same device and generation is a continuation. It never
arms shutdown, even if the app stalls or focus subsequently changes.
Release the button and wait over 350 ms before starting a fresh shutdown
hold. No Android speech timer, recognition or microphone access runs in
the policy. PMIC behavior and any hardware reset limit remain unchanged.

## Receiver contract

The foreground, registered-only broadcast `org.primer.book.SIDE_KEY_V2` is
package scoped to `org.primer.book`. Require shared sender identity
[`getSentFromUid()`](https://developer.android.com/reference/android/content/BroadcastReceiver#getSentFromUid())
equal to the system UID. Recheck focus, lock, activity and page session.
Never accept an out-of-order or stale hold as a new press.

| String phase | Long down | Long at |
| --- | --- | --- |
| down | Physical down time | Same as down |
| held | Original down time | Current uptime at the physical state check |
| up | Original down time | Physical release time |
| confirm | Last short press down time | Confirmation time |
| cancel | Affected press down time | Invalidation time |

The 1750 protocol requires two more Long fields on every event.

- `previousDown` is the immediate predecessor's down time, or −1 on a fresh press. Its value stays constant through hold, release and confirmation. The input thread uses this exact value to decide whether shutdown is armed.
- `continueUntil` is the latest valid next down time on a short release, or −1 on every other event. The reader checks the link against its pending release in the current visit. It never infers a link from the gap.

A single atomic pending press prevents confirmation racing a new down.
The policy handler checks the physical key 50 ms after the continuation
window closes. It can confirm only when the key is up and the session
remains eligible. If the key is down or unavailable, allow an in-flight
edge to claim the link and otherwise discard it 300 ms after the window.
The reader's expiry timer can only cancel.

All values use uptime milliseconds. Repeats do not deliver additional downs.
The policy discards edges delayed by over 250 ms. Cancellation can revoke
a pending sequence between presses. The first held sample is scheduled
450 ms after every eligible down, including a lone hold. Later samples run
1,000 ms after each actual sample. A delayed check carries the current uptime.
The reader must wait for an authenticated held sample before starting capture
on a second press. A timer in the reader cannot establish that a key remains
down. Each held message renews a short app lease. A missing lease must end capture without submission. Only a valid up
can finish capture. No held messages run after release or cancellation.
The policy checks [Haretic InputManagerService](https://github.com/haretic/android_frameworks_base/blob/deae936a3562542ec9cdba9b676e2d9b4d480539/services/core/java/com/android/server/input/InputManagerService.java#L763-L774)
for a down scan code before each held message and again at shutdown.
Unknown state or a missing local input service fails closed. Preserve
[Android's microphone indicator](https://source.android.com/docs/core/permissions/privacy-indicators)
and the reader's rejection of obscured touches.

## Checks

Run from the repository root with JDK 17.

```sh
source tooling/env.sh
python3 -m unittest haretic.tests.test_button_increment haretic.tests.test_voice_increment haretic.tests.test_raw_button -v
```

The host harness applies the patches to a pinned cached source and compiles
the changed methods with test doubles. Missing source skips that application
check. Supervised physical tests remain necessary.
Confirm scan state and sender identity on this build, wake-only press, no
competing power UI, continued speech beyond ten seconds, immediate release,
cancel on interruption, normal touch and side press afterward, and a separate
lone shutdown hold. Verify actual hardware hold limits before relying on
extended speech. No host test can establish those limits.

## 1750 build and verification on 2026-12-29

**HOST PASS.** The [physical update on 2026-12-30](../../../docs/HARDWARE_SESSION.md#stage-5-linked-side-button-update) passed boot, active roots, matching reader, lock, speech readiness and V2 receiver registration. Physical gesture routing and hold duration still need hands-on checks. The five Linux builds completed with nsjail enabled. The stage 4 JAR and profile matched the saved predecessor byte for byte. Both stages reported the same ART boot classpath checksums. All 186 changed DEX records were within PhoneWindowManager and its nested classes. JAR resources and framework resource IDs, names and visibility matched.

The original comparison stopped at a renamed focus callback. The [expanded inspection](../dex/README.md#stage-5-raw-button-comparison) verified the entire path from the focus hook through the generated class, R8 bridge and Java lambda to the same wheel method. The sleep hook was unchanged. After accounting for compiler numbering, the substantive changes were the Primer fields, initialization, press routing, event handling and cancellation. The input method replaces the previous relay and power tracking calls with one handler and an early return. The remaining invocation targets matched. Disassembly comparisons cannot establish timing or button behavior on an R1.

The system filesystem replaced services.jar and its profile and omitted 59 stale precompiled files. Its metadata comparison covered 3,427 entries. The [stock package procedure](../README.md#stage-5-supervised-raw-button-trial) produced `haretic-20261229-1750-primerlink-r1_bvN.tar.xz` (1,465,527,816 bytes). The independent extraction verified the boot metadata, logical payloads, original boot, LK, logo and DTBO and both simulated installation modes. The installer still writes both LK copies in update mode. See [the forward return rehearsal](RETURN.md#file-backed-update-rehearsal). This development-key package and the matching voiceLab reader are separate artifacts. Keep test suggestions under eight seconds until physical long holds are verified.

| Item | SHA-256 |
| --- | --- |
| side-key.patch | `f8f8b68c4f4d177659271801a18bd8690045a926d904101dad0560785b91d4e9` |
| Stage 4 services.jar | `192f315d5d3a2de8a8f42fff9726f53229bdb8ed5905b41b5a291c0d707fb3dd` |
| Stage 5 services.jar | `4b85df911cfb878b5c74ecd0667ab4618628c476b9b8167b987afa5ed39c6158` |
| Stage 5 services.jar.prof | `53ec155834c64a0e4ea8dffb0d7031ce5d71e2a0393691da6c329cf273fc7cf2` |
| Stage 5 system EROFS | `b35cdaf15e76cd0464ce563c4c16b38fbd4818ad6e8d076c9655b4cd60553abf` |
| Stage 5 super.img | `8bde30fad6c90987d479fabc65dc9f84d8c4caa93f61b32381c1501107108410` |
| Stage 5 vbmeta.img | `9ba39e40869c9a82faadf1b667da7a8d113f91beaa74c3aedc8859d0dba571e3` |
| Stage 5 boot metadata digest | `577a6dcd690b2b063a3df09bdc978b3d3ec2bffa1bd55d6d805dfadb3314db72` |
| Stage 5 archive | `8a6efce0ff1ab35bfbcd4db47ba2d3a5a1eda276d603ea44b5462ed25f053940` |
