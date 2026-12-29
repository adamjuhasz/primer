# Using Primer on the R1

[Read together](KIDS.md) · [Guide for parents](PARENTS.md)

The test R1 runs stage 4 Haretic with the `voiceLab` reader. Primer opens at boot. **Adult supervision required.** Content is unreviewed, spending is uncapped in the app and the exit gesture has no PIN.

## Everyday controls

| What you want | What to do |
| --- | --- |
| Wake | Press the side button once. A wake press never counts as a story click. |
| Sleep | Leave the reader idle for 60 seconds. A short press while awake can buy another page. |
| Continue | Tap the picture or click the side button once while reading. A click waits 750 ms for another press. Both controls share a two-second cooldown. |
| Browse | Turn the wheel up for the previous picture or down for the next saved one. The wheel stops at the newest visible page. |
| Branch | Scroll back and tap the picture. Scrolling forward follows the newest branch. Older alternatives stay archived. |
| Double-click | Two quick clicks cancel the pending single click. |
| [Suggest a change](PUSH_TO_TALK.md) | Click once, press again within 350 ms and hold. Wait for **Listening**, say “More bears” and let go before eight seconds. |
| Start over | Triple-click while reading. New stories alternate between Moss the dinosaur and Maple the bear. Earlier stories stay archived. |
| **Power off** | **Hold the side button continuously for 10 seconds.** The system requests shutdown without a menu. Releasing early cancels it. Wait for generation and software updates to finish first. |

Keep each short click and gap within **350 ms**. After a triple, wait one second. A voice turn needs a settled picture and a fresh first click after waking. A hold on the second press starts listening after 450 ms. At eight seconds the reader discards the suggestion. The ten-second shutdown timer still runs.

## Leave the book, adjust brightness and return

Primer sets the screen to **100% brightness** the first time the enrolled reader opens after each boot. A manual change lasts through sleep and reopening the book until the next restart. The early boot screens use the system's brightness. Android can still dim the panel for power or temperature limits. No camera metering runs.

1. Swipe from near the left edge across at least three quarters of the picture. Lift near the right edge. A slight diagonal is fine.
2. Within **eight seconds**, drag the cream arrow on [slide to unlock](evidence/primer-slide-to-unlock.png) all the way right and release. Tap outside the slider, turn the wheel or wait to cancel.
3. From Haretic’s launcher, adjust brightness manually in Android. The [light-meter tests](../bench/power/COVERED_LIGHT.md) use a separate diagnostic system and app.
4. Open the app drawer and tap the **Primer fox** to return to the locked book.

## What the reader is doing

- **Swirl** — A prepared page normally takes two seconds. A new drawing can take longer. The Firefly sound fades as the picture arrives.
- **Narration** — Each story keeps one voice across branches, chosen from Sarah, George and Lily. The wheel replays saved clips at media volume.
- **One page ahead** — Primer prepares one continuation after showing a new picture. A fresh branch or reset can incur charges for both that picture and the next draft. Browsing, waking and reopening do not buy pages. Sent requests can finish after you leave.
- **Paused** — A page turn or launcher exit failed. Check connectivity for a failed turn. Avoid repeated taps if a charge is uncertain. See [story behavior and charge records](R1_BOOK.md).

## What was verified

All [four Haretic stages](../haretic/increments/README.md) booted on one R1. Stage 2 added the [button relay and shutdown timer](../haretic/increments/button/README.md). Stage 3 added the watchdog and Android artwork. Stage 4 added the [held second press](../haretic/increments/voice/README.md). The [recorded restart](BOOT_REVIEW.md) still shows the original rabbit/R1 splash and a cropped fox before the book. Stock Haretic alone lacks the relay. The [earlier monolithic build 012447](INSTALL_VALIDATION.md) failed before Android started and remains quarantined. The offline emulator demo has a finite book and different controls.

The [test ledger](STATUS.md) records repeat boot into the locked book, healthy watchdog replies, wheel-key navigation and launcher exit and return using Android input on the R1. The button timing is covered by [host policy tests](../haretic/tests/test_button_increment.py) and [reader tests](../android/core/src/test/kotlin/primer/SideClicksTest.kt). Physical wheel detents, wake clicks, single and multiple clicks, and ten-second shutdown still need hands-on confirmation on this build. Injected power events deliberately bypass the relay. See the [hardware handoff](HARDWARE_SESSION.md) for remaining checks.
