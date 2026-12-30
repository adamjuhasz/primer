# R1 handoff

## Current supervised unit · 2026-12-30 UTC

The R1 runs [1750-primerlink and voiceLab](#stage-5-linked-side-button-update). It booted into the focused, locked book with the watchdog running, Wi-Fi validated, local speech ready and the new receiver registered. See the [controls guide](R1_CONTROLS.md) for automatic reading, pausing and voice. The automated update did not exercise physical gestures. Keep the second press under eight seconds during supervised trials.

- Firmware `.local/increments/base5-linked/haretic-20261229-1750-primerlink-r1_bvN.tar.xz`. Archive SHA-256 `8a6efce0ff1ab35bfbcd4db47ba2d3a5a1eda276d603ea44b5462ed25f053940`. Boot metadata digest `577a6dcd690b2b063a3df09bdc978b3d3ec2bffa1bd55d6d805dfadb3314db72`. The Android version property still reports the upstream nightly. Verify the metadata and four active roots before servicing.
- Reader [compatible with V2 and V3](#stage-6-preflight) `.local/flash0200/candidate.apk` SHA-256 `111e771c07ae7833ecf5b9adc5ed7f8d0d6f1a29c32fa21dbf5fc4662ea8a9a8`. The current reader also supports stage 4. Older readers may misread the sheet archive.
- Supervised development build. The launcher exit has no PIN. The reader prepares one paid set ahead. After the eighth narration it waits for a tap or click. Turn the wheel during narration to pause after that page.

### Safeguards and recovery

Verify the exact device, authenticated USB transport, unlocked state, slot A, boot metadata, four active roots and saved storage identity before servicing. Check the reader signer, owner, lock, archive, pending requests and receipts. Wait for generation to finish. Require stable USB power and Mac AC, sufficient battery, a verified fallback and a fresh one-use marker. Stop on any mismatch, ambiguity or failed read. Never repeat an uncertain write or disconnect during installation. See [installation checks](INSTALL_VALIDATION.md) and [recovery limits](RECOVERY.md).

- **1000 predecessor.** The stage 4 archive in `.local/increments/base4/` has SHA-256 `8850e53513fe620d04d88f842dc74c7e6f297fadba1644ad25a632150d7bca7d` and boot metadata digest `1438c15c17fa23c618d2fdcb69e0d0062a5c0984fe0e630c0dc1e37424403367`. The earlier caption APK `.local/voice-build/caption.apk` has SHA-256 `d700d3c033fd232989664b527282493460a97ccac7219305c32188b7a2fcf29f`. Neither is a direct rollback from the current pair.
- **1800 forward return.** The stock installer requires a newer version. The [reviewed return](../haretic/increments/voice/RETURN.md) restores stage 4 filesystems with new boot metadata and leaves the compatible current reader in place. The archive in `.local/raw-build/rollback/` has SHA-256 `9b978b3cd8f605cbdef09a1fa19fa45d214990b7fda4e85f254f20a58df12389` and boot metadata digest `45b088ecf4f9fca7933f6e3ac2eb3541877cc538d211367ddee0baefcd51a52b`. The host rehearsal passed. Physical return requires working installer access and remains untested.
- **Quarantined build.** The integrated 012447 image failed its first system mount because it requested forward error correction absent from the kernel. Do not install it. A clean reinstall erases reader data, credentials and enrollment.

## Stage 6 preflight

2026-12-30 UTC · **REAL_R1** · Before servicing, the Mac ran the guarded reader preflight on the same physical USB R1, transport 219. It checked slot A, boot 17, the 1750 boot digest, all four active roots, services, installed APK, replacement signer, permissions, owner, lock, original story and receipts. The microphone was idle and the camera parked. No global button layout was stored. The legacy firmware correctly lacked the V3 policy field. The Mac woke the sleeping unit using `adb -t 219 shell input keyevent KEYCODE_WAKEUP` after the identity and lock checks. The live receiver parser matched the installed V2 action after wake. No layout write or speech capture. Private scripts and logs are under `.local/flash0200/`.

The second guarded preflight passed at 02:16:29 UTC. The same unit received the compatible voiceLab reader at 02:16:45. The existing test owner was removed briefly and restored. The previous signed APK remains under `.local/refactor-final/candidate.apk` with SHA-256 `5e50a670ff8d35f5eb561e97ab58d7f502c54d7df5d750245ace7ad5b165055d`. These commands document this session.

```sh
adb -t 219 shell dpm remove-active-admin --user 0 org.primer.book/org.primer.policy.PrimerAdmin
adb -t 219 install --no-incremental -r -t .local/flash0200/candidate.apk
adb -t 219 shell dpm set-device-owner --user 0 org.primer.book/org.primer.policy.PrimerAdmin
```

At 02:17:14 UTC, readback matched the replacement. Both receivers were registered. The same firmware, boot, owner, focused lock, Home, heartbeat, local speech readiness, saved story, twelve visible pages, draft and charge totals passed. On 1750, the Mac tool detected the V3 listener and then rejected the missing Android policy field. No new gesture is inferred from listener registration alone.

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
