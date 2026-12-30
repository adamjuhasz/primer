# Using Primer on the R1

[Read together](KIDS.md) · [Guide for parents](PARENTS.md)

These controls describe the [stage 5 system](../haretic/increments/voice/STAGE5.md) and the supervised voice reader `5e50a670`. The [R1 booted into the locked reader](HARDWARE_SESSION.md) with the speech model ready. Physical gestures still need testing. **Adult supervision required.** Content is unreviewed, spending is uncapped in the app and the exit gesture has no PIN.

## Controls

| What you want | What to do |
| --- | --- |
| Wake | Press the side button once. A wake press never counts as a story click. |
| Sleep | Pause automatic reading first, then leave the reader idle for 60 seconds. A short press while awake can buy another page. |
| Continue | Tap the picture or click the side button once while reading. Android normally confirms a single click about 400 ms after release. Manual turns share a two-second cooldown. |
| Browse | Turn the wheel up for the previous picture or down for the next saved one. The wheel stops at the newest visible page. |
| Branch | Scroll back and tap the picture. Scrolling forward follows the newest branch. Older alternatives stay archived. |
| Double-click | Two quick clicks cancel the pending single click. |
| [Suggest a change](PUSH_TO_TALK.md) | Click once, press again within 350 ms and hold. Wait for **Listening**, say “More bears” and release before eight seconds. |
| Start over | Triple-click while reading. New stories cycle through Maple the bear, Moss the dinosaur and Pip the bunny. Earlier stories stay archived. |
| **Power off** | Release the button, wait a second, then **hold it continuously for 10 seconds.** The system requests shutdown without a menu. Releasing early cancels it. Wait for generation and software updates to finish first. |

Keep each short click and gap within **350 ms**. After a triple, wait one second. A voice turn needs a settled picture and a fresh first click after waking. The second press can start listening after 450 ms. Stage 5 checks that the second press stays down.

## PrimerLink V3 controls

The table above applies to the installed V2 pair. With **both V3 firmware and the updated voiceLab reader**, use these gestures in the awake, focused, locked book. Updating the APK alone leaves the V2 gestures in place.

- **Speak** by holding the first press for at least 450 ms. Wait for **Listening**, speak and release.
- **Power off** by clicking once, pressing again within 350 ms and holding that second press for ten seconds. Android handles shutdown even if the reader stalls. Outside Primer, use the original long power hold.

Wake, single click and triple-click work as before.

## Reading together

- **Listen and watch.** After a new opening or a turn by tap, click or voice, the storyteller can keep reading. Within a set, the next prepared picture appears after the clip finishes. The bottom-right corner lifts, the picture shows through the back, and the page tears across the top and flies away. Turning back with the wheel reverses the motion.
- **Keep going.** When the final clip in the current eight-page set finishes naturally, the reader waits even if another set is ready. Tap anywhere on the full-screen button or click once to continue. Showing the next page can start another paid set.
- **Want to stay here?** Turn the wheel once in either direction while the storyteller is reading automatically. The voice finishes this page and the picture stays. Once it is quiet, tap or click once to continue, turn the wheel to browse, or suggest a change in the voice reader. A wheel visit reads just that picture. Tap or click to restart automatic reading.
- Taps, side clicks, resets and voice gestures during narration are ignored. An early tap can sound a soft cue. Try again afterward. Missing clips, errors and timeouts stop automatic advance and release the controls. The launcher exit remains available.
- A fresh opening or branch can order [**eight pages at once**](R1_BOOK.md#preparing-eight-pages-at-a-time). Primer draws two sheets of four pictures each. Showing the first page can trigger another eight, then page nine can trigger eight more. Automatic turns within a set use prepared pages or wait for a refill already underway. If no page arrives, check the receipts before retrying. The wheel only visits revealed pages.
- For a new drawing, the squares can swirl back into the old picture before the page tears away.
- Release after speaking and wait. A tap during the hold cancels listening. One or more taps after release during **Thinking** count once. A usable idea wins. If recognition fails on that same page, a tap can buy an ordinary continuation.

## Leave the book, adjust brightness and return

Primer sets the screen to **100% brightness** the first time the enrolled reader opens after each boot. A manual change lasts through sleep and reopening the book until the next restart. The early boot screens use the system's brightness. Android can still dim the panel for power or temperature limits. No camera metering runs.

1. Swipe from near the left edge across at least three quarters of the picture. Lift near the right edge. A slight diagonal is fine.
2. Within **eight seconds**, drag the cream arrow on [slide to unlock](evidence/primer-slide-to-unlock.png) all the way right and release. Tap outside the slider, turn the wheel or wait to cancel.
3. From Haretic’s launcher, adjust brightness manually in Android. The [light-meter tests](../bench/power/COVERED_LIGHT.md) use a separate diagnostic system and app.
4. Open the app drawer and tap the **Primer fox** to return to the locked book.

## Narration and charges

Each story keeps one voice across branches, chosen from Sarah, George and Lily. The wheel replays saved clips at media volume. Waking or reopening alone does not start automatic reading. Sent requests can finish after you leave. See [story behavior and charge records](R1_BOOK.md).

## Remaining checks

The R1 passed locked reader, watchdog, registered button receiver and [two-swipe launcher return checks](HARDWARE_SESSION.md#reader-checks-on-the-r1) with injected inputs. Physical wheel detents, wake clicks, linked presses, speech, the end-of-set button and ten-second shutdown still need hands-on confirmation. Injected power events bypass the relay. See the [host replay tests](BUTTON_GESTURES.md#replay-checks) and [hardware record](HARDWARE_SESSION.md).
