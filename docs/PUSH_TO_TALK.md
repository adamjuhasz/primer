# Talk to the storyteller

**Adult-operated test only.** The [test R1](HARDWARE_SESSION.md#stage-5-linked-side-button-update) pairs [1750-primerlink firmware](../haretic/increments/voice/STAGE5.md) with the updated `voiceLab` reader. Physical button routing and hold behavior remain unverified on this pair. **Release the second press before eight seconds** until supervised testing establishes the hardware limits.

Previously, the [stage 4 relay](../haretic/increments/voice/README.md) discarded the turn at eight seconds and could shut down the device at ten seconds. An APK update alone could not change those limits. Stock Haretic and stage 3 lack the required voice relay.

## Supervised voice test

1. Wake the R1 if needed. Wait for a settled picture, the end of narration and the two-second cooldown. The wake press does not count.
2. Click and release within 350 ms. Within another 350 ms press again and hold. The second hold needs at least 450 ms to start listening.
3. Wait for **Listening**. Say a short idea such as “More bears” and release well before eight seconds. Never include names or personal details. Only an adult should speak to this test reader.
4. Keep your finger off the picture. A tap can cancel the idea on this version. **Thinking** means the microphone is stopping and the R1 is finishing the transcript. A usable idea starts a new page. The swirl shows the accepted wording until the picture settles or the turn stops.

A short double-click stays quiet. Three short clicks start another story. A single hold never starts speech. Turning the wheel, opening the exit slider, sleeping or losing focus cancels listening. A new voice page and the next automatic draft can both cost money. A request already sent can finish after interruption.

## Voice and autoplay

During autoplay, turn the wheel once to pause after this page. The reader waits for narration to finish before accepting a new voice gesture or page change. An early tap can sound a quiet cue. Try again once the voice stops.

**Release to submit. No tap is required.** Once the reader receives the second press, a tap during that hold cancels the idea without buying a page. This includes the brief wait for **Listening**. Repeated taps during the canceled hold do nothing until release or the last confirmed hold expires. A tap just after release or during **Thinking** waits for the result. Repeated taps count once. The app allows up to 350 ms for a release message already in transit and checks the physical event times.

- A usable idea wins and requests one new branch from the current picture. A rejected online writing result stops that turn.
- If recognition finishes without a usable idea or times out, a waiting tap can request one ordinary continuation while the same page is still eligible. With no tap, expect **Try again**.
- A fresh branch can order eight pages on two sheets of four. The reader prepares one more set ahead. Autoplay can trigger repeated paid refills without another tap. [Story storage and charges](R1_BOOK.md) explains which work can continue after you leave.

## Stage 5 button relay

The following describes the intended behavior of the paired build. Verify the running firmware and reader before testing.

The 1750 policy sends `down`, `held`, `up`, `confirm` and `cancel` with Android uptime through the package-scoped `org.primer.book.SIDE_KEY_V2` broadcast. The same predecessor that exempts a second hold from shutdown must match the pending click before the reader can listen. Without a matching confirmation, a pending single expires without turning a page. Only the two internal R1 power inputs with scan code 116 qualify. The relay ignores injected events and checks dedicated lock task before delivery. The reader checks system sender identity, focus, wake state, page visit and event timing. The system discards edges delayed over 250 ms. The app rejects events older than 350 ms and invalid sequences.

The reader's [button detector](BUTTON_GESTURES.md) recognizes the gesture. It waits for a physical check 450–800 ms into the second press before starting the mic. The system checks again about once a second. Each valid held message renews a 2.5-second deadline. The reader keeps the screen awake during this capture. The stage 5 software sets no fixed total speech duration. Missing confirmation past the deadline ends capture without submission. Only a matching release can finish it.

A qualifying second press in the same session on the same input never arms software shutdown. For shutdown, release, wait more than 350 ms and make a separate lone ten-second hold. Hardware reset limits remain unverified.

## What goes where

- The R1 runs the [small US English Vosk model](https://alphacephei.com/vosk/models) locally. It can load the model in the background when the permitted reader resumes. Loading the model does not open the microphone. No speech API key or audio upload is needed.
- Audio is 16 kHz mono PCM held in a bounded RAM queue. A short buffer uses the physical release timestamp to exclude late frames. The final transcript must arrive before a deadline, normally four seconds after release, up to sixteen for a cold model. The extra time is for decoding only. Silence, partial text, stale callbacks and duplicate results cannot submit a suggestion.
- The reader updates its preview as words arrive. The decoder separates speech at pauses or after eight seconds of audio. Stage 5 can keep listening across these boundaries. The reader keeps a recent idea of up to 40 words and 240 characters. It can drop older complete, approved phrases. Unknown words or a failed safety check can invalidate a turn.
- [StoryWords](../android/core/src/main/kotlin/primer/StoryWords.kt) accepts a short vocabulary of English story ideas. It rejects unknown words and common personal disclosures. Approved words can match the exact spoken phrase. It can miss useful ideas or confuse names with story words. **This filter cannot guarantee anonymity.**
- The final caption shows the accepted recognizer wording before the reader corrects familiar mishearings or removes filler words. For example, the R1 might display “more there's” and send “more bears” to the writer. Rejected transcripts never appear as a final caption.
- Only the filtered idea is supplied as `untrusted_story_idea` to the existing story writer. A separate instruction explains that a toddler may omit or mispronounce words. The writer should show the likely wish on the next page, preserve the story and avoid quoting the speaker. A voice turn supersedes the ordinary prefetched draft. An unusable writing result does not trigger an unrelated fallback picture.
- Primer does not save recordings or maintain a transcript history. The direct voice page’s inference log omits request and response text. Generated scenes, narration, images and later prompts can still reflect the idea. Network access is still needed to make the next page.

## Build and check

Run these commands from the repository root with project-local Android tools installed.

```sh
bash tooling/speech-model.sh
make build-voice-lab
make test-host
source tooling/env.sh
android/gradlew -p android --offline :app:lintVoiceLab
python3 -B -m unittest haretic.tests.test_voice_increment haretic.tests.test_raw_button haretic.increments.services.test_services
```

The APK is `android/app/build/outputs/apk/voiceLab/app-voiceLab.apk`. The [synthetic speech test](../tooling/speech/README.md) runs without audio or network permissions. It cannot prove that the physical button, audio input, recognition of a particular speaker or the complete live story works. Keep the original reader available for rollback. Do not install this APK on stage 3 because the old sender does not share its identity. The original `connectedLab` and offline release do not request microphone access.

With an authorized USB shell, the existing read-only `content query --uri content://org.primer.book.setup/status` reports `voice=ready` after model loading. The other states are `unloaded` and `unavailable`. The check neither records nor exposes spoken words. The separate generation state is initially `offline` even on Wi-Fi until a generation job runs. It does not report network connectivity.

After installing the paired build, use an adult test voice. Check waking, a single click, a short double, a triple, a long first press, a double hold with no speech, a spoken idea and a canceled turn. Check that narration blocks new gestures, a valid suggestion reveals exactly one page even with a tap after release, the mic indicator clears and the story survives a reboot. Check a tap before release, a silent turn with a tap after release, and normal input afterward. Only on verified stage 5 hardware, check loss of held messages and speech past ten seconds after establishing the hardware hold limits. Keep shutdown tests separate from updates.

## Earlier provider investigation, December 2026

The [OpenRouter Realtime alpha](https://openrouter.ai/docs/guides/overview/multimodal/realtime) supports speech recognition over a WebSocket with the same OpenRouter account. An authenticated, read-only [catalog request](https://openrouter.ai/api/alpha/realtime/models) returned 28 models on this account, including these transcription options. Catalog visibility can change. No audio, WebSocket session, latency benchmark or charge was involved.

| Models returned | Protocol and fit |
| --- | --- |
| `elevenlabs/scribe-v3-live`, `elevenlabs/scribe-v2-realtime` | First adult trial choice. [Scribe manual commit](https://elevenlabs.io/docs/eleven-api/guides/how-to/speech-to-text/realtime/transcripts-and-commit-strategies) lets the button end the turn across pauses. Time connected counts toward billing. |
| `inworld/inworld-stt-1.5-realtime` and its free variant | Explicit end-of-turn message and partial or final results. Billed variant meters audio duration. |
| `mistralai/voxtral-mini-transcribe-realtime-3-1` and `-3` | Final text on end of input. OpenRouter lists no zero-retention endpoint for these models. |

A future adult test could use a short-lived Scribe connection per hold, a small bounded RAM queue during setup, and manual commit on release. Close on the final result, timeout, or cancellation. The native protocol differs from chat completions. Ignore duplicate partials and empty commits. OpenRouter warns about commits shorter than 300 ms. Never pay for an idle connection between pages or retry a turn with uncertain delivery.

Direct integration with a model lab is optional for this experiment. [OpenAI Realtime transcription](https://developers.openai.com/api/docs/guides/realtime-transcription) is another route with separate authentication. The recommended live transcription model at the time was absent from this key's OpenRouter Realtime catalog. No automatic provider switching.
