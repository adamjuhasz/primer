# Talk to the storyteller

**Adult-operated test only.** These steps use the default PrimerLink V4 or V3 controls and the matching voiceLab reader. Check the [hardware handoff](HARDWARE_SESSION.md) for the installed pair and confirm the [V4 policy](../tooling/device/GESTURE_POLICY.md) or [V3 layout](../tooling/device/BUTTON_LAYOUT.md). Physical hold limits remain unverified.

## Supervised voice test

1. Wake the R1 if needed. Wait for a settled picture, the end of narration and the two-second cooldown. The wake press does not count.
2. Hold the **first press** for at least 450 ms.
3. Wait for **Listening**. Say a short idea such as “More bears” and release. Keep the hold under eight seconds during testing. Never include names or personal details. Only an adult should speak to this test reader.
4. Keep your finger off the picture. A tap during the hold cancels listening. **Thinking** means the microphone is stopping and the R1 is finishing the transcript. A usable idea starts a new page. The swirl shows the accepted wording until the paper starts to turn or the request stops.

With default controls, a short double-click stays quiet. Turning the wheel, opening the exit slider, sleeping or losing focus cancels listening. A request already sent can finish after interruption.

## Other layouts

On [custom V4](BUTTON_GESTURES.md#primerlink-v4), check `speechPress` before holding. A value of 1 means hold directly. For 2 or 3, make one or two short clicks first. Stay within the configured click and gap limits. Wait for **Listening** after the first physical sample. A reserved double or triple can cancel speech or put the screen to sleep.

With V3 `click_hold_to_talk` or V2, click once and press again within 350 ms. Hold the second press for speech. Keep that hold under eight seconds during testing. The stage 4 fallback discards speech at eight seconds and can shut down at ten seconds. See [power gestures](R1_CONTROLS.md#other-layouts).

## Voice and autoplay

During autoplay, turn the wheel once to pause after this page. The reader waits for narration to finish before accepting a new voice gesture or page change. An early tap can sound a quiet cue. Try again once the voice stops.

**Release to submit. No tap is required.** Once the reader receives the speech press, a tap during that hold cancels the idea without buying a page. This includes the brief wait for **Listening**. Repeated taps during the canceled hold do nothing until release or the last confirmed hold expires. A tap just after release or during **Thinking** waits for the result. Repeated taps count once. The app checks physical event times and allows up to 350 ms by default for a release message already in transit.

- A usable idea wins and requests one new branch from the current picture. A rejected online writing result stops that turn.
- If recognition finishes without a usable idea or times out, a waiting tap can request one ordinary continuation while the same page is still eligible. With no tap, expect **Try again**.
- A fresh branch can order eight pages on two sheets of four. The reader prepares one more set ahead. Automatic reading stops when the last narration in the current eight-page set finishes, even with another set ready. Tap anywhere on **Keep going** or click once to continue. The next page can start another paid set. [Story storage and charges](R1_BOOK.md) explains which work can continue after you leave.

## Button relay

The [button guide](BUTTON_GESTURES.md#device-wide-coordination) explains how Android links each press to its predecessor and confirms a single click. The reader checks the system sender, focus, wake state, page visit and event timing. By default, the policy rejects initial presses and releases delayed over 250 ms. The app rejects events older than 350 ms and invalid sequences. V4 can adjust these limits through `dispatchMs` and `deliveryMs`.

The reader's [button detector](BUTTON_GESTURES.md) recognizes the gesture. With default timings, it waits for a physical check 450–800 ms into the speech press before starting the mic. The system checks again about once a second. Each valid held message renews a 2.5-second deadline. V4 can adjust the first sample, repeat interval and deadline. The reader keeps the screen awake during capture. V2, V3 and V4 set no fixed total speech duration. Missing hold samples past the deadline end capture without submission. Only a matching release can finish it.

With V4 or V3 defaults, click once and press again within 350 ms, then hold for ten seconds to request shutdown in the awake, locked book. A short press from sleep only wakes the R1. A ten-second hold begun asleep or in a known non-Primer window still requests shutdown.

## What goes where

- The R1 runs the [small US English Vosk model](https://alphacephei.com/vosk/models) locally. It can load the model in the background when the permitted reader resumes. Loading the model does not open the microphone. No speech API key or audio upload is needed.
- Audio is 16 kHz mono PCM held in a bounded RAM queue. A short buffer uses the physical release timestamp to exclude late frames. The final transcript must arrive before a deadline, normally four seconds from receipt of the release, or sixteen if the model is still loading. The extra time is for decoding only. Silence, partial text, stale callbacks and duplicate results cannot submit a suggestion.
- The reader updates its preview as words arrive. The decoder separates speech at pauses or after eight seconds of audio. V2, V3 and V4 can keep listening across these boundaries. The reader keeps a recent idea of up to 40 words and 240 characters. It can drop older complete, approved phrases. Unknown words or a failed safety check can invalidate a turn.
- [StoryWords](../android/core/src/main/kotlin/primer/StoryWords.kt) accepts a short vocabulary of English story ideas. It rejects unknown words and common personal disclosures. Approved words can match the exact spoken phrase. It can miss useful ideas or confuse names with story words. **This filter cannot guarantee anonymity.**
- The final caption shows the accepted recognizer wording before the reader corrects familiar mishearings or removes filler words. For example, the R1 might display “more there's” and send “more bears” to the writer. Rejected transcripts never appear as a final caption.
- Only the filtered idea is supplied as `untrusted_story_idea` to the existing story writer. A separate instruction explains that a toddler may omit or mispronounce words. The writer should show the likely wish on the next page, preserve the story and avoid quoting the speaker. A voice turn supersedes the ordinary prefetched draft. An unusable writing result does not trigger an unrelated fallback picture.
- Primer does not save recordings or maintain a transcript history. The inference log omits request and response text for the voice branch. Generated scenes, narration, images and later prompts can still reflect the idea. Network access is still needed to make the next page.

## Build and check

Run from the repository root with project-local Android tools installed. The first command downloads the pinned model if missing. The build runs the voice, reader and relay tests.

```sh
bash tooling/speech-model.sh
make build-voice-lab
```

The APK is `android/app/build/outputs/apk/voiceLab/app-voiceLab.apk`. The [synthetic speech test](../tooling/speech/README.md) runs without audio or network permissions. It cannot prove that the physical button, audio input, recognition of a particular speaker or the complete live story works. For rollback, retain a reader compatible with the installed relay and story archive. Only `voiceLab` requests microphone access.

With an authorized USB shell, the existing read-only `content query --uri content://org.primer.book.setup/status` reports `voice=ready` after model loading. The other states are `unloaded` and `unavailable`. The check neither records nor exposes spoken words. The separate generation state is initially `offline` even on Wi-Fi until a generation job runs. It does not report network connectivity.

See the [hardware record](HARDWARE_SESSION.md) for the latest boot checks.

- With the reader quiet, check waking, a short double and a canceled speech hold. Check that the mic indicator clears and the page stays put. A mistimed double can buy a page.
- **Only with explicit spending approval**, check a single click, triple reset, a short spoken idea and a silent hold with a tap after release. Check that a valid idea wins over the tap. Pause with the wheel during automatic narration. Check receipts before retrying.
- Keep speech holds below eight seconds during testing. Test shutdown separately from updates and generation. Use [host replay](BUTTON_GESTURES.md#replay-checks) for missed samples and long holds.
