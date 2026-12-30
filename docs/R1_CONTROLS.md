# Using Primer on the R1

[Read together](KIDS.md) · [Guide for parents](PARENTS.md)

These instructions use **the default controls on PrimerLink V4 or V3** with the matching voiceLab reader. Check the [hardware handoff](HARDWARE_SESSION.md) for the installed pair. Use `show` to verify the [V4 policy](../tooling/device/GESTURE_POLICY.md) or [V3 layout](../tooling/device/BUTTON_LAYOUT.md). **Adult supervision required.** Content is unreviewed, spending is uncapped in the app and the exit gesture has no PIN.

## Controls

| What you want | What to do |
| --- | --- |
| Wake | Click briefly and release. The wake press never counts as a story click. |
| Sleep | Pause automatic reading first, then leave the reader idle for 60 seconds. A single click while awake can buy another page. |
| Continue | Tap the picture or click the side button once while reading. Android normally confirms a single click about 400 ms after release. Manual turns share a two-second cooldown. |
| Browse | Turn the wheel up for the previous picture or down for the next saved one. The wheel stops at the newest visible page. |
| Branch | Scroll back and tap the picture. Scrolling forward follows the newest branch. Older alternatives stay archived. |
| Double-click | Two quick clicks cancel the pending single click. |
| [Suggest a change](PUSH_TO_TALK.md) | Hold the first press for at least 450 ms. Wait for **Listening**, say “More bears” and release. |
| Start over | Triple-click while reading. New stories cycle through Maple the bear, Moss the dinosaur and Pip the bunny. Earlier stories stay archived. |
| **Power off** | Wait for generation and updates to finish. In the awake, focused, locked book, click once, press again within 350 ms and hold the second press for **10 seconds**. Release early to cancel. From sleep or a known non-Primer window, hold once for ten seconds. |

Keep each short click and gap within **350 ms**. Android gives power priority over provisional reader actions. It claims the power hold at the first verified held sample, after the short-click window. Three quick releases still reset the story. Wait one second after a triple.

## Other layouts

| Layout | Speak | Power off in the awake book |
| --- | --- | --- |
| V3 `click_hold_to_talk` | Click, then press again within 350 ms and hold. | Hold a fresh press for ten seconds. |
| V2 | Click, then press again within 350 ms and hold. Release before eight seconds during testing. | Hold a fresh press for ten seconds. |

For a fresh press, wait longer than the configured gap after any click. Updating only the APK keeps the earlier firmware gestures.

On [custom V4](BUTTON_GESTURES.md#primerlink-v4), the speech and shutdown holds can follow zero, one or two clicks. Check the configured timings before using either hold. An optional double or triple can put the screen to sleep or cancel reader actions. Either choice prevents a linked triple from starting a story.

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

Physical wheel detents, wake clicks, linked presses, speech, the end-of-set button and ten-second shutdown still need hands-on confirmation. Injected power events bypass the relay. See the [host replay tests](BUTTON_GESTURES.md#replay-checks) and [hardware record](HARDWARE_SESSION.md).
