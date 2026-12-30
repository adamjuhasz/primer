# Reading Primer together

**An adult should operate this test R1.** New pictures and narration can appear without review. Anyone who knows the exit gesture can reach Android without a PIN. Preview saved pages and narration yourself before reading the [children’s guide](KIDS.md) together. Only an adult should speak to the reader. Keep names and personal details out of story ideas.

**New pages cost money.** The online reader charges the owner’s OpenRouter account for writing, pictures and speech. It has no spending cap. Use the wheel to browse saved pages without new purchases. Requests already sent can finish after you leave.

**Look for the fox.** After the storyteller finishes the last page of a set of eight, the whole screen becomes a **Keep going** button. Even with more pictures ready, the book waits for an adult to tap anywhere or click once. Continuing can order another set.

<img src="evidence/primer-keep-going.png" width="180" alt="The orange Primer fox holds an open book marked Keep going. Tap anywhere on this screen.">

## Reading with PrimerLink V4 or V3

These controls use the defaults. Check the [hardware handoff](HARDWARE_SESSION.md) for the installed pair and use `show` for the [V4 policy](../tooling/device/GESTURE_POLICY.md) or [V3 preset](../tooling/device/BUTTON_LAYOUT.md). Give the button a quick click to wake a dark screen. The [printable family guide](../output/pdf/primer-family-guide.pdf) fits two sides of a letter-size sheet.

| To do this | Use this control |
| --- | --- |
| Continue | Wait for silence, then tap the picture or click the side button once. After the next narration, Primer can turn the page and keep reading. |
| Pause after this page | Turn the wheel once in either direction during automatic narration. The storyteller finishes the clip and stays on this picture. |
| Browse saved pages | After the voice stops, roll the wheel up to go back or down to go forward. Each visit plays just that picture’s saved narration. |
| Change the story | Scroll back and tap an earlier picture. The wheel now follows the new branch. |
| [Suggest a change by voice](PUSH_TO_TALK.md) | Hold the first press for at least 450 ms. Wait for **Listening**, say “More bears” and release. |
| Start over | Click three times quickly while reading. New stories cycle through Maple the bear, Moss the dinosaur and Pip the bunny. |

**Other layouts.** With V3 `click_hold_to_talk` or V2, click once and press again within **350 ms** to hold for speech. A fresh ten-second hold powers off. On V2, release the speech press before eight seconds during testing. A custom V4 policy can change the holds and timing. If Android reserves a double or triple for sleep or cancellation, a triple cannot start a new story. See [controls](R1_CONTROLS.md#other-layouts).

**Wait for the storyteller to finish.** An early tap can make a soft sound. Tap again when the voice stops. A new drawing can make the old picture swirl before it comes back together. Watch the bottom-right corner lift and the page tear across the top. The next narration starts after the new picture settles.

**Let go after speaking and wait.** A tap while holding cancels listening. A tap after release during **Thinking** gives your idea priority. If the words are unclear, that tap can order one ordinary page. No tap is needed to use an idea.

**A fresh story or branch can buy eight pages at once.** Primer draws two sheets of four pictures. Showing the first page can start another eight. Showing page nine can start eight more. Page nine waits for you to continue. Unseen pictures and narration can still cost money.

## Leaving the book

Swipe from near the left edge almost all the way across to the right. Within eight seconds, drag the cream arrow all the way right and release. To return from Android, open the app drawer and tap the **Primer fox**.

<img src="evidence/primer-slide-to-unlock.png" width="220" alt="The slide to unlock control near the bottom of the picture. Drag the round cream arrow to the right.">

## Brightness, sleep and power

Primer sets the screen to **100% brightness** when the book first opens after a restart. For a dimmer screen, leave the book, adjust brightness in Android and reopen Primer. Your setting lasts until the next restart. Waking the screen does not reset it.

When you’re done, **pause automatic reading first**. Turn the wheel once during narration and let the voice finish. Leave the R1 idle for **60 seconds** to let it sleep. A short press while awake can order a page. If the fox is waiting, simply leave the screen untouched.

For **default V4 or V3 shutdown**, wait for any new page or software update to finish. In the awake, locked book, click once, press again within 350 ms and hold the second press for **10 seconds**. From sleep or a known non-Primer window, hold once for ten seconds. Release early to cancel. There’s no confirmation menu.

## If something goes wrong

- **Paused after you turned the wheel?** The story will stop after this page. If a turn failed, check Wi-Fi and ask the owner to check charges before retrying.
- **No sound?** Check media volume. Missing narration stops automatic reading. Some pages have no recording. Muting media volume can leave automatic reading running.
- **Unexpected content?** Stop reading and tell the owner which page it was. Clearing app data can erase stories and charge records.

The reader sends story text to online services. For a continuation, it also sends an earlier picture. It saves pictures, narration and generation records on the R1. The current test reader recognizes a limited set of English words on the device. It saves no microphone recordings or transcript history. Filtered words go to the online storyteller and may appear in saved pages. Avoid names and personal details. Primer does not use the camera.

[Controls and remaining hardware checks](R1_CONTROLS.md) · [Story storage and charges](R1_BOOK.md)
