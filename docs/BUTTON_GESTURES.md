# Side-button gestures in the reader

For the controls a family can use, see [Using Primer](R1_CONTROLS.md). This page describes the **stage 5, 1750-primerlink** interface. The [test R1](HARDWARE_SESSION.md#stage-5-linked-side-button-update) runs this firmware with the updated `voiceLab` reader. Physical button routing and hold behavior remain unverified on this pair. Release the second press before eight seconds during supervised testing.

## Which layer decides?

The OS code is Primer's small patch inside Android's `PhoneWindowManager` in `system_server`. There is no separate background recognizer. The app uses its own Kotlin detector. The two communicate in one direction. The OS delivers events and never waits for an answer from the reader.

| Responsibility | Stage 4 (historical) | Stage 5 on the test R1 |
| --- | --- | --- |
| Wake and shutdown | Android handles wake and arms shutdown on a ten-second hold, even during speech. | Android handles wake and reserves shutdown for a fresh hold. |
| What the reader receives | Completed clicks and preclassified speech events from Android | Presses linked by Android, physical hold samples, releases, confirmations and cancellations |
| What starts speech | Android recognizes a second hold. The app checks eligibility and captures. | The reader recognizes a second hold from measured samples and checks eligibility before capture. |
| What turns a page or starts over | The reader counts completed clicks. | Android confirms the end of a sequence. The reader binds a single tap to advance and three linked taps to reset. |

A press on a sleeping R1 wakes the device. Once the reader is awake, a short press prepares a page turn. When the next press starts, Android decides whether it continues that click. A continuation prevents shutdown and withdraws the pending page turn. A short second press is quiet. Holding it starts speech after a physical check. A fresh lone hold can still shut down a frozen reader if Android and the power input remain operational.

Ordinary reader bindings can change with an APK update. Changes to wake, shutdown, input routing or the physical sample schedule require a firmware update.

## Device-wide coordination

Keep one routing decision per physical press. Android's [input pipeline](https://source.android.com/docs/core/interaction/input) already routes ordinary input to the appropriate window. Keep touch and wheel handling there. Inside Primer, the exit slider has priority over the story, followed by the speech and narration gates. An interrupted sequence ends in cancellation. Never deliver the remaining release to a new screen or replay a rejected press as an Android shortcut.

Android owns the click duration and gap. The reader never recomputes them. For each short release the policy stores one pending press. The input thread can claim it for a continuation, or the policy handler can claim it for confirmation. Only one can succeed. Nothing in the app needs to run for Android to decide whether to arm the ten-second shutdown.

| Physical action in the same visit | Android event | Reader |
| --- | --- | --- |
| Press at 100 ms, release at 450 ms | `down=100` then `up` with `continueUntil=800` | Prepare a possible page turn. |
| Press again at 800 ms | `down=800`, `previousDown=100` shared by every phase of that press | Match the pending release, discard the page turn and wait for physical evidence. |
| Still holding at 1,250 ms | `held` with the same link, then periodic samples | Start listening if eligible. Release finishes speech. |
| Alternatively, no second press | `confirm` for the first press at about 850 ms if the key is up | Advance once if the original visit is still eligible. |

The wire action is `org.primer.book.SIDE_KEY_V2`. A fresh press has `previousDown=-1`. Every continuation names the immediately preceding down, including the third click. Only short releases carry a positive continuation deadline. See the [receiver contract](../haretic/increments/voice/STAGE5.md#receiver-contract). The earlier 1700 experiment omitted these fields. The target uses 1750 firmware. The reader also supports the earlier stage 4 relay.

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
| `onMultiTapConfirmed` | At the maximum count for a multi-tap, or on Android confirmation | A double does nothing. A triple starts a new story, including while waiting for an image. |
| `onLongPress` | First eligible physical sample at or beyond the threshold | Only one preceding tap can start speech. |
| `onHold` | Further physical samples | Renew listening while the second press continues. |
| `onVeryLongPress` | First sample reaching three seconds, once per hold | Available to future features. No action assigned. |
| `onLongPressUp` | A matching physical release | Finish a live second hold once. |
| `onCancel` | Active sequence interrupted, invalid or expired | Drop provisional work and discard speech. |

Only confirmed taps can buy pages. The 1750 policy allows a short press of up to 350 ms and a 1–350 ms gap. Android schedules confirmation 50 ms after the gap, about 400 ms after release. It rechecks the physical key and foreground session before sending. The app drops the pending click one second after the supplied deadline if confirmation never arrives. An app timeout can only cancel. Even a detector configured for single clicks alone waits for confirmation. The default triple confirms at the third short release and starts a one-second quiet period.

The maximum click count and hold thresholds are configurable. Physical samples start at 450 ms and repeat about once a second. Longer thresholds fire at the first qualifying sample. A late first sample after 800 ms cannot start a hold. After 2.5 seconds without a fresh sample, the detector cancels. The microphone also enforces its own deadline.

## Ownership and limits

- [Haretic policy](../haretic/increments/voice/STAGE5.md) handles wake, routing and a fresh ten-second power hold. A qualifying continuation cannot arm software shutdown. Releasing, waiting over 350 ms and holding again always starts a new sequence. Hardware reset behavior still needs a physical test.
- [ConnectedApplication](../android/app/src/connectedLab/java/org/primer/book/ConnectedApplication.kt) checks sender, package, lock, focus, narration and the exit slider. It converts the system broadcast to a `ButtonEvent` with a focus session and the physical down and event times. It cancels input on page changes, focus loss, navigation and protocol changes. The legacy stage 4 relay continues to use its own completed-click path. A raw event never goes through both recognizers.
- [VoiceApplication](../android/app/src/voiceLab/java/org/primer/book/VoiceApplication.kt) alone owns local capture. The physical press can outlast a canceled recording. Repeated screen taps during that press must never become paid page requests. See [voice behavior](PUSH_TO_TALK.md).
- A missing, mismatched or expired predecessor cannot start speech. A late confirmation cannot interrupt an active hold. A canceled physical press does not invalidate a newer down already in transit. Test the physical scan, focus transitions and delayed dispatch on hardware. The OS microphone privacy indicator remains enabled.

## Replay checks

```sh
source tooling/env.sh
android/gradlew -p android --offline :core:test :app:testConnectedLabUnitTest :speech:testDebugUnitTest
python3 -B -m unittest haretic.tests.test_raw_button -v
```

The tests replay physical times, stale callbacks, missing samples, page and focus changes, speech capture boundaries and system routing. They cannot establish a hardware hold limit, wake behavior or visible system overlays.
