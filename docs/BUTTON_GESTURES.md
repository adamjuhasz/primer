# Side-button gestures in the reader

For the controls a family can use, see [Using Primer](R1_CONTROLS.md). This page describes the **stage 5** interface. The last verified R1 runs stage 4 and still requires releasing the second press before eight seconds.

## Which layer decides?

The OS code is Primer's small patch inside Android's `PhoneWindowManager` in `system_server`. There is no separate background recognizer. The app uses its own Kotlin detector. The two communicate in one direction. The OS delivers events and never waits for an answer from the reader.

| Responsibility | Stage 4 on the test R1 | Stage 5 build |
| --- | --- | --- |
| Wake and shutdown | Android handles wake and arms shutdown on a ten-second hold, even during speech. | Android handles wake and reserves shutdown for a fresh hold. |
| What the reader receives | Completed clicks and preclassified speech events from Android | Down, physical hold samples, up or cancel |
| What starts speech | Android recognizes a second hold. The app checks eligibility and captures. | The reader recognizes a second hold from measured samples and checks eligibility before capture. |
| What turns a page or starts over | The reader counts completed clicks. | The reader confirms gestures directly from button events. |

For example, on stage 5 a first press wakes a sleeping R1 and produces no app event. Once awake and settled, a short click starts the reader's provisional page turn. A second down in the same focus session on the same input within 350 ms has two independent effects. Android skips its shutdown timer and the reader withdraws the page turn. Releasing quickly gives a quiet double. Continuing to hold gives speech after physical confirmation. A fresh lone hold still shuts down if the app is frozen, provided Android and the power input remain operational.

Ordinary reader bindings can change with an APK update. Changes to wake, shutdown, input routing or the physical sample schedule require a firmware update.

## Device-wide coordination

Keep one routing decision per physical press. Android's [input pipeline](https://source.android.com/docs/core/interaction/input) already routes ordinary input to the appropriate window. Keep touch and wheel handling there. Inside Primer, the exit slider has priority over the story, followed by the speech and narration gates. An interrupted sequence ends in cancellation. Never deliver the remaining release to a new screen or replay a rejected press as an Android shortcut.

Stage 5 makes a small timing check in both processes. The OS must decide immediately whether shutdown is armed even when the app is unresponsive. The reader needs a consistent interval to group clicks. Host tests cover both sides of 350 ms. If the protocol needs to evolve, have Android attach the preceding qualifying press's down time to a continuation and require a local match before starting speech. That would let the OS be the sole authority on the shutdown exemption. This extra field is a design option for later firmware and is absent from the 1700 package.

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
| `onDown` | A fresh down. `detector.tapCount` counts preceding short taps. | A second down immediately cancels the possible single and marks the physical interval for touch handling. |
| `onSingleTapUp` | First short release | Capture the current page and arm the speech gate if eligible. The microphone stays closed. |
| `onSingleTapConfirmed` | No continuation reached the detector by the deadline | Advance only if the same visit is eligible. |
| `onMultiTap` | Second or subsequent short release | A short second press disarms speech. |
| `onMultiTapConfirmed` | At maximum count, or after the continuation deadline | A double does nothing. A triple starts a new story, including while waiting for an image. |
| `onLongPress` | First eligible physical sample at or beyond the threshold | Only one preceding tap can start speech. |
| `onHold` | Further physical samples | Renew listening while the second press continues. |
| `onVeryLongPress` | First sample reaching three seconds, once per hold | Available to future features. No action assigned. |
| `onLongPressUp` | A matching physical release | Finish a live second hold once. |
| `onCancel` | Active sequence interrupted, invalid or expired | Drop provisional work and discard speech. |

Only confirmed taps can buy pages. The first release starts a 750 ms wait, comprising the 350 ms continuation gap, 350 ms delivery allowance and 50 ms scheduling margin. Three releases confirm immediately and start a one-second quiet period. The maximum click count and hold thresholds are configurable. Short presses and gaps cannot be configured beyond the OS shutdown exemption. Physical samples start at 450 ms and repeat about once a second. Longer thresholds fire at the first qualifying sample, so timing is approximate. A late first sample after 800 ms cannot start a hold. After 2.5 seconds without a fresh sample, the detector cancels. The microphone also enforces its own deadline.

## Ownership and limits

- [Haretic policy](../haretic/increments/voice/STAGE5.md) handles wake, routing and a fresh ten-second power hold. A qualifying continuation cannot arm software shutdown. Releasing, waiting over 350 ms and holding again always starts a new sequence. Hardware reset behavior still needs a physical test.
- [ConnectedApplication](../android/app/src/connectedLab/java/org/primer/book/ConnectedApplication.kt) checks sender, package, lock, focus, narration and the exit slider. It converts the system broadcast to a `ButtonEvent` with a focus session and the physical down and event times. It cancels input on page changes, focus loss, navigation and protocol changes. The legacy stage 4 relay continues to use its own completed-click path. A raw event never goes through both recognizers.
- [VoiceApplication](../android/app/src/voiceLab/java/org/primer/book/VoiceApplication.kt) alone owns local capture. The physical press can outlast a canceled recording. Repeated screen taps during that press must never become paid page requests. See [voice behavior](PUSH_TO_TALK.md).
- A missing second down is indistinguishable from a single until another event arrives. A long system-handler stall can delay cancellation past single confirmation. Test under load before relying on this path. The OS microphone privacy indicator remains enabled.

## Replay checks

```sh
source tooling/env.sh
android/gradlew -p android --offline :core:test :app:testConnectedLabUnitTest :speech:testDebugUnitTest
python3 -B -m unittest haretic.tests.test_raw_button -v
```

The tests replay physical times, stale callbacks, missing samples, page and focus changes, speech capture boundaries and system routing. They cannot establish a hardware hold limit, wake behavior or visible system overlays.
