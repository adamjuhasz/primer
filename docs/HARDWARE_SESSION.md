# R1 handoff

## Current supervised unit · 2026-12-30 UTC

The R1 runs [0410-primergesture and voiceLab](#stage-7-gesture-policy-update) with PrimerLink V4 on slot A, boot 19. The [live gesture policy](../tooling/device/GESTURE_POLICY.md) is at its compiled defaults with no stored override. In the awake, locked book, hold to speak or click once and start a ten-second hold within 350 ms to power off. Wake with a quick press and release first. A ten-second hold started asleep or outside Primer in a known other window still powers off directly. See the [controls guide](R1_CONTROLS.md). All 17 fields were changed, checked and reset on this R1. A separate replay used synthetic events. Physical button timing remains untested.

- Firmware `.local/increments/base7-gestures/haretic-20261230-0410-primergesture-r1_bvN.tar.xz`. Archive SHA-256 `b8d3f9663f992b8f3295c7901cfdbecccbdce69353649aa660026bcd6281c782`. Boot metadata digest `1bba8f8a9cb44a05edfa7e0b5865fbd6d61843af2c851c9ad113dfaf380cb218`. The Android version property still reports the upstream nightly. Verify the metadata and four active roots before servicing.
- Reader [compatible with V2, V3 and V4](#stage-7-reader-update) `.local/flash0410/candidate.apk` SHA-256 `192387aee29ba3315e3c27939929d47e13959415877f5bcc2d7d64a6f981cffa`. The current reader also supports stage 4. Older readers may misread the sheet archive.
- Supervised development build. The launcher exit has no PIN. The reader prepares one paid set ahead. After the eighth narration it waits for a tap or click. Turn the wheel during narration to pause after that page.

### Safeguards and recovery

Verify the exact device, authenticated USB transport, unlocked state, slot A, boot metadata, four active roots and saved storage identity before servicing. Check the reader signer, owner, lock, archive, pending requests and receipts. Wait for generation to finish. Require stable USB power and Mac AC, sufficient battery, a verified fallback and a fresh one-use marker. Stop on any mismatch, ambiguity or failed read. Never repeat an uncertain write or disconnect during installation. See [installation checks](INSTALL_VALIDATION.md) and [recovery limits](RECOVERY.md).

- **0200 predecessor.** The [prior boot](#stage-6-configurable-side-button-update) used the archive in `.local/increments/base6-hold/` with SHA-256 `38c7362ec9edfbcccc8aafa80ae7186d042a0b668df22f81b05f3e6b7ee2ab9b` and boot metadata digest `ffc1123f53c587123a4c7c4cce379ede49f24e24dc472c9d3dbc0f04ea3de0af`. Neither this package nor 0210 can update 0410.
- **0420 forward return.** The stock installer requires a newer version. The [verified return](../haretic/increments/voice/STAGE7.md#build-record) restores the stage 6 filesystems with new boot metadata and keeps the compatible reader. Archive `.local/increments/return7/haretic-20261230-0420-primerhold-r1_bvN.tar.xz` has SHA-256 `9f99993ec20a136cb5a7084e5f6bf8073754d2df61be00201a382f7435d18231` and boot metadata digest `83ede3fb1768e316b7ce6df27b9df3f60942e00871adfd8b7b45de85094df484`. The host rehearsal passed. Physical return requires working installer access and remains untested.
- **Quarantined build.** The integrated 012447 image failed its first system mount because it requested forward error correction absent from the kernel. Do not install it. A clean reinstall erases reader data, credentials and enrollment.

## Stage 7 reader update

2026-12-30 UTC · **REAL_R1** · At 03:23:54 UTC the existing USB R1 on transport 220 matched the recorded slot A, 0200 boot 18, four active roots, owner, locked Home, services, APK, story, draft and receipts. The guard verified Mac AC, battery, an idle microphone, parked camera, original package, matching signer, test-only flag, unchanged permissions and the retained prior reader. The stage 6 default was active. No V4 policy was stored. Only the authorized R1 was connected.

```sh
source .local/flash0410/env
"$py" -IBu .local/flash0200/run.py post 220
"$py" -IBu "$d/reader.py" pre 220
"$py" -IBu "$d/reader.py" apply 220
"$py" -IBu "$d/test-settings.py" legacy
```

The guard woke the screen as needed, briefly removed and restored the test owner and checked the installed bytes. These commands document the single app change. Do not replay a previous transport or an apply marker.

```sh
adb -t 220 shell dpm remove-active-admin --user 0 org.primer.book/org.primer.policy.PrimerAdmin
adb -t 220 install --no-incremental -r -t .local/flash0410/candidate.apk
adb -t 220 shell dpm set-device-owner --user 0 org.primer.book/org.primer.policy.PrimerAdmin
```

At 03:27:18 UTC the new voiceLab APK matched SHA-256 `192387aee29ba3315e3c27939929d47e13959415877f5bcc2d7d64a6f981cffa` on the R1. Owner, lock, focus, Home, watchdog, both live receivers, local speech readiness, twelve visible pages, draft and receipts matched. The previous APK in `.local/flash0200/candidate.apk` has SHA-256 `111e771c07ae7833ecf5b9adc5ed7f8d0d6f1a29c32fa21dbf5fc4662ea8a9a8`. It only understands the older firmware. The V4 settings tool rejected the missing firmware observer on 0200 and left the settings unchanged. Logs are in `.local/flash0410/`.

## Stage 7 gesture policy update

2026-12-30 UTC · **HOST PASS** · The [0410 package and 0420 return](../haretic/increments/voice/STAGE7.md#build-record) passed the stock Haretic 1.0.1 installer rehearsal on temporary storage. Both 16-operation updates passed protected-region checks and readback. The sequence was 0200 → 0410 → 0420. The final four filesystems matched 0200. Logs in `.local/gesture-build/`.

**REAL_R1 preflight** · The Mac verified both archives, manifests, all six payload hashes and update eligibility. At 04:14:17 UTC the first preflight stopped before shutdown. The R1 was asleep and locked. The reader registers its button receiver only while resumed. The revised guard checked identity, locked Home, firmware and the archived story before waking with `adb -t 220 shell input keyevent KEYCODE_WAKEUP`. The live receiver and heartbeat checks then passed. At 04:14:52 UTC the preflight also verified AC power, battery, USB backend, pinned installer, rehearsal and the saved same-unit rabbitOS recovery archive. This archive does not back up the current reader data.

The following commands record a single session, with the installer environment loaded inside the keep-awake shell. Transport IDs and one-use markers must never be reused.

```sh
source .local/flash0410/env
"$py" -IBu "$d/check.py" return
"$py" -IBu "$d/check.py" gestures
"$py" -IBu "$d/run.py" check 220
"$py" -IBu "$d/run.py" update 220
```

At 04:15:38 UTC the guard rechecked the same unit, both packages, the APK, both receivers, default V3 layout, absent V4 setting and unchanged pre-swap story and receipts. It saved the one-use marker and issued `adb -t 220 shell reboot -p`. In installer mode the storage CID, capacity, unlocked Haretic slot A, 0200 metadata, both LK copies, DTBO, logo and update plan matched. Haretic 1.0.1 `Session.install(pkg, 'update')` rewrites both LK copies with the identical upstream payload and skips preloader, userdata, metadata and md_udc. No fastboot command or clean install.

**REAL_R1 PASS for installation.** At 04:25:55 UTC the installer finished transfer and readback of 5,126,975,322 bytes and requested restart. The same R1 returned on USB 221 at 04:26:46 with the expected 0410 boot metadata. Android completed boot at 04:27:04. At 04:27:12 the reader was locked with local speech ready. The guard verified boot 19 on slot A, four active roots, services and profile, reader hash, sole owner, Home, focus, watchdog, live V4 receiver, authenticated USB and validated Wi-Fi. Brightness was 255 in manual mode, sleep timeout 60 seconds, wheel routing 0, awake short power 0 and both SOS and double-camera shortcuts disabled. The battery was at 93% and 26.7 °C. No crashes appeared in the checked buffer.

```sh
source .local/flash0410/env
"$py" -IBu "$d/verify_boot.py"
"$py" -IBu "$d/test-settings.py"
"$py" -IBu "$d/replay.py"
"$py" -IBu "$d/run.py" post 221
```

**REAL_R1 PASS for configuration.** The [Mac tool](../tooling/device/GESTURE_POLICY.md) rejected five invalid configurations before writing. The test applied `timings.json` (all 13 timings, speech on press 2, power on 3, sleep on triple release), then `prefix.json` (default timing and holds, consume the double-click). Each write used `adb -t 221 shell settings put global primer_side_button_policy` with the validated policy as one value. Both storage and the live window policy matched. At 04:28:57 UTC the verified reset via `settings delete global primer_side_button_policy` left no override and all 17 original defaults on the same boot and reader process. Logs and both exact test configurations are private under `.local/flash0410/`.

**REAL_R1 with synthetic events.** The guard checked the USB identity and confirmed the default policy before running the [replay](../tooling/reader_host/README.md). It used `adb -t 221 push` for a temporary JAR at `/data/local/tmp/primer-v4-63f3f4f3955d.jar`, verified SHA-256 `63f3f4f3955dcc28f9de131ceed6463f9dfe1e412b22040e7bfb4e237064accb`, applied `chmod 400` and ran `app_process /system/bin org.primer.book.DeviceGestureReplay` with that classpath and the [fixture rows](../android/app/src/testConnectedLab/resources/side-button-v4.events) as arguments. The standalone reader code received Android parcels and produced `cancel,reset,start,finish,cancel`. The guard rechecked the hash, removed the JAR and confirmed absence at 04:29:11 UTC. The final check at 04:29:21 verified the same firmware, locked reader, 12 visible pages, story, draft and receipts. No mic capture or paid generation.

**NOT_RUN** · Physical side-key timing, actual sleep or shutdown by gesture, live dictation and physical 0420 recovery. The standalone replay does not exercise the hardware scan or send broadcasts into the running book. See the [remaining checks](R1_CONTROLS.md#remaining-checks).

## Stage 6 preflight

2026-12-30 UTC · **REAL_R1** · Before servicing, the Mac ran the guarded reader preflight on the same physical USB R1, transport 219. It checked slot A, boot 17, the 1750 boot digest, all four active roots, services, installed APK, replacement signer, permissions, owner, lock, original story and receipts. The microphone was idle and the camera parked. No global button layout was stored. The legacy firmware correctly lacked the V3 policy field. The Mac woke the sleeping unit using `adb -t 219 shell input keyevent KEYCODE_WAKEUP` after the identity and lock checks. The live receiver parser matched the installed V2 action after wake. No layout write or speech capture. Private scripts and logs are under `.local/flash0200/`.

The second guarded preflight passed at 02:16:29 UTC. The same unit received the compatible voiceLab reader at 02:16:45. The existing test owner was removed briefly and restored. The previous signed APK remains under `.local/refactor-final/candidate.apk` with SHA-256 `5e50a670ff8d35f5eb561e97ab58d7f502c54d7df5d750245ace7ad5b165055d`. These commands document this session.

```sh
adb -t 219 shell dpm remove-active-admin --user 0 org.primer.book/org.primer.policy.PrimerAdmin
adb -t 219 install --no-incremental -r -t .local/flash0200/candidate.apk
adb -t 219 shell dpm set-device-owner --user 0 org.primer.book/org.primer.policy.PrimerAdmin
```

At 02:17:14 UTC, readback matched the replacement. Both receivers were registered. The same firmware, boot, owner, focused lock, Home, heartbeat, local speech readiness, saved story, twelve visible pages, draft and charge totals passed. On 1750, the Mac tool detected the V3 listener and then rejected the missing Android policy field. No new gesture is inferred from listener registration alone.

## Stage 6 configurable side button update

2026-12-30 UTC · The [package record](../haretic/increments/voice/STAGE6.md#0200-build--2026-12-30-utc) pins the update, the newer 0210 package for returning to the previous filesystem and both boot metadata digests. The original 1800 return predates 0200. Rehearsal on simulated storage passed both updates. The private Mac session unpacked each archive separately and checked all six payloads against independent pins. These commands document the verified session only. Do not reuse a transport or a one-use marker.

```sh
source .local/flash0200/env
"$py" -IBu "$d/check.py" return
"$py" -IBu "$d/check.py" hold
"$py" -IBu "$d/run.py" check 219
caffeinate -i bash -c 'source .local/flash0200/env; "$py" -IBu "$d/run.py" check 219; "$py" -IBu "$d/run.py" update 219'
```

**REAL_R1** · The same unit reported slot A, boot 17, USB power, 94% battery and 23.1 °C. At 02:58:33 UTC the guard confirmed authenticated USB, four partition roots, 1750 services and profile, package and signer, owner, Home, lock, camera park, idle microphone, twelve visible pages, story, draft and receipts. It also checked Mac power, libusb, installer hashes, the original recovery archive and the rehearsal. The private logs are under `.local/flash0200/`.

The first launch stopped in the preflight. Running `caffeinate` after loading the installer environment removed its dynamic library search path, so the USB backend was unavailable. The guard stopped before creating the shutdown marker. A read-only comparison reproduced the missing backend and verified it loaded when the shell sourced the environment inside `caffeinate`. The corrected invocation repeated the entire preflight. No device write or shutdown was retried.

At 02:59:38 UTC the corrected guard passed. At 03:00:03 it reverified both packages and the idle reader. A one-use marker preceded `adb -t 219 shell reboot -p`. One R1 entered installer mode. Storage CID and capacity matched the saved recovery archive. The active 1750 metadata, unlocked Haretic on slot A, both LK copies, DTBO, logo and all 16 planned operations matched before the first write.

The guard invoked stock Haretic 1.0.1 `Session.install(pkg, 'update')`. The plan rewrites both LK copies with unchanged Haretic bytes and omits preloader, userdata, metadata and md_udc. The app was already installed. No clean install or fastboot command.

**REAL_R1 PASS for installation.** At 03:10:22 UTC the installer completed 5,126,975,322 of 5,126,975,322 combined transfer and readback bytes and requested restart. At 03:11:13 the same R1 reappeared on USB 220 with the expected 0200 boot metadata. Android completed boot at 03:11:34 and the book was locked with local speech ready at 03:11:40. On boot 18 the guard matched slot A, all four active roots, services, profile and reader hashes, owner, Home, story, draft and receipts. Confirmed a focused reader, watchdog, V3 receiver, validated Wi-Fi, brightness 255, 60-second timeout, wheel routing and disabled SOS and camera shortcuts. No crash signals appeared in the checked buffer. The battery reported 93% and 26.5 °C.

```sh
source .local/flash0200/env
"$py" -IBu "$d/verify_boot.py"
"$py" -IBu "$d/layout-check.py"
"$py" -IBu "$d/run.py" post 220
```

**REAL_R1 PASS for configuration.** The private wrapper used [button_layout.py](../tooling/device/BUTTON_LAYOUT.md) with the saved unit identity and independently pinned 0200 boot digest. It read the default, applied `{"layout":"click_hold_to_talk"}` and reset the setting. The underlying commands used transport 220.

```sh
adb -t 220 shell settings put global primer_side_button_layout click_hold_to_talk
adb -t 220 shell settings delete global primer_side_button_layout
```

Both the stored value and Android's `mPrimerSideButtonLayout` changed as expected in one boot. The final value is absent with `hold_to_talk` effective. At 03:12:44 UTC the final readback again matched firmware, reader, owner lock and ledger, with the camera closed and the microphone idle. No live inference, microphone capture, simulated side key or physical shutdown test. A human still needs to check [physical gestures](R1_CONTROLS.md#remaining-checks). The double-click cancellation cases ran on the host. No system double-click shortcut was enabled.

## Reader architecture and compatibility update

2026-12-30 UTC · **REAL_R1** · The supervised R1 stayed on 1750-primerlink, slot A, boot 17, user 0 throughout. Only the removable voiceLab app changed. The original Keep going APK `.local/docs-audit/keep-going.apk` (SHA-256 `ec7ca287d95b2be419cfb1ebf480dcb422273a59d60e5d49a5f8f189f418c656`) remains available for rollback. No firmware writes, reboot, new credentials, live inference or microphone capture.

The original reader first passed a locked-screen and heartbeat check. The guard recorded only hashes of the illustrated page and slider. The first update at 01:38 UTC installed `.local/refactor/candidate.apk` (SHA-256 `593526d7d85121482ea2b65b83f29459d918912a16ffe1590a4e0f73ed2b834f`). A real slider drag produced dozens of identical playback interrupts in the 128-entry history. The final build groups consecutive interrupt signals within 500 ms while preserving every input decision. The second update passed readback at 01:44 UTC.

The private guards ran `pre 219` and `apply 219` once per APK. Each verified the pinned USB identity, Mac power, services, four active roots, battery, owner, Home, lock, app, signer, permissions, idle microphone, camera park, archive, receipts and rollback artifact. They performed this sequence first with the architecture update and then with the final APK in the inventory. The device briefly leaves lock task while replacing the test owner. The guard restores management and the focused reader on completion or failure. These are historical transport IDs and commands.

```sh
adb -t 219 shell dpm remove-active-admin --user 0 org.primer.book/org.primer.policy.PrimerAdmin
adb -t 219 install --no-incremental -r -t "$verified_apk"
adb -t 219 shell dpm set-device-owner --user 0 org.primer.book/org.primer.policy.PrimerAdmin
```

Both updates restored the same owner, locked Home, V2 listener, heartbeat, speech readiness and 60-second screen timeout. The same story, twelve visible pages, unpublished draft and receipt totals remained intact. No rollback was needed. See [host tests](STATUS.md#reader-checks) for the simulated archive downgrade.

### Reader checks on the R1

The Mac used individually guarded `adb -t 219 shell input` commands. A first `swipe 39 243 438 383 450` revealed the slider. It timed out to exactly the pre-update picture. A second trial followed the first swipe with `swipe 93 501 398 555 450`. The launcher gained focus with no reader task or bound heartbeat. The owner remained installed. The Mac invoked the launcher's Primer entry with `am start -W --user 0 -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -n org.primer.book/.ReturnToPrimerActivity`. The reader returned as a visible HOME task with HomeActivity at its root, BookActivity resumed, lock task LOCKED and an advancing heartbeat.

One probe expected a full component name in the task header. This build prints the app UID and package there and lists the component in the root activity record. The corrected probe checked both. Two samples crossed the normal sleep deadline and stopped on lost focus. A digest comparison also exposed a small difference between the first narrated still and the wake redraw. After `keyevent KEYCODE_SLEEP` and `keyevent KEYCODE_WAKEUP`, 164 of 1,228,800 color-channel values differed by one level from the first still. Matching wake states produced byte-identical pictures and sliders across APKs. The comparison used in-memory captures. No screenshot was saved.

At 01:45 UTC the final APK repeated the exit, return, sleep and wake checks. `adb -t 219 shell input keyevent KEYCODE_DPAD_DOWN` at the newest visible picture followed the wheel route and left the prepared draft hidden. The screen matched the original page, the charge ledger was unchanged and the heartbeat advanced. The [replay command](../tooling/reader_host/README.md#replay-a-supervised-reader-trace) accepted all 23 records and reproduced the forward decision. These are injected inputs on hardware. The wheel mechanism and physical side key still need a person.

At 01:47 UTC, a guarded `KEYCODE_DPAD_UP` followed by `KEYCODE_DPAD_DOWN` after narration browsed one saved page back and forward. The host first checked the starting frame against the current published parent in memory. Each direction produced one tear and one visible page. The app recorded 1,002 ms and 996 ms from TEAR to IDLE, then audio start after 40 ms and 33 ms. Both stored clips completed without an automatic turn or refill. These are application callbacks, not touch-to-photon or audible latency measurements. The final screen matched the starting hash and the heartbeat and ledger checks passed. Host replay verified 39 events and all three decisions. Private probes, hashes and results are under `.local/refactor/` and `.local/refactor-final/`.

## Keep going reader update

2026-12-30 00:52 UTC · **REAL_R1 PASS for installation and lock.** On the same verified unit, USB 219, user 0, boot 17, the Mac checked the firmware, four roots, services, current APK, same signer, TEST_ONLY flag, unchanged permissions, owner, focus, battery, camera, idle mic and charge records. The prior reader remains at `.local/flash1750/reader.apk`, SHA-256 `3195f58ccd324f9c69c13b4cb97501ffd025e789f41fcdb9d39f012aada8868a`. It supports the same archive but lacks the new playback stop.

The private guard ran `reader.py pre 219` followed by `reader.py apply 219` from the checkout using the local installer Python environment. It wakes a sleeping reader before the swap. These are the recorded update commands. Transport IDs are session specific.

```sh
adb -t 219 shell dpm remove-active-admin --user 0 org.primer.book/org.primer.policy.PrimerAdmin
adb -t 219 install --no-incremental -r -t .local/docs-audit/keep-going.apk
adb -t 219 shell dpm set-device-owner --user 0 org.primer.book/org.primer.policy.PrimerAdmin
```

At 00:52:29 UTC, readback matched the new APK. The owner, persistent Home, locked foreground reader, heartbeat, V2 receiver, microphone grant and idle state, camera park and 60-second timeout passed. The saved story, twelve pages, draft and charge ledger matched. No reboot, firmware write or paid request. Private logs are in `.local/docs-audit/`. A full eight-page playback on this R1 remains untested. See the [host checks](STATUS.md#reader-checks).

## Stage 5 linked side button update

2026-12-30 UTC · One supervised USB R1. These commands document this session. The private wrappers reject another transport, a changed build and reused apply markers. Do not replay them. The [firmware record](../haretic/increments/voice/STAGE5.md) and [forward return](../haretic/increments/voice/RETURN.md) pin the installer packages.

- The R1 started on 1000-primervoice, boot count 16 and slot A, USB transport 218. Verified the saved unit identity, unlocked state, four verified partition roots, services and profile, authenticated shell, single user with no accounts, camera parked, no active microphone, owner and locked Home. The device was asleep at 93%, 21.3 °C and on USB power. The Mac was on AC. Twelve visible pages and a saved draft were present with no pending generation.
- Rechecked the matching original recovery archive and its storage record, the pinned Haretic 1.0.1 source modules, libusb backend and the file-backed rehearsal. Independently extracted and rehashed all six payloads in both the 1750 and 1800 packages. The preflight parser initially read Android's summary column name as the first status field. Removing the column prefix resolved the read-only failure before any change.
- The new voiceLab supports both relays. Verified the current and replacement test APK hashes, test-only flag, same signing certificate, internet and audio permissions. The replacement used the same app ID with data retained. After restoring the owner, the microphone permission, local speech readiness, story, draft pointer, billing and speech receipts matched. No new idea or page was requested.

The private session used the local Android environment and pinned Haretic libraries. The APK guard used the following commands through the verified transport. It checked for the existing Home task before considering a launch.

```sh
adb -t 218 shell input keyevent KEYCODE_WAKEUP
adb -t 218 shell dpm remove-active-admin --user 0 org.primer.book/org.primer.policy.PrimerAdmin
adb -t 218 install --no-incremental -r -t .local/flash1750/reader.apk
adb -t 218 shell dpm set-device-owner --user 0 org.primer.book/org.primer.policy.PrimerAdmin
```

The guarded firmware run rechecked both packages, the R1 and the ledger. It recorded a one-use marker, used `adb -t 218 shell reboot -p` and waited for one installer connection. It verified the storage CID and capacity against the backup, the exact active metadata, slot A, unlocked Haretic, both original LK payloads, logo, DTBO and the expected 16 operations. It invoked stock Haretic 1.0.1's `Session.install(pkg, 'update')`. The update rewrites both LK copies with unchanged payloads and omits preloader, userdata, metadata and md_udc. No clean install or fastboot writes.

- REAL_R1 PASS. The one-shot marker was saved at 00:22:33 UTC. At 00:32:47 the installer completed 5,126,975,322 / 5,126,975,322 bytes of write and readback work and requested a restart. The same unit reappeared over authenticated USB 219 at 00:33:39. Boot completed on slot A at 00:33:58. The boot counter advanced once from 16 to 17. The boot identity was unchanged through the final checks. No user intervention.
- Verified boot metadata and all four active roots, the stage 5 services JAR and profile, the replacement APK, owner, locked Home and focused BookActivity. The reader heartbeat service was present and the V2 action was registered. The speech model was ready with the microphone idle. The app's saved-key flag remained set. The original 12 visible pages, cached draft pointer and receipt totals matched. Wi-Fi validated. Brightness 255, manual mode, 60-second idle timeout, wheel UI 0, awake short power 0, camera double press disabled and five-press SOS disabled. The sampled Android crash buffer showed no fatal signals. Battery 93%, 25.1 °C. No paid page or audio capture used for verification.
- Remaining checks include real clicks and speech across the old timeout, wheel detents, orderly lone hold shutdown, visible playback and long-run recovery. Registration cannot prove delivery of a physical press. The earlier offscreen shader measurement is separate. No physical return attempted.
