# Using Primer on the R1

[Read together](KIDS.md) · [Guide for parents](PARENTS.md)

These controls describe the [stage 5 system](../haretic/increments/voice/STAGE5.md) and the supervised voice reader `3195f58c`. The R1 booted into the locked reader. Physical gestures still need testing. **Adult supervision required.** Content is unreviewed, spending is uncapped in the app and the exit gesture has no PIN.

## Controls

| What you want | What to do |
| --- | --- |
| Wake | Press the side button once. A wake press never counts as a story click. |
| Sleep | Leave the reader idle for 60 seconds. A short press while awake can buy another page. |
| Continue | Tap the picture or click the side button once while reading. Android normally confirms a single click about 400 ms after release. Both controls share a two-second cooldown. |
| Browse | Turn the wheel up for the previous picture or down for the next saved one. The wheel stops at the newest visible page. |
| Branch | Scroll back and tap the picture. Scrolling forward follows the newest branch. Older alternatives stay archived. |
| Double-click | Two quick clicks cancel the pending single click. |
| [Suggest a change](PUSH_TO_TALK.md) | Click once, press again within 350 ms and hold. Wait for **Listening**, say “More bears” and release before eight seconds. |
| Start over | Triple-click while reading. New stories cycle through Maple the bear, Moss the dinosaur and Pip the bunny. Earlier stories stay archived. |
| **Power off** | Release the button, wait a second, then **hold it continuously for 10 seconds.** The system requests shutdown without a menu. Releasing early cancels it. Wait for generation and software updates to finish first. |

Keep each short click and gap within **350 ms**. After a triple, wait one second. A voice turn needs a settled picture and a fresh first click after waking. The second press can start listening after 450 ms. Stage 5 checks that the second press stays down. A lone hold can request shutdown.

## Reading together

- **Listen and watch.** After a new opening or a turn by tap, click or voice, the storyteller can keep reading. When a clip finishes, the next prepared picture appears automatically. The bottom-right corner lifts, the picture shows through the back, and the page tears across the top and flies away. Turning back with the wheel reverses the motion.
- **Want to stay here?** Turn the wheel once in either direction while the storyteller is reading automatically. The voice finishes this page and the picture stays. Once it is quiet, tap or click once to continue, turn the wheel to browse, or suggest a change in the voice reader. A wheel visit reads just that picture. Tap or click to restart automatic reading.
- Taps, side clicks, resets and voice gestures during narration are ignored. An early tap can sound a soft cue. Try again afterward. Missing clips, errors and timeouts stop automatic advance and release the controls. The launcher exit remains available.
- Triple-click to ask the writer for a fresh opening. The characters cycle through Maple the bear, Moss the dinosaur and Pip the bunny. The writer chooses a new setting and action each time.
- A fresh opening or branch can order [**eight pages at once**](R1_BOOK.md#preparing-eight-pages-at-a-time). Primer draws two sheets of four pictures each. Showing the first page can trigger another eight, then page nine can trigger eight more. Automatic turns can spend money without another tap. They use prepared pages or wait for a refill already underway. If no page arrives, check the receipts before retrying. The wheel only visits revealed pages.
- For a new drawing, the squares swirl back into the old picture before the page tears away.
- Release after speaking and wait. A tap during the hold cancels listening. One or more taps after release during **Thinking** count once. A usable idea wins. If recognition fails on that same page, a tap can buy an ordinary continuation.
## Leave the book, adjust brightness and return

Primer sets the screen to **100% brightness** the first time the enrolled reader opens after each boot. A manual change lasts through sleep and reopening the book until the next restart. The early boot screens use the system's brightness. Android can still dim the panel for power or temperature limits. No camera metering runs.

1. Swipe from near the left edge across at least three quarters of the picture. Lift near the right edge. A slight diagonal is fine.
2. Within **eight seconds**, drag the cream arrow on [slide to unlock](evidence/primer-slide-to-unlock.png) all the way right and release. Tap outside the slider, turn the wheel or wait to cancel.
3. From Haretic’s launcher, adjust brightness manually in Android. The [light-meter tests](../bench/power/COVERED_LIGHT.md) use a separate diagnostic system and app.
4. Open the app drawer and tap the **Primer fox** to return to the locked book.

## Narration and charges

Each story keeps one voice across branches, chosen from Sarah, George and Lily. The wheel replays saved clips at media volume. Waking or reopening alone does not start automatic reading. Sent requests can finish after you leave. See [story behavior and charge records](R1_BOOK.md).

## Earlier checks and remaining tests

All [five Haretic stages](../haretic/increments/README.md) booted on one R1. Stage 2 added the [button relay and shutdown timer](../haretic/increments/button/README.md). Stage 3 added the watchdog and Android artwork. Stage 4 added the [held second press](../haretic/increments/voice/README.md). Stage 5 added [linked presses](BUTTON_GESTURES.md). The earlier [recorded restart](BOOT_REVIEW.md) still shows the original rabbit/R1 splash and a cropped fox before the book. Stock Haretic alone lacks the relay. The [earlier monolithic build 012447](INSTALL_VALIDATION.md) failed before Android started and remains quarantined. The offline emulator demo has a finite book and different controls.

For earlier builds, the [test ledger](STATUS.md) records repeat boot into the locked book, healthy watchdog replies, wheel-key navigation and launcher exit and return using Android input on the R1. Stage 5 timing is covered by [host policy tests](../haretic/tests/test_raw_button.py) and [reader tests](../android/core/src/test/kotlin/primer/ButtonGestureDetectorTest.kt). Physical wheel detents, wake clicks, single and multiple clicks, and ten-second shutdown still need hands-on confirmation on this build. Injected power events deliberately bypass the relay. See the [hardware handoff](HARDWARE_SESSION.md) for remaining checks.
