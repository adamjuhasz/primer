# Side-button gestures in the reader

For family controls, see [Using Primer](R1_CONTROLS.md). Check the [hardware handoff](HARDWARE_SESSION.md) for the installed pair. Use the [V4 policy tool](../tooling/device/GESTURE_POLICY.md) or the [V3 layout tool](../tooling/device/BUTTON_LAYOUT.md) for that firmware.

## PrimerLink V4

The [stage 7 policy](../haretic/increments/voice/gestures.patch) defaults to the V3 `hold_to_talk` gestures. In the awake, focused, locked reader, hold the first press to speak or click once and hold the second press for ten seconds to shut down. A brief press from sleep only wakes the device. A direct hold begun asleep or in a known non-Primer window uses the same shutdown deadline.

Android reads `primer_side_button_policy` on settings refresh and ignores the V3 layout setting. Missing or invalid values select the defaults. A fresh down snapshots the policy. Each linked press inherits it, and every `org.primer.book.SIDE_KEY_V4` event carries it in the `policy` string. The reader validates the snapshot before acting.

The [V4 contract](../contracts/primerlink-v4.json) lists the 17 fields in wire order with their defaults and inclusive bounds. Set the maximum click duration to 100–700 ms and the maximum gap from release to the next down to 100–1,000 ms. Both limits default to 350 ms. The first physical sample must follow the click window. The shutdown deadline can range from 3 to 30 seconds.

Choose distinct press numbers for speech and power. Press 1 is a direct hold, press 2 follows one click and press 3 follows two. The first verified held sample claims a power hold. A short release can instead trigger one optional system action.

- Set `sleepClicks` to request sleep or `consumeClicks` to cancel the gesture without sleeping. Zero disables each action. Enable at most one. Choose two or three clicks, with a count at least as high as both hold numbers.
- Android claims the sequence on the matching release before delivering `up`. It sends `cancel` for pending reader work and consumes linked successors. A double-click claim also suppresses a linked third click. Either claim prevents the app's triple reset. Wait beyond the configured gap for a fresh start.
- Sleep additionally requires a timely release, an eligible locked session, a verified key-up state and no newer press. A failed sleep check still leaves the gesture consumed.

## PrimerLink V3

V3 requires matching firmware and a compatible voiceLab reader. Updating the APK alone on V2 firmware retains V2 behavior. In the awake, focused, locked reader, the [Android policy](../haretic/increments/voice/hold-to-talk.patch) binds speech and power as a pair. A first physical sample is due 450 ms after the held press begins. Shutdown uses its own ten-second deadline measured from that press.

| [Configuration](../tooling/device/BUTTON_LAYOUT.md) | Speak | Shut down |
| --- | --- | --- |
| `hold_to_talk` (default) | Hold | Click, then hold |
| `click_hold_to_talk` | Click, then hold | Hold |

A click lasts at most 350 ms. Start the linked press within 350 ms of release. A normal triple-click still resets the story because the power claim requires a held sample after the short-click window. A short press while sleeping only wakes the R1. A ten-second hold begun asleep or in a known non-Primer window retains the power fallback. Wake first and release before trying to speak.

### Changing layouts

Android observes the protected global setting `primer_side_button_layout`. The [Mac tool](../tooling/device/BUTTON_LAYOUT.md) checks the stored and effective layout with `show` and accepts either a preset or a tiny JSON file with `set`. No reboot or new APK is needed after installing V3. Only the two named choices are supported. Deleting the setting restores the default. An unrecognized stored value also falls back to the default. Timing, authenticated delivery, physical scan checks and shutdown remain fixed in Android.

Each new sequence snapshots the cached setting. All linked downs inherit it. Every [V3 event](../contracts/primerlink-v3.json) includes that snapshot in `layout`. The app never reads settings or guesses the binding from timing. A missing or unknown layout cannot start speech. A change between linked presses cannot change the meaning of a live hold.

### System priority and cancellation

When the policy claims a gesture, `claimForSystem()` cancels pending delivery and emits a scoped `cancel` for the last delivered press. The receiver clears provisional clicks, cancels capture and rejects late confirmation or replay. Linked descendants stay consumed until a fresh sequence. A late cancellation cannot clear a newer press. The reader never has to acknowledge a shutdown.

The power gesture claims the sequence at the first verified held sample. Release disarms shutdown even after cancellation. No system double-click shortcut is assigned by default.

The V3 Java and reader tests simulate a system claim on the second release and a claim after a linked third down. The third release commits a triple, so claims must precede it. V4 implements the optional click claims on the policy handler.

## V2 and the alternate V3 layout

V3 `click_hold_to_talk` and V2 share the click-then-hold speech gesture and fresh ten-second power hold. V3 also sends the layout and explicitly cancels reader delivery when power takes priority.

The OS code is Primer's small patch inside Android's `PhoneWindowManager` in `system_server`. There is no separate background recognizer. The app uses its own Kotlin detector. The two communicate in one direction. The OS delivers events and never waits for an answer from the reader.

On V2, Android handles wake and reserves shutdown for a fresh hold. The reader checks eligibility before starting speech. Android confirms the end of a single or double. The reader advances on one confirmed tap and resets on the third linked release.

A press on a sleeping R1 wakes the device. Once the reader is awake, a short press prepares a page turn. When the next press starts, Android decides whether it continues that click. On V2, a continuation prevents shutdown and withdraws the pending page turn. A short second press is quiet. In these layouts, holding it starts speech after a physical check. On either layout Android can shut down a stalled reader if the power input and system policy remain operational.

Ordinary reader bindings can change with an APK update. Changes to wake, shutdown, input routing or the physical sample schedule require a firmware update.

## Device-wide coordination

Keep one routing decision per physical press. Android's [input pipeline](https://source.android.com/docs/core/interaction/input) already routes ordinary input to the appropriate window. Keep touch and wheel handling there. Inside Primer, the exit slider has priority over the story, followed by the speech and narration gates. An interrupted sequence ends in cancellation. Never deliver the remaining release to a new screen or replay a rejected press as an Android shortcut.

Android owns the click duration and gap. The reader never recomputes them. For each short release the policy stores one pending press. The input thread can claim it for a continuation, or the policy handler can claim it for confirmation. Only one can succeed. Android decides whether to arm shutdown independently of the app. The example uses default timings.

| Physical action in the same visit | Android event | Reader |
| --- | --- | --- |
| Press at 100 ms, release at 450 ms | `down=100` then `up` with `continueUntil=800` | Prepare a possible page turn. |
| Press again at 800 ms | `down=800`, `previousDown=100` shared by every phase of that press | Match the pending release, discard the page turn and wait for physical evidence. |
| Still holding at 1,250 ms | V3 and V4 defaults claim power and send `cancel`. V2 and alternate V3 send `held`. | The default power gesture drops the pending turn. The other layouts start listening if eligible. |
| Alternatively, no second press | `confirm` for the first press at about 850 ms if the key is up | Advance once if the original visit is still eligible. |

V2 sends `org.primer.book.SIDE_KEY_V2`. V3 sends `org.primer.book.SIDE_KEY_V3` with the layout. V4 sends `org.primer.book.SIDE_KEY_V4` with the policy. A fresh press has `previousDown=-1`. Every continuation names the immediately preceding down, including the third click. Only short releases carry a positive continuation deadline. See the [receiver contract](../haretic/increments/voice/STAGE5.md#receiver-contract). The stage 4 fallback uses a separate completed-click path.

## Compatibility

[PrimerLink v2](../contracts/primerlink-v2.json) describes the stage 5 interface. The [adapter](../android/app/src/connectedLab/java/org/primer/book/PrimerLink.kt) requires Android 14 or later and a system UID for raw presses. Its receiver requires the DUMP permission. The voice build also requires the system UID for classified stage 4 events. Non-voice test builds retain the earlier privileged click path. A protocol change cancels the sequence. Never treat an absent predecessor field as the explicit fresh-press value of -1.

The same contract names the two processes and launcher components. A deliberate two-stroke exit resolves one enabled, exported system launcher in the required package. The icon returns through implicit HOME so Android can give the task its HOME type. The app heartbeat runs every two seconds while focused. An unresponsive reader has twelve seconds before expiry and another four before escalation. The independent system watchdog rechecks the owner, locked HOME and focused process. Losing focus, sleeping or replacing the process invalidates an outstanding recovery.

For an upstream update, compare the patched Java relay, Android intent decoder, detector, manifest and heartbeat together. Run `make test-reader` and `make build-voice-lab`. The tests check real policy output in the Java harness, feed the shared trace through Android intents and check the optimized APK. Keep the v2 fixture for deployed firmware when introducing an incompatible successor. The JSON file is a build and test reference. No negotiation, service or additional broadcast is needed at runtime.

## Adding a gesture

[ButtonGestureDetector](../android/core/src/main/kotlin/primer/ButtonGestureDetector.kt) follows Android's [GestureDetector listener pattern](https://developer.android.com/develop/ui/views/touch-and-input/gestures/detector). One detector owns a sequence. Its listener can override only the callbacks it uses. Return true from `onDown` to track the press. Pass each authenticated event to `onButtonEvent` on the main thread. Its Boolean result tells the caller whether the detector accepted the event. It has no effect on system power handling.

The reader already has a detector. Change [ReaderButtonGestures](../android/app/src/connectedLab/java/org/primer/book/ReaderButtonGestures.kt) to bind another action. This small example shows how an independent view could log gestures during a test.

```kotlin
val detector = ButtonGestureDetector(
    object : ButtonGestureDetector.SimpleOnGestureListener() {
        override fun onDown(event: ButtonEvent) = true

        override fun onSingleTapConfirmed(event: ButtonEvent) {
            Log.d("ButtonTest", "One click")
        }

        override fun onMultiTapConfirmed(event: ButtonEvent, tapCount: Int) {
            if (tapCount == 3) Log.d("ButtonTest", "Three clicks")
        }

        override fun onVeryLongPress(event: ButtonEvent, precedingTaps: Int) {
            if (precedingTaps == 1) Log.d("ButtonTest", "Click, then very long hold")
        }
    },
    ButtonHandler()
)
```

[ButtonHandler](../android/app/src/connectedLab/java/org/primer/book/ButtonHandler.kt) uses Android uptime and a main-looper Handler. JVM tests supply a deterministic clock. The detector has at most one pending callback, and no polling. Call `detector.cancel()` on interruption. Cancellation is idempotent and invalidates already dispatched callbacks.

## How a press becomes an action

| Callback | When it fires | Reader behavior |
| --- | --- | --- |
| `onDown` | A fresh or linked down. `detector.tapCount` counts preceding short taps. | A second down immediately cancels the possible single and marks the physical interval for touch handling. |
| `onSingleTapUp` | First short release | Capture the current page and arm the speech gate if eligible. The microphone stays closed. |
| `onSingleTapConfirmed` | Matching Android confirmation after the supplied deadline | Advance only if the same visit is eligible. |
| `onMultiTap` | Second or subsequent short release | A short second press disarms speech. |
| `onMultiTapConfirmed` | At the maximum count for a multi-tap, or on Android confirmation | An unclaimed double does nothing. An unclaimed triple starts a new story, including while waiting for an image. |
| `onLongPress` | First eligible physical sample at or beyond the threshold | V2 requires one preceding click. V3 follows the layout and V4 follows the speech press set by Android. |
| `onHold` | Further physical samples | Renew listening while the speech press continues. |
| `onVeryLongPress` | First sample reaching the threshold, three seconds by default | Available to future features. No action assigned. |
| `onLongPressUp` | A matching physical release | Finish a live speech hold once. |
| `onCancel` | Active sequence interrupted, invalid or expired | Drop provisional work and discard speech. |

A provisional single cannot buy a page. A confirmed single or triple can start paid work and [automatic refills](R1_BOOK.md#preparing-eight-pages-at-a-time). V2, V3 and default V4 allow a short press of up to 350 ms and a 1–350 ms gap. Android schedules confirmation 50 ms after the gap, about 400 ms after release. It rechecks the physical key and foreground session before sending. The app drops the pending click one second after the supplied deadline if confirmation never arrives. An app timeout can only cancel. Even a detector configured for single clicks alone waits for confirmation. The default triple confirms at the third short release and starts a one-second quiet period.

The detector supports configurable click counts and hold thresholds. A count of one still waits for Android confirmation and rejects a linked second press. With default timings, physical samples start at 450 ms and repeat about once a second. A first sample after 800 ms cannot start a hold. After 2.5 seconds without a fresh sample, the detector cancels. V4 can adjust these timings, the confirmation deadlines and the quiet period. The microphone also enforces its own deadline.

## Ownership and limits

- [Haretic policy](../haretic/increments/voice/STAGE5.md) handles wake, routing and a fresh ten-second power hold on V2. A qualifying continuation cannot arm software shutdown. Releasing, waiting over 350 ms and holding again always starts a new sequence. Hardware reset behavior still needs a physical test.
- [ConnectedApplication](../android/app/src/connectedLab/java/org/primer/book/ConnectedApplication.kt) checks sender, package, lock, focus, narration and the exit slider. It converts the system broadcast to a `ButtonEvent` with a focus session and the physical down and event times. It cancels input on page changes, focus loss, navigation and protocol changes. A raw event never goes through both recognizers.
- [VoiceApplication](../android/app/src/voiceLab/java/org/primer/book/VoiceApplication.kt) alone owns local capture. The physical press can outlast a canceled recording. Repeated screen taps during that press must never become paid page requests. See [voice behavior](PUSH_TO_TALK.md).
- Linked speech requires a matching, unexpired predecessor. V3 and V4 default speech requires a fresh press. A late confirmation cannot interrupt an active hold. A policy cancellation does not advance the page interruption cutoff. A fresh down already in transit can still be accepted. Test the physical scan, focus transitions and delayed dispatch on hardware. Check the microphone privacy indicator during a supervised trial.

## Replay checks

```sh
source tooling/env.sh
android/gradlew -p android --offline :core:test :app:testConnectedLabUnitTest :speech:testDebugUnitTest
python3 -B -m unittest haretic.tests.test_raw_button -v
```

The tests replay physical times, stale callbacks, missing samples, page and focus changes, speech capture boundaries and system routing. They cannot establish a hardware hold limit, wake behavior or visible system overlays.
