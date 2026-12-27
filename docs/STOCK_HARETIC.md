# Can Primer use a released Haretic image?

Keep the released system as the first compatibility baseline. Test it privately after confirming a recovery path. The smaller change is an adult-enrolled, signed Primer HOME app plus configuration. Preserve the working kernel, audio, Bluetooth, Wi-Fi, camera and input stack. The offline stockLab reader has no network, microphone or camera permissions. The supervised connectedLab build adds INTERNET for the adult editor. Firmware and reader would then have independent update cycles.

## What the release contains

Inspected the matching non-root, Google-free [20261222-1654 nightly](https://github.com/haretic/release/releases/tag/haretic-20261222-1654-nightly), R1 bvN, SHA-256 `4b45e42a83d2e534eff1d27bb004bf392ef88c1e56768c0f7f6189c57e86b545`. The checksum identifies the engineering input. It provides no evidence of an independent security review or compatibility with the particular R1 in hand.

- Read-only host inspection of the extracted partitions found Android 17 / SDK 37, userdebug with release keys, ro.debuggable=0, ro.secure=1 and ro.adb.secure=1. The image includes ManagedProvisioning, LineageSetupWizard, Launcher3QuickStep, R1Wheel, Updater and Settings. The vendor feature XML declares device administration. Check effective features and the enrollment route at runtime. The presence of an ADB module says nothing about authorization.
- The shipped R1Wheel resources contain **Taskbar and Wheel → Use the wheel UI**. DEX inspection of R1Wheel, SystemUI and services.jar found references to `wheel_ui` in WheelFragment, WheelTaskbar, WheelSideButtonPolicy and PhoneWindowManager. The source references below explain those paths. No Haretic partition was booted in these tests.

## Proposed supervised setup

**Update after real-device testing.** The [R1 hardware session](HARDWARE_SESSION.md) supersedes the original power-menu proposal below. The supervised stockLab owner blocks global actions in lock task, keeping the OS long-press handler registered to preserve button wake. stockFault and connectedLab share this policy. Adult maintenance currently requires the authorized Mac.

1. **Turn off Use the wheel UI** under System → Taskbar and Wheel during adult setup. The [setting](https://github.com/haretic/android_device_rabbit_r1/blob/7e62f5006a6c8f28a2ea5fb96ea5b70722fc7506/wheel/app/res/values/strings.xml#L4-L7) corresponds to the Lineage secure setting `wheel_ui=0` for that user. The namespace is distinct from Android's ordinary secure settings. [SystemUI checks the switch before showing the taskbar](https://github.com/haretic/android_frameworks_base/blob/deae936a3562542ec9cdba9b676e2d9b4d480539/packages/SystemUI/src/com/android/systemui/wheel/WheelTaskbar.java#L648-L687). [Side-button handling](https://github.com/haretic/android_frameworks_base/blob/deae936a3562542ec9cdba9b676e2d9b4d480539/services/core/java/com/android/server/policy/WheelSideButtonPolicy.java#L13-L21) reads it too. [The disabled path selects app mode](https://github.com/haretic/android_frameworks_base/blob/deae936a3562542ec9cdba9b676e2d9b4d480539/packages/SystemUI/src/com/android/systemui/wheel/WheelTaskbar.java#L778-L790), which the [wheel daemon](https://github.com/haretic/android_device_rabbit_r1/blob/7e62f5006a6c8f28a2ea5fb96ea5b70722fc7506/wheel/daemon/main.go#L9-L20) maps to D-pad Up/Down. Primer already handles both. Merely choosing an app-specific mode leaves the double-press taskbar path available.
2. **Retain sleep and power-off.** Review the [power menu preferences](https://github.com/haretic/android_packages_apps_LineageParts/blob/f9d205e092debff7def3924bd34162a21e12e5b8/src/org/lineageos/lineageparts/input/PowerMenuActions.java) and leave advanced restart off. [Lineage stores the selection per user](https://github.com/haretic/android_lineage-sdk/blob/07566669aa7823b182a3f0a260ef45f21de2bda5/lineage/lib/main/java/org/lineageos/platform/internal/LineageGlobalActionsService.java#L84-L119). Settings expose a subset of actions. [SystemUI can require an emergency action independently](https://github.com/haretic/android_frameworks_base/blob/deae936a3562542ec9cdba9b676e2d9b4d480539/packages/SystemUI/src/com/android/systemui/globalactions/GlobalActionsDialogLite.java#L799-L804). Preserve safety functions. Verify the actual menu and long presses, including during wake and charging.
3. **Enroll the reader as device owner.** No supported drop-in configuration file granting that authority was found. Verify a clean supervised enrollment route first. The current app lacks the modern QR enrollment activities. The test-only APK and test content cannot be shipped. The signed candidate needs a verified book and a tested adult recovery path. Make it the [persistent HOME activity](https://developer.android.com/work/dpc/dedicated-devices/cookbook), allowlist only Primer and check [dedicated lock task](https://developer.android.com/work/dpc/dedicated-devices/lock-task-mode) is LOCKED. Keep global actions for shutdown, block unapproved in-task launches and retain the existing safe-boot, overlay, user and installation restrictions. A launcher choice alone gives no such enforcement.

## What needs more than settings

Android's [device policy API](https://developer.android.com/reference/android/app/admin/DevicePolicyManager) exposes no book heartbeat. Disabling the status bar there also has no effect while in lock task. A boot watchdog cannot tell whether the book still processes input when Android is healthy.

The test-only stockLab variant puts a small HomeActivity below the book in a single locked task. It waits for user storage to unlock. The private BookActivity runs in a separate reader process. Only HomeActivity handles HOME intents. A reader crash should uncover Primer's own HOME, which attempts to launch the reader again. This avoids making the crashing process the launcher. The system must actually restore that task for recovery to work.

A private [bound service](https://developer.android.com/develop/background-work/services/bound-services) in the HOME process receives one pulse every two seconds from the focused reader's main looper. It unbinds on focus loss or pause. After twelve seconds without a pulse, it contacts the current session's Binder endpoint. The reader checks session freshness, uptime, owner, lock and screen state on its Binder thread before terminating only its own process. The HOME launch budget permits three starts within a fixed minute per boot, including the initial start. Further attempts wait on a locked icon until the next window and then retry. The prototype does not reboot the R1.

If the Binder pool itself is frozen for a further four seconds without a new pulse, HOME verifies the current token, owner, screen state and foreground task and terminates only the same-UID private reader. A stuck decoder with a responsive looper, failure before binding or the loss of both processes can evade it. Android may also interrupt normal task restoration. No whole-device or firmware watchdog guarantee follows from a successful heartbeat test.

Require a successful fault, gesture and power test on the exact system before accepting this option. If the stock platform cannot recover the reader or reliably suppress unwanted surfaces, use the system-level supervisor and UI changes in the parallel build. Do not allowlist a second launcher to suppress a denial dialog.

## R1 input scope

Quickstep is the launcher that supplies Android's home screen and recent apps. The nightly has it installed as `com.android.launcher3`. Its presence alone does not mean a child can open it. Leave it installed on the stock baseline.

Only count actions a person can take on the handheld. Use touch, wheel turns, the side button and ordinary startup, sleep and wake. Count an interactive launcher, notification panel, settings screen or another app as a containment failure. A brief status strip is acceptable when it disappears by itself and reading remains locked. The emulator accepts the exact reviewed 28-pixel strip only on known top swipes, checks the foreground and lock, and requires the original image to return without help. Keep extra keyboard keys, shell-only activity launches and forced process faults out of the human input matrix. A spontaneous crash or freeze still needs automatic recovery.

Run the following on the marked disposable API 37 control with the lab APK and local Android 37.0 ARM64 default image. Omit PROVISION on subsequent runs.

```sh
make emulator SERIAL=emulator-5598 HEADLESS=yes
make test-home SERIAL=emulator-5598 HEADLESS=yes PROVISION=yes
make test-home-escape SERIAL=emulator-5598 HEADLESS=yes
make stop SERIAL=emulator-5598
```

AOSP can exercise the app's reaction to the up/down events that the wheel daemon emits and ordinary power button presses. Haretic-specific side-button double press, hold, wake timing, button plus wheel, wheel acceleration, power menu, input while charging and changes after updates require validation on Haretic. Do not extrapolate them from a generic Android emulator.

## Measured AOSP control result

| R1 action | Observation in Android 17 emulator |
| --- | --- |
| Cold start, wheel up/down equivalents, page tap, side key sleep and wake | Returned to the expected page under locked HOME |
| Left and right edges, bottom, slow bottom, both lower corners | Six gestures, no changed pixels at sample |
| Top center, upper corners, two downward pulls | Four gestures, [top 28 pixels changed](evidence/primer-r1-api37-shade.png) and then returned to baseline without help |

No sampled gesture reached a different app. The last row meets the revised status-bar requirement. This is a control on generic Android 17. The actual R1 power menu and wheel UI remain unverified.


## Reproduce the watchdog comparison

Use a separate marked emulator with no other Android devices visible. The app is test-only and includes the fixture. The system image is the generic Android 17 control. Omit PROVISION once enrolled.

```sh
make build-stock-lab
make emulator SERIAL=emulator-5602 HEADLESS=yes
make test-home SERIAL=emulator-5602 HEADLESS=yes PROVISION=yes
make test-home-escape SERIAL=emulator-5602 HEADLESS=yes
make stop SERIAL=emulator-5602
```

The control checks two processes, counter advancement, a power-button sleep longer than the timeout and a wake to the same page. The escape checks use touchscreen gestures. The separate supervised [hardware tests](HARDWARE_SESSION.md) cover real reader crashes, UI stalls and whole-process freezes. See [the R1 book](R1_BOOK.md) for the single connected app.

The 2026-12-27 UTC stockLab run passed three post-enrollment cold boots, foreground heartbeat progression, sleep and wake to the same page, and the eleven touch probes including a tap on the exposed strip. No observed gesture reached an interactive system surface on this AOSP control. See [the ledger](STATUS.md) for the build hash, startup fix and outstanding checks.
