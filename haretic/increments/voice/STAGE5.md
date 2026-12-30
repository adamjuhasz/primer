# Optional stage 5 side button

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

## Historical 1700 evidence from 2026-12-29

The Linux builder reproduced the stage 4 services JAR, profile and ART boot classpath. The new stage changed 137 DEX records within PhoneWindowManager and nested classes. No JAR resource changes or framework resource ID, name or visibility changes were found. The [comparison](../dex/README.md) required an exact generated-class rename check for the focus hook. The focus callback's bridge and body were unchanged. The sleep hook also matched.

Inspection accounted for the removed shutdown Runnable, the old PrimerSide class, anonymous class and lambda numbering, the constructor, state invalidation and the new PrimerPress implementation. In the input hook, the new early return replaces the two prior side-button calls. Other invocation targets matched. The new policy checks physical scan state again both for held messages and shutdown. Rebuilding the system filesystem replaced two files, omitted 59 stale precompiled artifacts and compared the remaining contents and metadata against the reference.

| Item | SHA-256 |
| --- | --- |
| side-key.patch | `a81d313c2776b4af9845ccb6645791efde46ae0059d0efca8afdc254f3b460f2` |
| Stage 4 services.jar | `192f315d5d3a2de8a8f42fff9726f53229bdb8ed5905b41b5a291c0d707fb3dd` |
| Stage 5 services.jar | `93f2d7a507a08929c2129067ff07fb4d4a0d2a20d78d48b53dd1d48a87ec42a3` |
| Stage 5 services.jar.prof | `ca34e26037fdc1d9447346ab69a5eee5ca9ec9634ab8b305c0ffd01cbf0e23c7` |
| Stage 5 system EROFS | `9b629780c2bde2265b9897ff81ca505279171f8d571f559eaef539b590d47456` |
| Stage 5 super.img | `bee9a7ce86716355355eab8fbffcf33aa5803647ed265c284ff07e99a54c74f6` |
| Stage 5 vbmeta.img | `4641ae8863d4f0886fcf615dfd7d87842b35e93cca697e7ac32ad9daab8cd0dc` |
| Stage 5 boot metadata digest | `edce45a85211a5421fdd4a5162c8cca48a5c1c65a4578a4c45d8701c2f840b81` |

The host routing tests include an 11.4-second held second press followed by a single click. The [shared trace](../../../android/app/src/testConnectedLab/resources/side-button.events) also drives the reader tests. A separate 61-second hold exercises repeated physical checks in the policy harness. A stalled handler can deliver a cancellation after the reader has confirmed a single. Test that risk under real load. Also verify that reading for over a minute with only side clicks refreshes the display timeout, that the correct internal key device owns each press, and that SystemUI stays out of the way when starting and finishing a hold. An injected POWER event bypasses the relay.

## Historical 1700 installer package

The stock packer produced `haretic-20261229-1700-primerkey-r1_bvN.tar.xz` (1,465,522,188 bytes), SHA-256 `fcf794205053dfc3a69635f921236983df87f6a719f700912b96d44b1e61e6f0`. Follow the [independent verification commands](../README.md#stage-5-supervised-raw-button-trial) using that archive digest and the system digest above. The Mac independently unpacked the result and verified all logical payloads and boot metadata. Both update and clean simulations matched the stock order and byte counts. The Haretic installer writes both LK copies with the original binaries. This is a development-key build for supervised testing. See [the return package](RETURN.md) for host rehearsal results. No physical update was attempted.
