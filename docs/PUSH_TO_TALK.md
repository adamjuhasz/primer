# Talk to the storyteller

**Supervised test only.** The test R1 now has the stage 4 [button relay](../haretic/increments/voice/README.md), the separate `voiceLab` reader and an explicit Android microphone grant. See [test status](STATUS.md) for the actual installed versions and remaining checks. Stock Haretic and the original stage 3 reader cannot start voice turns.

## Try it with a grown-up

1. Wake the R1 if necessary. Wait for the picture to settle and the two-second cooldown to finish.
2. Click and release the side button once. Within 350 ms, press it again and keep holding.
3. When **Listening** appears, say something short such as “More bears” or “I want a dinosaur with a banana.” Keep holding as you speak. Words may change while the recognizer is listening.
4. Let go. **Thinking** means the microphone is stopping and the device is finishing the transcript. A usable suggestion starts a new page from the picture on screen. During the swirl you'll see the final words the R1 heard, even if a short phrase finished before any live words appeared. The caption clears when the picture settles or the turn stops. If the words are unclear, try again with a short phrase. Never include personal information.

A short double-click stays quiet. Three short clicks start a new story. A single hold never starts speech. **At eight seconds on the second press the reader discards the turn. At ten seconds the OS requests shutdown.** Let go sooner. The shutdown timer works independently of speech.

A tap, a turn of the wheel, opening the exit slider, screen-off or loss of reader focus cancels listening. Unavailable, muted or denied mic access cannot turn a page. Keep adult supervision and use the wheel for offline browsing. A new voice page and subsequent automatic preparation of the next page can both cost money. A request already sent can finish after interruption.

## What goes where

- The R1 runs the [small US English Vosk model](https://alphacephei.com/vosk/models) locally. It can load the model in the background when the permitted reader resumes. Loading the model does not open the microphone. No speech API key or audio upload is needed.
- Android reports a physical second down immediately, a start after 450 ms, then release or cancellation. The foreground reader checks sender UID, target package, lock task, focus, page visit and timestamps. ADB key events are intentionally ignored by the OS relay. A press used to wake cannot start a turn.
- Audio is 16 kHz mono PCM held in a bounded RAM queue. A short buffer uses the physical release timestamp to exclude late frames. The final transcript must arrive before a deadline, normally four seconds after release, up to sixteen for a cold model. The extra time is for decoding only. Silence, partial text, stale callbacks and duplicate results cannot submit a suggestion.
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
python3 -B -m unittest haretic.tests.test_voice_increment haretic.increments.services.test_services
```

The APK is `android/app/build/outputs/apk/voiceLab/app-voiceLab.apk`. The [synthetic speech test](../tooling/speech/README.md) runs without audio or network permissions. It cannot prove that the physical button, audio input, recognition of a particular speaker or the complete live story works. Keep the original reader available for rollback. Do not install this APK on stage 3 because the old sender does not share its identity. The original `connectedLab` and offline release do not request microphone access.

With an authorized USB shell, the existing read-only `content query --uri content://org.primer.book.setup/status` reports `voice=ready` after model loading. The other states are `unloaded` and `unavailable`. The check neither records nor exposes spoken words. The separate generation state is initially `offline` even on Wi-Fi until a generation job runs. It does not report network connectivity.

After installing the paired build, use an adult test voice. Check waking, a single click, a short double, a triple, a long first press, a double hold with no speech, a spoken idea and a canceled turn. Check that narration stops while speaking, exactly one page follows a valid suggestion, the mic indicator clears and the current story survives a reboot. Keep shutdown tests separate from updates.

## Earlier provider investigation, December 2026

The [OpenRouter Realtime alpha](https://openrouter.ai/docs/guides/overview/multimodal/realtime) supports speech recognition over a WebSocket with the same OpenRouter account. An authenticated, read-only [catalog request](https://openrouter.ai/api/alpha/realtime/models) returned 28 models on this account, including these transcription options. Catalog visibility can change. No audio, WebSocket session, latency benchmark or charge was involved.

| Models returned | Protocol and fit |
| --- | --- |
| `elevenlabs/scribe-v3-live`, `elevenlabs/scribe-v2-realtime` | First adult trial choice. [Scribe manual commit](https://elevenlabs.io/docs/eleven-api/guides/how-to/speech-to-text/realtime/transcripts-and-commit-strategies) lets the button end the turn across pauses. Time connected counts toward billing. |
| `inworld/inworld-stt-1.5-realtime` and its free variant | Explicit end-of-turn message and partial or final results. Billed variant meters audio duration. |
| `mistralai/voxtral-mini-transcribe-realtime-3-1` and `-3` | Final text on end of input. OpenRouter lists no zero-retention endpoint for these models. |

A future adult test could use a short-lived Scribe connection per hold, a small bounded RAM queue during setup, and manual commit on release. Close on the final result, timeout, or cancellation. The native protocol differs from chat completions. Ignore duplicate partials and empty commits. OpenRouter warns about commits shorter than 300 ms. Never pay for an idle connection between pages or retry a turn with uncertain delivery.

Direct integration with a model lab is optional for this experiment. [OpenAI Realtime transcription](https://developers.openai.com/api/docs/guides/realtime-transcription) is another route with separate authentication. Its current recommended live transcription model was absent from this key's OpenRouter Realtime catalog. No automatic provider switching.
