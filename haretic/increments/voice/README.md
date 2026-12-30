# Stage 4 double press and hold

This guide describes the original classified relay. For later builds see
[stage 5 and V2](STAGE5.md), [stage 6 and configurable V3](STAGE6.md) or
[stage 7 and V4](../../../docs/BUTTON_GESTURES.md#primerlink-v4).
The [V4 patch](gestures.patch) applies on top of stage 6. It sends the
[policy snapshot](../../../contracts/primerlink-v4.json) with every event.
Use the [V4 policy tool](../../../tooling/device/GESTURE_POLICY.md) for timing,
hold assignments and optional system click claims.
Check the [hardware handoff](../../../docs/HARDWARE_SESSION.md) for the installed pair.

This optional lab patch adds gesture events to the [stage 3 services tree](../services/README.md).
The existing stage 3 image cannot emit them. The patch adds no recording,
permission, storage or network code. Keep the wheel UI disabled and the awake
short-press action set to do nothing, as in the [button increment](../button/README.md).

Apply `side-voice.patch` relative to `frameworks/base` after the verified
button and watchdog comparison on Haretic
`deae936a3562542ec9cdba9b676e2d9b4d480539`. Only PhoneWindowManager changes.
The watchdog leaves that file at the button revision. The patch observes
the same non-injected power input as the existing shutdown timer before
focused-window routing. The timer itself is unchanged. It still runs when
the display is asleep, outside the reader, or when speech has been canceled.

For reader events, both edges must come from the same internal, nonvirtual
`mtk-pmic-keys` or `mt6779-keypad` device and generation with scan code 116.
The display must be awake and unlocked with uninterrupted Primer window
focus. A focus transition or sleep invalidates queued input and cancels an
interrupted click sequence. Handler delays above 250 ms discard edges and late
starts. If input policy already saw a release, the timer skips recording even
when the release is still queued behind it. A single hold never starts speech.

## Receiver contract

Both actions target `org.primer.book` with registered-only foreground delivery
and shared sender identity. The lab receiver must check the system UID using
`getSentFromUid()` on API 34 or later and reject absent identity. The package
and action strings alone cannot authenticate a sender. Recheck reader focus,
session, lock task, page and local capture eligibility on receipt.

* `org.primer.book.SIDE_CLICK` retains long `down` and `up` uptime values for
  completed clicks lasting up to 350 ms, including the second and third.
* `org.primer.book.SIDE_VOICE` carries a string `phase` and three long uptime
  values in milliseconds. A voice pair uses `first` for the first click's
  release, `down` for the second press and `at` for the event. For a canceled
  click sequence, `first` is the last completed click's release and `down` is
  the interrupted press or -1 between presses.

| Phase | When | Receiver behavior |
| --- | --- | --- |
| down | Second down within 350 ms after exactly one click | Suspend the pending single immediately. Preserve click count. A short release sends only SIDE_CLICK. |
| start | Second down + 450 ms | Begin at most once for this pair. Keep an independent local timeout based on the original down. |
| finish | Matching release before 8,000 ms while listening | End once and accept at most one result. |
| cancel | Interrupted click sequence, release at 351–449 ms, missed start, loss of eligibility, invalid input or 8,000 ms cap | Clear pending clicks and discard the turn. Never wait for a release to stop capture. |

The third short click retains the existing one-second quiet period. A missing
release leaves the independent ten-second graceful shutdown deadline intact.

## Verification

From the repository root with JDK 17, run

```sh
source tooling/env.sh
python3 -m unittest haretic.tests.test_button_increment haretic.tests.test_voice_increment -v
```

The host tests compile the patched methods and input hook with Java doubles.
A separate test applies both patches to the cached, hash-checked policy source.
A skipped source test leaves patch compatibility unverified.

No services build or image is produced by these tests. Preserve the pinned
stage 3 comparison and build this delta separately. Before deployment, verify
the new services DEX, profile, preoptimization, image and recovery path using
the [increment checks](../README.md). Existing build and package checks pin
the earlier stages. A new reviewed set of inputs is required. On the R1,
verify actual button edges and repeats, sender identity and delivery timing,
wake-only behavior, keyguard, focus changes, triple-click reset, microphone closure
and uninterrupted shutdown with no update or data write in progress.

## API 37 integration check

The pinned PhoneWindowManager already imports BroadcastOptions, SystemClock
and InputDevice, and uses the four-argument Context.sendBroadcastAsUser overload.
A local `dexdump -d -n` inspection of the archived R1 framework.jar
(`4fcd1fbe5a12f83ce38cfb73346fa80f35e1cd3c2cad5ccf03ff38f516a6a31f`)
confirmed public platform methods for input lookup, generation, name, virtual
and external flags, scan code and the Bundle overload. The platform includes
methods outside the public app SDK. BroadcastOptions.setShareIdentityEnabled
sets bit 0x10. The stage 3 services.jar
(`264d1c2a06c03aa6847c8c95df1fa730f13f9d2ec2a9bd8c57947a0e858bff9c`)
reads the option into BroadcastRecord.shareIdentity and passes callingUid
through the broadcast queue when enabled. BroadcastReceiver.getSentFromUid
reads the pending result. The [hardware record](../../../docs/HARDWARE_SESSION.md) covers the earlier stage 4 installation and subsequent [1750 boot](../../../docs/HARDWARE_SESSION.md#stage-5-linked-side-button-update). Static checks alone cannot prove physical button delivery. See the [optional fourth comparison](../services/README.md#optional-fourth-comparison-for-a-supervised-voice-trial).
