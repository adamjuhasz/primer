# Choosing the R1 platform

**Decision on 2026-12-26.** Make the book the only child-facing surface, including after a failed page decode, a crash, boot, or wake. Keep the signed book format, offline validation, finite navigation and Mac review independent of the operating system. No firmware selected for installation.

The first engineering choice for an R1-specific product is a minimal system image with a single Home surface, bounded recovery and conservative power settings. Investigate a stock vendor stack first if the exact R1 revision supports it. This could preserve known-good display, charging and suspend support. Compare against a reduced Haretic build if it can preserve protected components. Either needs a tested recovery route. An APK is a possible implementation detail. The safety boundary must include the OS.

| Path | Evidence | Decision |
|---|---|---|
| Stock Rebirth program | [Rabbit](https://www.rabbit.tech/support/article/r1-rebirth) documents hold-to-talk on any screen. [Quick settings](https://www.rabbit.tech/support/article/rabbit-r1-settings) can be opened from the top edge. | Retain the working stock installation. No documented way found to guarantee book-only operation. |
| Vendor-backed Android with a dedicated system image | [AOSP GSI guidance](https://source.android.com/docs/core/tests/vts/gsi) describes a compatibility test platform. Actual Treble, vendor interfaces, rollback and verified boot support remain unknown. | Investigate compatibility before selecting any image. The standard AOSP emulator already exposes denial dialogs, so a reader alone is insufficient. |
| [Haretic](https://github.com/haretic) | R1-specific display, wheel, charging and sleep support reported upstream. The installer introduces its own loader. The reviewed [framework](https://github.com/haretic/android_frameworks_base/blob/deae936a3562542ec9cdba9b676e2d9b4d480539/services/core/java/com/android/server/wm/ActivityStartInterceptor.java#L469-L486) still redirects blocked launches to an interactive activity. | Best R1-specific reference to study. Do not install its general-purpose distribution. Audit remote and debug services, verified boot, emergency handling and power behavior. No loader replacement is authorized. |
| [Ubuntu Touch](https://devices.ubuntu-touch.io/device/r1/) | Working Halium 12 port with a stable 24.04 release, charging and endurance claims. [Installer prerequisites](https://github.com/ubports/installer-configs/blob/master/v2/devices/r1.yml) include stock rabbitOS v0.8 and an unlocked device. | A native shell would need to own the entire session. No verified compatibility with this unit, no safe downgrade established. |
| Dedicated Linux session | [Mir](https://canonical.com/mir) provides building blocks for a single-application display. The host preview proves that the engine can operate outside Android. | No verified independent R1 hardware stack, safe recovery or measured power advantage. A desktop window cannot establish lockdown. |

## What to prove next

1. Keep an adult-only setup boundary through at least one boot into the actual book Home. Verify a cold start, unlock availability, fallbacks, child-facing input and the display after a process death. A launcher resolution string alone missed a live Quickstep task.
2. Preserve the last complete page when the decoder dies. If the display owner dies, the system must provide a neutral fallback and relaunch with bounded retries. Never expose a shell, crash dialog, desktop or setup UI. Keep safe power-off and required emergency functions.
3. Test the wheel and button at the input source. Haretic's [wheel daemon](https://github.com/haretic/android_device_rabbit_r1/blob/7e62f5006a6c8f28a2ea5fb96ea5b70722fc7506/wheel/daemon/main.go#L6-L18) defaults to taskbar navigation. Its app mode emits Up/Down, arrows mode Left/Right. A full spin, press-and-turn, double press, long press and wake must be tested at the system level. Never repurpose the power key inside the reader.
4. Compare measured idle and active battery use on a recoverable unit. Vendor and community claims are insufficient. Only proceed after the [recovery gate](RECOVERY.md), explicit owner approval, authenticated maintenance and verified content review.

## Virtual comparison

`make virtual` runs a desktop TEST preview with the same Kotlin reducer, signed pack verifier and synthetic book. It is an ordinary closable window on the Mac. The decoder receives bounded verified JPEGs over local pipes and can return only a fixed-size frame. The window retains its last frame while the next is decoded. One failed worker is retried once per request. A further failure enters a neutral fallback. The host JVM is a fault-containment experiment, not an OS security sandbox. The preview uses an atomic local bookmark in `.local/virtual/position`, with no telemetry or history. Space simulates sleep by blanking the view. Closing the host window remains possible at all times.

`make test-host` runs worker death, tampering, invalid-vector and bookmark tests headlessly. For the actual graphical host window, run `source tooling/env.sh` and `android/gradlew -p android --offline :virtual:uiTest`. It sends events only to its own window and compares painted pixels. Android virtual devices separately exercise system behavior. Neither environment reproduces the R1's silicon, battery or boot chain.

## Virtual Linux milestone

The dedicated session now runs inside a [bootable Linux VM](MINIMAL_OS.md). The host owns a window and transports input and frames. The guest verifies the book, owns navigation, draws and handles renderer faults. This makes Linux a tested option for the child experience. The hardware platform decision remains open. In particular the virtual kernel has no established R1 support, and this result gives no evidence of a safe R1 recovery route.
