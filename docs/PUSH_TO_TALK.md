# Holding the R1 button to steer the story

**Proposal, 29 December 2026 UTC. No microphone is enabled.** The supervised reader still uses the [existing controls](R1_CONTROLS.md). Its current system relay only tells the app about completed clicks. Changing the APK alone cannot give it the start and end of a physical hold.

## What it should feel like

With the picture awake, hold the side button until the listening cue appears. Say “More bears, and give one a banana!” Release to turn the page once. The next illustration and narration follow that suggestion from the visible picture. A tap still gives the storyteller a free choice. If the reader was asleep, the first press only wakes it.

Keep **ten seconds for power off**. The existing timer lives in Android's window policy. It requests orderly shutdown independently of the reader and works even if the reader is stuck. It is software, so it needs a working system server. Preserve its original deadline through every microphone state.

| Time since physical button down | Proposed action in the focused, locked book |
| --- | --- |
| Up to 350 ms | On release, use the existing single, double and triple click rules. No microphone. |
| Over 350 ms to under 450 ms | Ignore on release. This gap prevents a slow click from starting speech. |
| At 450 ms | Cancel any pending click, pause narration and Firefly, show listening and start a bounded capture once permission and foreground checks pass. |
| Release before 8 s while listening | Stop recording immediately. Accept at most one final transcript for that press and page. Silence keeps the current page. |
| Still down at 8 s | Stop and discard the voice turn, restore silence and show the remaining two seconds to shutdown. Release cancels shutdown. |
| Still down at 10 s | The original independent Android timer requests power off. No story turn. |

A power-off hold and a voice hold start identically. Live cloud streaming could transmit the first seconds of an intended shutdown before the reader can tell the difference. For a child-facing design, prefer local recognition and only act on release. For a supervised adult trial, make the capture indicator explicit. A release-only upload would avoid sending canceled holds but would give up live cloud transcription.

## Provider check

The [OpenRouter Realtime alpha](https://openrouter.ai/docs/guides/overview/multimodal/realtime) supports speech recognition over a WebSocket with the same OpenRouter account. An authenticated, read-only [catalog request](https://openrouter.ai/api/alpha/realtime/models) returned 28 models on this account, including these transcription options. Catalog visibility can change. No audio, WebSocket session, latency benchmark or charge was involved.

| Models returned | Protocol and fit |
| --- | --- |
| `elevenlabs/scribe-v3-live`, `elevenlabs/scribe-v2-realtime` | First adult trial choice. [Scribe manual commit](https://elevenlabs.io/docs/eleven-api/guides/how-to/speech-to-text/realtime/transcripts-and-commit-strategies) lets the button end the turn across pauses. Time connected counts toward billing. |
| `inworld/inworld-stt-1.5-realtime` and its free variant | Explicit end-of-turn message and partial or final results. Billed variant meters audio duration. |
| `mistralai/voxtral-mini-transcribe-realtime-3-1` and `-3` | Final text on end of input. OpenRouter lists no zero-retention endpoint for these models. |

For an adult test, use a short-lived Scribe connection per hold, a small bounded RAM queue during setup, and manual commit on release. Close on the final result, timeout, or cancellation. The native protocol differs from chat completions. Ignore duplicate partials and empty commits. OpenRouter warns about commits shorter than 300 ms. Never pay for an idle connection between pages or retry a turn with uncertain delivery.

Direct integration with a model lab is optional for this experiment. [OpenAI Realtime transcription](https://developers.openai.com/api/docs/guides/realtime-transcription) is another route with separate authentication. Its current recommended live transcription model was absent from this key's OpenRouter Realtime catalog. No automatic provider switching.

## Engineering boundaries

1. Build a new incremental [button policy](../haretic/increments/button/README.md) on the verified Haretic baseline. Match the built-in device, original Android uptime and focused window across down, repeats and release. Reject injected events. Use authenticated system delivery. An ordinary broadcast or a shell command must never start capture. Send cancellation even on lost focus. Keep the ten-second timer in the system.
2. Cancel the pending single-click task immediately on an eligible second **down**, before waiting for the hold threshold. Otherwise the first page can turn at 750 ms before a second hold qualifies. Preserve [click counting](../android/core/src/main/kotlin/primer/SideClicks.kt) until that hold is recognized. Handle each physical press once. Reject stale events, keyguard, a wake-only press, inactive pages, an open exit slider and concurrent foreground generation.
3. Use a separate test build with an explicit microphone grant and Android privacy indicator. No recording on boot, while asleep or in the background. Cancel on loss of focus, screen off, permission loss, privacy toggle, missing release, story change, network failure or process death. Stop in a bounded local timeout even if the release is lost. No continuous microphone listener.
4. Bind the turn to the current story, branch and page. A valid final suggestion supersedes the prefetched continuation. A late response for an older branch may never take over the screen. A partial transcript, a duplicate final, silence or a failed request never buys an image. Treat suggestions as story content only, with no ability to change device controls, policy or spending settings.
5. Keep audio and transcripts out of inference logs, cached story notes, crash reports and backups. The current reader logs model prompts and results, so this requires explicit separation. A local recognizer could map speech to a small vocabulary of approved story ideas and discard names and other personal content. Do not put raw child speech in a cloud request.

[OpenRouter eligibility](https://openrouter.ai/terms) requires users of its service to be adults. Verify the applicable provider and application terms before any child-facing use. Account access does not establish authorization to send a child's voice. [OpenAI's guidance for minors](https://developers.openai.com/api/docs/guides/safety-checks/under-18-api-guidance) also calls for zero data retention before processing personal data of children below the applicable age. OpenRouter's Scribe route rejects the client logging parameter. No retention guarantee has been established here.

## Verification still needed

First use simulated input and synthetic speech. Check 350/351, 449/450, 7,999/8,000 and 9,999/10,000 ms boundaries, a click followed by a hold, repeats, missing release, app crash and late transcripts. Test a bear, dinosaur, banana, a change of location, a correction mid-sentence, silence and background narration. Prove a stale cached page cannot win. Then check physical key events and ten-second power-off on a supervised R1 with no update or data write in progress. Measure first-word loss, final transcript delay, energy per turn and microphone closure before considering rollout.
