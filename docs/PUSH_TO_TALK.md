# Talk to the storyteller

**Adult-operated test only.** The [test R1](HARDWARE_SESSION.md) pairs [1750-primerlink firmware](../haretic/increments/voice/STAGE5.md) with the `voiceLab` reader `5e50a670`. Physical button routing and hold behavior remain unverified on this pair. **Release the second press before eight seconds** until supervised testing establishes the hardware limits.

The stage 4 fallback discards speech at eight seconds and can shut down at ten seconds.

## PrimerLink V3

With V3 firmware and the matching voiceLab reader, hold the **first press** for at least 450 ms to start listening in the awake, focused, locked book. A click followed within 350 ms by a ten-second second hold requests shutdown. An APK update alone keeps the installed V2 controls below.

## Supervised voice test on V2

1. Wake the R1 if needed. Wait for a settled picture, the end of narration and the two-second cooldown. The wake press does not count.
2. Click and release within 350 ms. Within another 350 ms press again and hold. The second hold needs at least 450 ms to start listening.
3. Wait for **Listening**. Say a short idea such as “More bears” and release well before eight seconds. Never include names or personal details. Only an adult should speak to this test reader.
4. Keep your finger off the picture. A tap during the hold cancels listening. **Thinking** means the microphone is stopping and the R1 is finishing the transcript. A usable idea starts a new page. The swirl shows the accepted wording until the paper starts to turn or the request stops.

A short double-click stays quiet. On V2, a single hold never starts speech. Turning the wheel, opening the exit slider, sleeping or losing focus cancels listening. A request already sent can finish after interruption.

## Voice and autoplay

During autoplay, turn the wheel once to pause after this page. The reader waits for narration to finish before accepting a new voice gesture or page change. An early tap can sound a quiet cue. Try again once the voice stops.

**Release to submit. No tap is required.** Once the reader receives the speech press, a tap during that hold cancels the idea without buying a page. This includes the brief wait for **Listening**. Repeated taps during the canceled hold do nothing until release or the last confirmed hold expires. A tap just after release or during **Thinking** waits for the result. Repeated taps count once. The app allows up to 350 ms for a release message already in transit and checks the physical event times.

- A usable idea wins and requests one new branch from the current picture. A rejected online writing result stops that turn.
- If recognition finishes without a usable idea or times out, a waiting tap can request one ordinary continuation while the same page is still eligible. With no tap, expect **Try again**.
- A fresh branch can order eight pages on two sheets of four. The reader prepares one more set ahead. Automatic reading stops when the last narration in the current eight-page set finishes, even with another set ready. Tap anywhere on **Keep going** or click once to continue. The next page can start another paid set. [Story storage and charges](R1_BOOK.md) explains which work can continue after you leave.

## Stage 5 button relay

The [button guide](BUTTON_GESTURES.md#device-wide-coordination) explains how Android links each press to its predecessor and confirms a single click. The reader checks the system sender, focus, wake state, page visit and event timing. The policy rejects initial presses and releases delayed over 250 ms. The app rejects events older than 350 ms and invalid sequences.

The reader's [button detector](BUTTON_GESTURES.md) recognizes the gesture. It waits for a physical check 450–800 ms into the second press before starting the mic. The system checks again about once a second. Each valid held message renews a 2.5-second deadline. The reader keeps the screen awake during this capture. The stage 5 software sets no fixed total speech duration. Missing hold samples past the deadline end capture without submission. Only a matching release can finish it.

On V2, a qualifying second press in the same session on the same input never arms software shutdown. For shutdown, release, wait more than 350 ms and make a separate lone ten-second hold. Hardware reset limits remain unverified.

## What goes where

- The R1 runs the [small US English Vosk model](https://alphacephei.com/vosk/models) locally. It can load the model in the background when the permitted reader resumes. Loading the model does not open the microphone. No speech API key or audio upload is needed.
- Audio is 16 kHz mono PCM held in a bounded RAM queue. A short buffer uses the physical release timestamp to exclude late frames. The final transcript must arrive before a deadline, normally four seconds from receipt of the release, or sixteen if the model is still loading. The extra time is for decoding only. Silence, partial text, stale callbacks and duplicate results cannot submit a suggestion.
- The reader updates its preview as words arrive. The decoder separates speech at pauses or after eight seconds of audio. Stage 5 can keep listening across these boundaries. The reader keeps a recent idea of up to 40 words and 240 characters. It can drop older complete, approved phrases. Unknown words or a failed safety check can invalidate a turn.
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

The [stage 5 boot check](HARDWARE_SESSION.md) found the receiver registered and the microphone idle. It used no audio capture or paid page.

- With the reader quiet, check waking, a short double and a canceled second hold. Check that the mic indicator clears and the page stays put. A mistimed double can buy a page.
- **Only with explicit spending approval**, check a single click, triple reset, a short spoken idea and a silent hold with a tap after release. Check that a valid idea wins over the tap. Pause with the wheel during automatic narration. Check receipts before retrying.
- On V2, keep the second hold below eight seconds. Test shutdown separately from updates and generation. Use [host replay](BUTTON_GESTURES.md#replay-checks) for missed samples and long holds.
