# Optional stage 5 side button

Apply [side-key.patch](side-key.patch) inside `frameworks/base` after the
[stage 4 patch](README.md). The resulting PhoneWindowManager requires a
reader that understands raw presses. Existing stage 4 services, archive pins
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

The foreground, registered-only broadcast `org.primer.book.SIDE_KEY` is
package scoped to `org.primer.book`. Require shared sender identity
[`getSentFromUid()`](https://developer.android.com/reference/android/content/BroadcastReceiver#getSentFromUid())
equal to the system UID. Recheck focus, lock, activity and page session.
Never accept an out-of-order or stale hold as a new press.

| String phase | Long down | Long at |
| --- | --- | --- |
| down | Physical down time | Same as down |
| held | Original down time | Current uptime at the physical state check |
| up | Original down time | Physical release time |
| cancel | Affected press down time | Invalidation time |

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
check. A platform build and supervised physical tests remain necessary.
Confirm scan state and sender identity on this build, wake-only press, no
competing power UI, continued speech beyond ten seconds, immediate release,
cancel on interruption, normal touch and side press afterward, and a separate
lone shutdown hold. Verify actual hardware hold limits before relying on
extended speech. No host test can establish those limits.
