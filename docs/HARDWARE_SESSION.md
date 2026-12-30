# R1 handoff

## Current supervised unit · 2026-12-30 UTC

The R1 runs [1750-primerlink and voiceLab](#stage-5-linked-side-button-update). It booted into the focused, locked book with the watchdog running, Wi-Fi validated, local speech ready and the new receiver registered. See the [controls guide](R1_CONTROLS.md) for automatic reading, pausing and voice. The automated update did not exercise physical gestures. Keep the second press under eight seconds during supervised trials.

- Firmware `.local/increments/base5-linked/haretic-20261229-1750-primerlink-r1_bvN.tar.xz`. Boot metadata digest `577a6dcd690b2b063a3df09bdc978b3d3ec2bffa1bd55d6d805dfadb3314db72`. The Android version property still reports the upstream nightly. Verify the metadata and four active roots before servicing.
- Reader `.local/flash1750/reader.apk` SHA-256 `3195f58ccd324f9c69c13b4cb97501ffd025e789f41fcdb9d39f012aada8868a`. The saved caption APK below is for stage 4. The current reader also works with stage 4. For a firmware return, use the [reviewed 1800 package](../haretic/increments/voice/RETURN.md) after checking the current device and receipts. Physical return remains untested. An old reader cannot be assumed to understand new sheet purchases.
- Supervised development build. The launcher exit has no PIN. Autoplay can continue to order paid pages. Turn the wheel during narration to pause after that page.

### Previous unit configuration · 2026-12-29 UTC

The R1 ran [stage 4](#stage-4-voice-update) with the separate [voiceLab caption update](#voice-caption-update). See the [controls guide](R1_CONTROLS.md) for everyday operation.

- Firmware `1000-primervoice` under private `.local/increments/base4/`. Boot metadata digest `1438c15c17fa23c618d2fdcb69e0d0062a5c0984fe0e630c0dc1e37424403367`. This stage retains the normal camera configuration and the Android fox artwork. The early Haretic splash remains upstream.
- Reader `.local/voice-build/caption.apk` SHA-256 `d700d3c033fd232989664b527282493460a97ccac7219305c32188b7a2fcf29f`. The previous `.local/voice-build/voice.apk` is the reader rollback for this firmware.
- The Android version property identifies the underlying nightly. Before servicing, match the boot metadata digest and all four active filesystem roots to the [installation record](STATUS.md). A clean install erases the reader, credentials and enrollment. Preserve the verified fallback.

To leave the reader intentionally, swipe nearly the full screen from left to right and drag the revealed slider to the right. Open Primer from the Haretic launcher to return to the locked page. Anyone who knows the gesture can exit. Treat the development build as supervised. It uses development keys, a removable test owner, and on-device generation with no app spending cap or adult review.

Outstanding physical checks include wake-only from sleep, single click on an awake page, a held second press and [voice caption](PUSH_TO_TALK.md), triple click to a new seed while focused, wheel detents and the ten-second hold for shutdown. Wait for generation to finish before testing shutdown. Single and triple clicks can incur provider charges. Healthy watchdog replies and the deliberate exit passed. The [recorded restart](BOOT_REVIEW.md) confirmed Android artwork playback and failed visual continuity. Actual OS recovery from a sustained stall and battery endurance remain unverified on this image.

### Earlier stage 3 baseline

All three Haretic updates booted. The reader baseline is `haretic-20261228-0500-primeros-r1_bvN.tar.xz` in private `.local/increments/base3/`. An ordinary second boot reopened the illustrated book with the same setup and authenticated debugging. See the [controls guide](R1_CONTROLS.md) for everyday operation.

The 0900-restored build returned normal camera software to the R1. The earlier [light tests](../bench/power/COVERED_LIGHT.md) used separate forward updates. Each return restores stage 3 filesystems with **new boot metadata**. The Android version property continues to identify the underlying nightly. Before servicing, match the boot metadata digest and all four active filesystem roots to the exact last verified package in the [installation record](STATUS.md). Do not assume `base3/bootdigest` or the first 0700 return digest.

- Private package `.local/increments/burstlab/ambient-output/restore/haretic-20261228-0900-restored-r1_bvN.tar.xz` SHA-256 `7d580ced37d4cd544b4ff28c262dd5df8a86351b2e7e08ce68567ba83b7af6d2`. Boot digest `a6ed5428ff06a16ad29d112f8990e10c458ef0e8258209f4f47aab4f059f14e6`.
- Enrolled reader `.local/increments/burstlab/daylight.apk` SHA-256 `6bd896c7122ac0d6b62ce916c56f63c10e4948ad4ec32aaa61a604a8d753a881`. A manual setting of 173 survived leaving and reopening Primer. Boot 14 restored 255, Android display 1.0, manual mode. Both camera views closed, no meter app, original two cached pages retained.

The update retained the separately installed connectedLab reader, owner enrollment, Wi-Fi and credential. A clean installation erases that state. The firmware alone will not provision a new reader. Use the [increment procedure](../haretic/increments/README.md) and preserve the verified fallback. The early Haretic splash is upstream. Android uses the supplied fox artwork.

## Historical inventory · before Haretic

**R01 is partial. R02–R04 remain NOT_RUN.** Run `make hardware-plan` on the host to print the proposed probes. The mock guard uses a synthetic model token. It cannot establish real identity.

The authorized read-only Mac `ioreg` observation reported manufacturer `Rabbit`, product `r1`, vendor ID 3725, product ID 8964 and `bcdDevice` 547 (decimal). Before emulator startup, ADB listed no targets. These USB descriptors establish host visibility only. The stock build, kernel, device-side unlock eligibility, gauge details, input mapping and recovery path remain unknown. Treat the table below as simulation assumptions until individually verified.

## Fastboot inventory · REAL_R1

After Chrome released the USB interface, the Mac saw one fastboot target. The original Android USB registry device and interface remained present. The private serial matched the target. Every query used an explicit serial and rechecked identity. The bootloader reported the following values.

| Read-only field | Value |
|---|---|
| product / hw-revision | `k65v1_64_bsp` / `ca00` |
| version-bootloader | `k65v1_64_bsp-9c652f154-20261223215440-20261223215454` |
| is-userspace / unlocked / secure | no / no / yes |
| current-slot / slot-count | a / 2 |
| slot-successful / slot-unbootable | yes / no for both a and b |
| battery-voltage | 4336 mV over USB |

The bootloader rejected both OS version probes as unknown variables. No stock image match established. Slot metadata alone cannot prove either image is restorable. Voltage alone cannot establish charge percentage or health. Chrome showed a linked R1 with Developer mode → Bootloader unlock switched on in OS3. This is the account setting. Fastboot reported the device itself locked. A follow-up query below suggests receipt, with a nonstandard value. Identify the running stock build before selecting recovery artifacts. No reboot, unlock, slot switch or flash was issued.

### Unlock eligibility and recovery checks · 2026-12-26

- The same USB registry device and interface matched a single fastboot serial before each request. Product, hardware revision, secure state, lock state and slot matched the earlier inventory. The read-only `fastboot -s <private-serial> flashing get_unlock_ability` query reported `unlock_ability = 16777216`. The lock check returned `unlocked: no` before and after. The query was repeated while narrowing redaction and validating the nonbinary response. No unlock request was made.
- **Likely enabled, unconfirmed.** This is 0x01000000, which would represent 1 if byte-reversed. [Android documents 0 and 1](https://source.android.com/docs/core/architecture/bootloader/locking_unlocking). [An independent report for a different MediaTek model](https://www.rigacci.org/wiki/doku.php/doc/appunti/hardware/oukitel_wp12) observed 16777216 enabled and 0 disabled. No R1-specific mapping found. Never treat this as authorization or try unlocking as a test.
- Targeted `getvar` results, recorded verbatim without assuming a numeric base, were `has-slot:boot = yes`, `partition-size:boot_a = 2000000`, `partition-size:boot_b = 2000000`, `partition-size:super = 20c0c4000`. The variant was empty. The device reported `GetVar Variable Not found` for `version-os`, `os-version`, `has-slot:recovery` and `partition-size:recovery` even with host exit 0. A missing variable does not establish the absence of recovery. The partition map is partial.
- [Stock recovery assessment](RECOVERY.md) remains BLOCKED. No firmware downloaded, device data read back from partitions, or recovery rehearsal performed.

### Installed build investigation · 2026-12-26

The linked OS3 settings showed Journal and an up-to-date status without a numeric build. Rabbit's [settings guide](https://www.rabbit.tech/support/article/rabbit-r1-settings) associates Journal with Rebirth. This supports a software generation only. The [Rebirth announcement](https://www.rabbit.tech/updates) and the date in the LK string cannot identify the installed system.

On the same verified Mac USB session, targeted `fastboot -s <private-serial> getvar <field>` returned remote variable-not-found for all 14 additional fields below. These are unsupported on the current transport.

- `build-fingerprint`, `fingerprint`, `build-id`, `build-number`, `version-system`, `version-vendor`, `security-patch-level`
- `ro.build.fingerprint`, `ro.build.version.incremental`, `ro.build.display.id`, `system-fingerprint`, `vendor-fingerprint`, `version-os-patch-level`, `version-os-security-patch`

A serial-bound read-only `getvar all` scan inspected key names in memory only. Of 167 response rows, the version-related keys identified product, fastboot protocol, baseband, bootloader and preloader. No OS build field was identified. Targeted `version` returned protocol 0.5 and `version-preloader` was blank. The device remained locked on A. No boot mode change.

Next evidence when stock is already running, or after a separately authorized normal boot, is **Settings → Device → Device info**. Transcribe Version and r1OS version exactly plus a build number if present. Keep IMEI and serial private. Avoid starting an update. A marketing version alone may still require publisher confirmation to map it to a build.

## A · Inventory

Obtain explicit approval for this session and its precise read-only probes. Inspect the enclosure, battery condition, cable and USB port. Stop for damage, swelling or excessive heat. Record stock software version and developer status privately from existing screens. Keep IMEI, serial, account details and raw captures outside Git. Use stable Mac power, a direct data cable and preferably over 60% charge before any later firmware work.

Only after authorization, confirm exactly one authorized USB target with the owner's private serial and model. Stop on ambiguity, offline state, missing authorization or unexpected prompts. Do not activate developer mode, pair, enable debugging or change settings to obtain access. Record unavailable fields as unknown. Redact captures before using any excerpt.

| Interface | Simulated source | R1 observation |
|---|---|---|
| Touch | AVD touchscreen | |
| Wheel | Semantic previous/next, keyboard | |
| Side key | Synthetic lifecycle, AVD power | |
| Display | 480 × 640, 160/240/320 dpi | |
| Speaker | Unused | |
| Charging/thermal | No physical simulation | |
| Gauge | Synthetic charge and current | |

Confirm panel, insets, input capabilities and available gauge units. Record stock idle and resume behavior. Check [recovery prerequisites](RECOVERY.md) and stop for owner review.

## Subsequent approvals

- B · Verify stock recovery, then alternate firmware one operation at a time. Preserve preloader, bootloader, identity, calibration, charging, thermal and PMIC protections.
- C · Verify app and test pack under supervision. Map actual touch, wheel detents and side-key behavior behind input adapters.
- D · Compare stock and viable builds with the [benchmark protocol](BENCHMARK_PROTOCOL.md).
- E · Rehearse authenticated maintenance, production signing, recovery and [escape testing](THREAT_MODEL.md). Require 20 boots, 100 wake/sleep cycles, 1,000 gestures/buttons and USB/charging and safe power-off tests.
- F · Owner verifies all visible content, device suitability and supervision. Child use requires R01–R04 and explicit owner acceptance.

## 2026-12-27 · Haretic, supervised Primer validation

The owner approved the test-only APK and then the wheel, owner and launch commands on this unit. The Mac checked a single USB device against the R1 serial in the USB registry, the physical port and the active ADB transport. A transport number is valid only for a connection. Re-verify before each operation. No identifiers go into Git.

- Android 17 (API 37) Haretic 20261222-1654, 480×640 at 186 dpi, normal boot, secure ADB and shell UID 2000. Setup complete, one running user (0), no accounts and no existing owner/admin. Confirmed support for device administration and test-only removal. Charge was 84% at preflight.
- `adb -t 109 install --no-incremental -t android/app/build/outputs/apk/stockLab/app-stockLab.apk` succeeded. Matched the installed APK's SHA-256 with the local artifact and verified TEST_ONLY. Screen sleep changed USB from MTP + debugging to debugging only. The first content operation did not complete. Revalidated the R1 on transport 110, checked the APK again and confirmed the setting was absent before retrying.
- On the verified R1 via `adb -t 110 shell`, ran `content insert --uri content://lineagesettings/secure --bind name:s:wheel_ui --bind value:s:0`. Read-back was zero. This disables Haretic's taskbar wheel mode. It leaves radio and camera drivers installed.
- `dpm set-device-owner --user 0 org.primer.book/org.primer.policy.PrimerAdmin` succeeded. `am start -W -n org.primer.book/.HomeActivity` returned Status ok. The activity set persistent HOME, lock task and restrictions. Android reported LOCKED, focused BookActivity and heartbeat 6 → 7. No app wake lock. Observed heartbeat service unbound during sleep.
- Normal restart from transport 110, boot count 1 → 2. The R1 returned on 111. Locked HomeActivity resumed, but NotificationShade retained focus, with a blank screen, inputRestricted=true and no reader. Collapsing the panel and dismissing keyguard did not fix startup. SystemUI reported mSecure=false. Disabled the unsecured swipe screen via `locksettings set-disabled --user 0 true`, verified the result and restarted normally. No credentials were removed.
- Boot count 2 → 3, same R1 on 112. Without manual launch, inputRestricted=false, persistent Primer HOME, BookActivity resumed and focused, LOCKED and heartbeat 3 → 4 in separate processes. Page 1 matched the fixture at 480×640 with zero mean RGB error. A center tap followed by DPAD_UP via Android input produced 1 → 2 → 1 with zero error per page. No screen capture was retained. These inputs do not establish mechanical wheel performance.

### Adult maintenance and rollback

Keep the authorized Mac and USB data cable available for supervised validation. Debugging remains enabled. This is a non-debuggable, debug-signed TEST_ONLY build with test art. No child handoff. Test-owner removal was subsequently rehearsed for an app update. Physical restore remains untested. The policy restricts system UI, app installation and removal, factory reset, safe boot, file transfer and network settings. The initial build exposed the power menu. The updated supervised build below requires the authorized Mac for routine shutdown. Avoid revoking the only working maintenance connection until an alternative has been tested.

For separately authorized removal, re-establish the unique physical target, exact firmware, test-only APK and matching admin first. Never reuse a stale transport ID. Use the verified device shell to run `dpm remove-active-admin --user 0 org.primer.book/org.primer.policy.PrimerAdmin`. Confirm that ownership, policies and lock task have cleared before uninstalling only org.primer.book. Check Quickstep resolves as HOME. Restore the previously absent wheel preference by deleting only the wheel_ui entry in the Lineage secure provider, and restore the prior swipe screen with `locksettings set-disabled --user 0 false` if the device remains credential-free. Verify the resulting settings. Stop on a mismatch. No firmware operation is part of app removal.

The configured inactivity timeout is 60,000 ms with a 7,000 ms dim interval. While charging, stay-on was false. The R1 transitioned into sleep for timeout at uptime 243,344 ms after the last recorded user activity at 183,335 ms (60,009 ms). It woke 2,209 ms later with reason 1 (power button). After wake, the locked reader regained focus, heartbeat advanced 12 → 13, and page 46 matched the test book exactly. An earlier sleep sample showed the heartbeat service unbound. The two separate 13-second checks were interrupted by wakes and do not establish a continuous 13-second sleep. This does not measure hardware suspend or battery draw.

The owner reports wheel feedback while asleep without display wake. Input diagnostics confirm r1-wheel and och1970-wheel. Android denied direct reading of the vendor key layouts. The [Haretic source layout](https://github.com/haretic/android_device_rabbit_r1/blob/7e62f5006a6c8f28a2ea5fb96ea5b70722fc7506/keylayout/r1-wheel.kl) maps up/down without wake flags. Haretic's [settings](https://github.com/haretic/android_device_rabbit_r1/blob/7e62f5006a6c8f28a2ea5fb96ea5b70722fc7506/wheel/app/res/values/strings.xml) distinguish ticks and side-button wake. No haptic or wheel-wake changes made.

## 2026-12-27 · Handheld escape tests after enrollment

Scope was the physical Haretic R1, Android 17, 480×640, 186 dpi. Supervised inputs used Android's input command over the authorized USB connection. The Mac checked the single USB identity and pinned the transport. Confirmed the installed stockLab APK digest, test owner, lock task, reader foreground, wheel UI off and prior five-press gesture setting before testing. Images were compared in memory to the bundled pages. No arbitrary app launches, emergency activation, forced hardware reset, root or firmware changes.

A 1,150 ms hold before mitigation gave GlobalActionsDialogLite focus over the book. Back dismissed it. Android's policy still mapped double press to the wheel taskbar even though the Haretic wheel UI was disabled. Reaching the taskbar itself was not demonstrated. The configurable long-press duration applies only to Assistant in [PhoneWindowManager](https://github.com/haretic/android_frameworks_base/blob/deae936a3562542ec9cdba9b676e2d9b4d480539/services/core/java/com/android/server/policy/PhoneWindowManager.java#L3135-L3140).

Tested these settings via the verified R1 shell. All four were initially unset. The first override failed wake testing and was removed. The others apply beyond the reader.

| Scope | Name | Value |
|---|---|---|
| global | power_button_long_press | 0 during experiment, now unset |
| global | power_button_double_press | 0 |
| secure user 0 | camera_double_tap_power_gesture_disabled | 1 |
| secure user 0 | double_tap_power_button_gesture_enabled | 0 |

The all-zero power policy suppressed the menu, but after idle sleep neither a double nor a single power-key press woke the device. Restoring the original long-press action restored wake. The [Haretic policy](https://github.com/haretic/android_frameworks_base/blob/deae936a3562542ec9cdba9b676e2d9b4d480539/services/core/java/com/android/server/policy/PhoneWindowManager.java#L1295-L1305) checks for a registered long press to wake on key down. Do not disable the global long-press handler on this build.

The final stockLab app omits GLOBAL_ACTIONS from lock-task features while retaining BLOCK_ACTIVITY_START_IN_TASK. Active lock-task flags changed from 80 to 64. Keep the OS power menu action registered. The locked reader suppresses the menu. Ordinary on-device shutdown by long press is unavailable during the session. An adult can end the test owner session on the authorized Mac to regain the normal menu. Opening the menu after owner removal was not tested. Hardware cutoff, PMIC, bootloader and firmware are unchanged.

The full touch matrix ran on the initially enrolled APK. The holds, repeated power presses and power plus wheel checks below ran on the updated APK. From idle sleep, a double press woke directly into the locked book without exposing a camera or taskbar.

| Android inputs delivered to the physical R1 | Observed result |
|---|---|
| 1.15 s hold, 3.5 s hold, double and triple side presses | LOCKED, book focused and same page after each |
| Side button with D-pad up and down, the wheel's app-mode events | Pages 85 → 84 → 85, no other surface |
| Top center, left, right and diagonal swipes, second pull, tap on revealed top strip | Transient top strip up to 33 pixels. Original page returned without intervention |
| Left and right edge Back, bottom swipe, slow swipe, two bottom corners, bottom drag, both horizontal app switches, lower downward swipe | Reader retained focus and lock. Final pixels identical |
| Center hold for 1.1 s | Turned one page inside the book. Returned to page 85 via D-pad up |

After a normal reboot, the updated app returned to page 85 with lock task active, policy flags 64 and heartbeat advancing. Reader focus held during and after a 3.2-second power press. After the 60-second idle timeout, a single KEYCODE_POWER woke the locked book to the identical page. Repeated left-edge Back, slow bottom-up and double top pull on this build. Each revealed a strip at most 33 pixels high and settled to page 85 with an exact image match and reader focus.

These are sampled outcomes, not exhaustive proof. Android key combinations simulate wheel events after translation. The hardware daemon can treat a real simultaneous button and wheel gesture differently. Real multi-touch, racing wake with USB/charger changes and physical startup combinations require supervised checks. Do not simulate an emergency sequence or hold the hardware through a forced reset. Avoid child use until the broader gates are complete.

## 2026-12-27 UTC · Recovery and handheld lockdown

One owner-authorized Haretic 20261222-1654 R1, Android 17/API 37, user 0, single USB transport 113, then 114 and 115 after reboots. The harness rechecked the corresponding USB identity, exact transport, model, build, user, owner, expected signing certificate and installed APK SHA-256. No device identifiers or keys in tracked logs. Configured wheel UI off, wake-only short press, double and triple shortcuts off, five-press emergency gesture disabled by owner request, lock task policy 64. Device inputs below were injected through Android on real hardware. They do not prove the physical switch, wheel daemon or simultaneous contacts behave identically. No forced hardware reset or live emergency action was attempted.

### Recovery findings

* The existing owner-protected reader ignored shell `am crash` despite a successful command. A nonsticky freeze thawed in about 535 ms. A sticky freeze stopped the old reader at beat 264 for over 18 seconds. A timed safety thaw was required. The original Binder self-termination could not execute.
* Maintained a local rollback APK, verified the matching signer, removed the TEST_ONLY owner, installed a replacement in place with `install --no-incremental -r -t`, set the device owner and launched Primer HOME. Each maintenance interval briefly suspends kiosk protection. The first check stopped on empty `dpm list-owners` output. The prior owner was restored and the harness corrected. Used `wm dismiss-keyguard` only for a nonsecure swipe after checking the credential state. No data clear or firmware write.
* The first fault APK (94c3c9fe…) exposed a recovery budget edge case after repeated launches. An isolated exception restored page 85 by 2.795 s, a 25 s UI stall by 14.2 s. After the fix, exhausting the three-launch window showed a locked local icon. A bottom swipe left it locked. It relaunched automatically after 8.73 s with matching pixels by 11.65 s. Re-enrollment can also consume launches.
* On the revised stockFault (49832116…) a full sticky freeze stopped advancing at beat 8. The old reader was gone by 16.264 s, before the 21 s safety thaw. For the controlled uncaught exception the replacement reader had focus at 1.022 s and matched page 85 at 2.776 s. For the 25 s UI stall it had focus at 12.311 s and matched at 14.984 s. HOME PID 28982 survived both, lock samples were LOCKED and the new heartbeats advanced 2 → 3. The fault APK was removed.
* Clean stockLab SHA-256 `516f2fcc055e4692bf9983da1658569f5d85be28792de9b2ccf9aed883251b20` recovered from a fully frozen process by 16.251 s. A normal reboot (4 → 5) returned USB at 23.55 s and reached both boot-completed and LOCKED reader focus at 46.76 s with matching page 85 and heartbeat 5. Times are host observation bounds, not touch-to-photon measurements.

### Handheld surfaces

The pre-fix baseline completed 1,000 single-finger cases in two blocks. The clean stockLab rerun completed 1,000 uninterrupted cases, 1,100 swipes. Each checked focus, resumed reader and LOCKED. The matrix in `tooling/device/handheld_cases.py` covers shade, repeated pulls, both side Back gestures, bottom Home, both horizontal switch directions, corners and Quick Settings. Page comparisons every 100 allowed only the 33-pixel status region. It could stay visible for over six seconds. Tapping and pulling did not open interactive controls. Sampling cannot rule out all transients.

Seven multi-pointer exercises ran via a temporary SHA-256-checked, mode 400 UI Automator JAR compiled from `tooling/device/HandheldTouch.java`. The first runner emitted a missing-class error even with an OK marker. Using simple output, requiring seven explicit success markers and checking errors resolved the observation problem. The successful clean run confirmed focus and lock, checked pixels and verified JAR removal. Side holds of 1.15 s and 3.5 s, double and triple presses and power plus translated wheel up/down remained locked. Page 85 → 84 → 85 for those two combinations.

### One connected APK

The initial connectedLab editor (dad962f1…) crashed when asking for window insets before decor existed. HOME automatically restored reading. Initializing the decor view fixed the crash. On ce88cb24… a free draft persisted after returning to the reader and re-opening the editor. The unapproved image never replaced page 85. Rejected only the test draft and verified Empty. No automated approval.

Installed connectedLab SHA-256 `0355e1984f226c159640f1657affe24d551a3e87adf5134080da65cba5d5800a`. Verified device owner, persistent HOME and LOCKED. Keystore encryption and decryption with a throwaway alias succeeded. The public price lookup originally failed with DNS errors. Haretic retained a sole UID policy of REJECT_ALL from the APK originally installed without INTERNET. Confirmed via `dumpsys netpolicy` and NetworkPolicyManagerService's package-added path. Verified the UID had only org.primer.book, INTERNET was now granted and global restricted networking remained enabled. For that UID alone, the ROM's `cmd netpolicy add restrict-background-blacklist` replaced the stale policy with only REJECT_METERED_BACKGROUND. Verified that exact intermediate state and used the corresponding `remove restrict-background-blacklist` to return the UID to defaults. Verified the stale rule was absent. Never generalize this to another UID or administratively assigned restriction. The public price lookup then succeeded on-device at USD 0.04 per image. No real key, paid POST or approval. The global restriction stayed enabled across reboot.

Connected reboot 5 → 6 returned USB at 23.35 s and reached both boot-completed and LOCKED reader focus by 45.96 s. Both reboot samples exceed the 30 s target. The page matched exactly, heartbeat was 5 and page navigation passed. The first sticky freeze crossed a PID change during `am isfrozen`. The query failed, the safety thaw ran, and Android logged death of PID 2690 and creation of 4017. Repeated with observations separated from the expected transition. Beat 15 remained fixed through 12.38 s, replacement PID 4595 had locked book focus by 17.255 s before either thaw. Confirmed new heartbeat 5, process unfrozen and exact page 85. Seven multi-pointer cases passed again and the test JAR was removed.

Forensic logs are local in `.local/r1-session` including inject3.log, freeze-2.log, clean-freeze.log, clean-reboot.log, final-keys2.log, final-mt.log, final-matrix.log and connected-*.log. Further hardware gates include cold-boot coverage, sleep cycles, true physical inputs, accessory and low-battery behavior, recovery rehearsal and trustworthy adult authentication. This remains a supervised engineering unit.

Final connectedLab regression on transport 115 verified 50/50 single-finger cases and LOCKED, including a settled page comparison allowing only the 33 px strip. At the configured 60,000 ms idle timeout Android reported sleep reason timeout. One simulated power press woke the R1 to the same page, with only the status region different. Heartbeat 3 → 6. Rechecked enrollment and kiosk. See connected-matrix.log and connected-idle.log.

## 2026-12-27 UTC · Fixed-prompt book in place of the editor

Owner requested direct generation, an existing shared OpenRouter credential and no review UI. Verified the pinned single USB R1, transport 115, owner user 0 and previously tested SHA-256. Used the same owner maintenance procedure and matching APK signer as above. On fe428c72… confirmed no key, zero pages and no charges. The host selected only the named environment variable and streamed it to the authorized shell-only setup pipe via stdin. No key in the shell command, logs or builds. Verified Keystore round-trip and successful direct provider access. Six distinct Recraft V4 scenes approved once, maximum USD 0.24.

The opening POST returned image bytes but normalization failed. No raw copy had been retained. Reserved USD 0.04 permanently for that scene. Updated to 14836833… with raw-response persistence, offline decoder recovery, additional bounded formats and exclusive per-scene reservations. The other five requests were issued within the approved limit. Four images were cached for pages 2–5. The final request never produced a usable cached image before the reader reported idle. No further paid requests. Exact billed amounts for unresolved requests are unknown. The local ledger accounts for the entire USD 0.24. No repeated charge was attempted.

The guarded device test moved forward through six distinct pictures and compared all five returns pixel-for-pixel outside the status strip. The local illustrations on pages 1 and 6 kept the entire book readable. Confirmed a real generated page on the display. The owner chose no further spending. Installed 4f514ad1188bf51a2154332f55ea4b3e643d5ea173a83ad1933b1763a3f67e03 with generation only on initial provisioning. Rechecked book focus, owner, lock, offline status, stored key, four cached pages, reservations and matching pixels 1 → 2 → 1. No live Flash V2 call. Logs in .local/r1-session/pip-setup.log, pip-pages.log, pip-roundtrip2.log and final-offline-install.log.

## 2026-12-27 UTC · Meta Muse Image 2

On the same authorized Haretic R1, transport 115, verified device owner and SHA-256 4f514ad1… with four previous-generation pages, two incomplete requests and USD 0.24 accounted for separately. Saved and checked the rollback APK. Reused the supervised test-owner maintenance procedure. The installed connectedLab APK is f57ad5d25ffad836d8005bd386f180e2b1995a702bd1f719d67cf639fae028f4. Verified persistent Home, device owner and lock task. Reused the existing encrypted credential. No transfer of a new secret.

Verified a fresh, empty Muse ledger. At 08:03:44 UTC started one explicit batch via the privileged fixed-book insert. The app checked the live Meta route and requested 3:4 JPEG at the 768 tier. The last page completed at 08:04:26 UTC. The on-device ledger showed six cached pages, no pending receipt and USD 0.06 in total. The ledger uses the quote when an actual cost is absent so this is not a separate billing audit. No other paid runs were started. Six new 480×640 captures were distinct from each other and the previous six. The art is stylistically similar across pages but the moon changes from full to crescent and back. Captures remain local, outside Git.

All five reverse transitions matched the initial forward frames outside the 33 px status region. Reopened the book via locked HOME, rechecked page one pixels, owner, package digest and LOCKED state. Six pages and USD 0.06 before and after with no pending charge. Local evidence in .local/r1-session/muse-{install,job,roundtrip}.log. This was a reader relaunch, not a firmware reboot or a new lockdown certification.

## 2026-12-27 UTC · Flash V2 on the R1

Verified the enrolled Haretic 20261222 R1 on USB transport 115, user 0, and saved the matching Muse rollback APK in .local/r1-session/before-flash.apk. Used the authorized test-owner removal, in-place connectedLab update, re-enrollment and Home launch procedure. Verified the installed SHA-256 8478cd8841747d90d07b4fdba6f652e2610319d5155a6af46dac65a516b05ada, ownership and LOCKED state. No firmware change or credential transfer.

The first page check assumed a new reading position and failed because Primer restored the saved ending. Navigated back to page one without clearing data. All six distinct 480×640 frames matched their respective F02 sources after scaling and center cropping. Mean absolute RGB sample errors ranged from 3.76 to 6.74 on a 0–255 scale, below the test threshold of 14. All five reverse transitions matched the forward frames pixel-for-pixel outside the top 33 px. Reopening Home retained page one and kiosk lock. The Flash V2 journal reported offline, six cached, no pending charges and USD 0 throughout. No live on-device generation tested in this pass.

Local logs in .local/r1-session/flash-install.log, flash-check.log and flash-verify.log. Captures flash-1.png through flash-6.png are private. This was a supervised reader test.

## 2026-12-27 UTC · FLUX Klein, grounded objects and a growing book

REAL_R1 · Same verified user 0 Haretic 20261222 R1, USB transport 115. Each supervised test-owner update verified source digest, signer, policy and Home, saved a rollback APK and rechecked the installed hash, owner, lock task and foreground. No wipe, firmware or credential replacement. Logs and unmodified test screenshots below are private in .local/r1-session/.

- Pip test. Before switching books, six prepaid F03 JPEGs passed screening and matched the actual display with mean sample errors 5.10–6.22. Pip's tail slightly extended beyond the sixth region. All five reverse transitions matched outside the status strip. Initial review missed crescent moon differences on pages three and six. A stricter trial replaced those two scenes before the request to disable corrections. The Pip ledger recorded USD 0.016674 total. No further replacement calls. See klein-{install,job,check}.log and moon-{install,job}.log. The separate HOST synthetic rectangles probe on DeepInfra cost USD 0.000032634 and achieved IoU 1.0 for both rectangles. A direct provider attempt returned HTTP 404 before generation due to account data policy.
- Maple test. A privileged start produced one screened seed at USD 0.008097. Tapping (168,534) in the star box showed “Star” immediately. The first text plan stopped before drawing, with no usable scene. The exact provider failure was not retained. Counted the full USD 0.0015 reservation. Updated the app to recover text-only failures with a local beat without reissuing the request. The second page used that fallback. A second tap during animation did not buy a duplicate. The third beat was selected by DeepSeek. See maple-job.log, maple-turn.log and maple{2,3}-turn.log.
- Replay test. All three page captures matched in reverse, a second tap sent at 0.814 s was ignored and remained unqueued, and a later tap advanced. Locked Home reopened on the same frame with the ledger unchanged at USD 0.025842. See maple-replay.log. The install of the latest writer preserved all three cached frames, checked again before advancing.
- Final installed connectedLab SHA-256 824b4731f8dc57fb660b472319d1b56179afbbd186c24a417e1565d18b6d01b9. With low effort and one sentence, DeepSeek chose “Maple tucks the tiny golden star into a soft acorn cup”. FLUX used page three as its input. Page four kept the mossy log and added the cup. Its observed box was [153,435,240,474]. The turn took 11.57 s including harness and polling overhead. The journal showed 4/6, no pending reservations, USD 0.034068 including the earlier lost plan. Two pages left unrequested. No invoice reconciliation. See caption-install.log and maple4-turn.log. This run is for supervised adult testing.

## 2026-12-27 UTC · Maple page five without object labeling

REAL_R1 · Haretic 20261222, USB 115, user 0. The supervised owner update via `.local/r1-session/rebuild.sh before-timing` saved the prior 824b4731… APK as before-timing.apk, temporarily removed the test admin, installed the signed update in place and restored owner, LOCKED and BookActivity focus. Verified installed SHA-256 963e46920b18251fa94b07db0b3c817a1e09248f41c3498f346ce033b07b6cc6. The prior four pages remained readable. No firmware changes or new credential provisioning.

Page four's 11.575 s was a Mac stopwatch around USB checks, input, screenshots and polling with 1.1 s sleeps. No component timings exist for it. The new reader measures monotonic offsets from submission of an accepted page request to Android frame commit. This excludes the test harness and does not measure the physical panel.

The first tap for page five stopped in the writing stage after 1,303.336 ms. Startup took 10.837 ms, the DeepSeek price check 308.963 ms and the writing stage 983.536 ms, including 942.690 ms for HTTP. A response arrived but did not yield a usable plan. The exact validation failure is unknown. No image request went out on this tap. The next tap counted the full USD 0.0015 text reservation and used an unused local continuation without reissuing the text request.

| Second tap through frame submission | Elapsed ms |
| --- | ---: |
| Worker startup, checks and local fallback | 29.956 |
| DeepSeek price check | 98.949 |
| FLUX price check | 95.991 |
| FLUX reservation and payload preparation with page four | 51.962 |
| Open connection and write body | 4.459 |
| Wait for FLUX HTTP status | 6,978.429 |
| Read response body | 52.109 |
| Validate response, save raw image and receipt | 105.362 |
| Normalize to 480×640 and save JPEG | 60.553 |
| DeepSeek safety and continuity screen including receipt | 684.634 |
| Validate and publish page | 2.661 |
| Main thread and decoder scheduling | 4.306 |
| Decode through presentation callback | 16.169 |
| Draw and frame commit | 10.889 |
| **Total** | **8,196.429** |

FLUX accounted for 7,192.321 ms. The HTTP wait includes transport, queueing and service work. No server-side breakdown is available. No object labels were requested or displayed. The two attempts took 9,499.765 ms of app time combined, excluding time between taps. This is one fallback turn, so it cannot establish an average or a speedup over page four.

PASS on resumed page five. Checked the 480×640 capture and the archive status, 5/6 pages, no pending charge, USD 0.043636 conservatively recorded. One page left for the owner. Private evidence under .local/r1-session/ includes timing-install.log, timing-turn.log, timing-resume.log and maple-5.png.

## 2026-12-27 UTC · Inference history and archived image access

REAL_R1 · Same verified Haretic 20261222 device, transport 115, user 0. Saved prior APK 963e4692… in .local/r1-session/before-inference.apk. Used the supervised signed in-place update procedure twice with temporary test admin removal, owner restoration, Home and foreground checks. The first build 5b79e108… returned an empty history as expected but refused the existing fifth page. The stack trace mapped to its canonical path equality and file check. Replaced that check with no-follow directory and file checks under the private book root, retaining the shell UID, DUMP permission, exact URI, read-only mode and fixed names.

Final installed SHA-256 d1c1cd1e136cca904129725f7f1a1117678c8b693b40b66b9df3634cee6e4aa7. PASS for the authorized query, which correctly returned no historical records. Decoded both fifth-page responses in memory, 89,680 bytes at 480×640 for 4-page and 374,441 bytes at 672×880 for 4-raw. Access failed as intended for 4-scene, 6-raw and 4-page.extra. Verified owner, LOCKED, BookActivity, five pages, zero pending reservations and USD 0.043636 unchanged before and after the reads. No firmware or key changes. No live inference. The sixth turn remains available.

Private logs in .local/r1-session/ include inference-install.log, inference-check.log, inference-path-install.log and inference-path-check.log. New record contents and failure paths were exercised with host fakes only.

## 2026-12-27 UTC · Five-scene context update

REAL_R1 · Sole authorized USB Haretic 20261222 R1, transport 122, user 0, battery 89%. Verified USB identity, Home, owner, lock, power settings and signer. The previous d1c1cd1e… APK had reached page 6 of 6 before installation with USD 0.051819 recorded and no pending call. Backup in .local/r1-session/before-async.apk. Used the signed test update procedure with temporary admin removal, in-place install, owner restoration and Home launch. Installed SHA-256 73a5b0e984ab7bb6cab4be96e87de6e98dbb388d6c1843edc99a47cd9302dbab. Verified focused BookActivity, LOCKED task, matching six cached JPEG digests, stored credential present, unchanged ledger, story 0 and diagnostic window pages 2–6. No paid inference during this check.

This also deploys the previous local app changes for ongoing generation without a page cap, spending ceiling, pricing lookup or image screening. Unreviewed images and unrestricted spending require supervised operation. No firmware or button relay installed. Physical side-button event routing remains unverified. Private log .local/r1-session/five-install.log.

## 2026-12-27 UTC · Physical button timing and USB relay

- REAL_R1 · Verified sole Haretic R1 on USB 122, same connectedLab digest 73a5b0e9…, owner, locked Home and focused reader while awake. The original sysfs glob failed. The PMIC-only monitor saw neither of the owner's triple-clicks. Android's power-policy events recorded both. The triples took 696 and 527 ms from first down through third release. A subsequent press woke the device. No raw observer was left running.
- Changed the temporary helper to use only the system server's power events. Its first parser stopped on a dmesg permission warning. Separating diagnostic stderr fixed the parser without elevated permissions. A read-only replay using the R1 shell and observation mode recovered both groups of three. Live single-press input injection then confirmed one observed down/up pair. A second one-event test delivered one explicit broadcast to the registered reader. Android recorded delivery in 5 ms from scheduling. This excludes USB, event collection and shell overhead. The test left the story and ledger unchanged. Full physical triple-click to paid reset remains unverified. No firmware or persistent service changes.
- REAL_R1 · The archive progressed from six to eight during this session. Read-only inspection of completed pages 7 and 8 verified five scene prompts each, the expected four-scene overlap plus the new beat, and only the immediately preceding page JPEG in each image request. The active ledger recorded USD 0.068020 without a pending request. The diagnostic commands issued no page tap or triple-click broadcast. Logs in .local/r1-session/check-power2.log and verify-delivery.log.

## 2026-12-27 UTC · Story pacing update

REAL_R1 · Verified the idle Haretic R1 on USB 122, owner and previous APK 73a5b0e9… with backup at .local/r1-session/before-leaps.apk. Applied the signed test update with temporary test-admin removal and re-enrollment. Verified installed SHA-256 0517fe3fde4a98aeebba5d31eb9b84ec9fb7e485327e8f798f24715656a8427a, owner, LOCKED, Home and foreground BookActivity. Story 0, eight pages, key present, no pending charge and USD 0.068020 recorded both before and after. No firmware change or additional model request. Log .local/r1-session/leap-install.log.

## 2026-12-27 UTC · Evaluated prompts installed

REAL_R1 · Same USB 122 Haretic test unit. Verified idle, trusted digest, backup .local/r1-session/before-pacing.apk, owner and policy. Applied the signed test update using temporary test-admin removal, in-place replacement and re-enrollment. Installed SHA-256 4ca1adabb6ef58e22a9eb01864fca67838b1991a5123ad4eed3058955359c87d. Verified owner, Home, LOCKED and focused BookActivity. Eight pages on story 0, stored credential, USD 0.068020 recorded and no pending request before and after. No firmware change or automatic story turn. The earlier USB side-button helper expired. The new output was evaluated on the host. See .local/pacing/install.log.

## 2026-12-29 UTC · Synthetic speech on restored Haretic

REAL_R1 · USB 194, sole R1 matched saved hardware identity, owner, slot A, 0900-restored boot digest a6ed5428ff06a16ad29d112f8990e10c458ef0e8258209f4f47aab4f059f14e6, reader 6bd896c7122ac0d6b62ce916c56f63c10e4948ad4ec32aaa61a604a8d753a881, USB power, 95% at start, two cached pages, no pending charge. Checked both cameras closed, no light lab, manual brightness 255. Ran only locally signed, self-targeting synthetic tests with REORDER_TASKS, no INTERNET or RECORD_AUDIO. No mic or camera usage.

The guarded helper under `.local/voice-build` rechecked transport and package pins and used the following commands for each temporary install or removal. Only the test APK was uninstalled. Device owner was removed temporarily for package changes. The deployed reader and data were retained.

```sh
adb -t 194 shell dpm remove-active-admin --user 0 org.primer.book/org.primer.policy.PrimerAdmin
adb -t 194 install --no-incremental -t .local/voice-build/synthetic4.apk
adb -t 194 shell am instrument -w -e class org.primer.speech.DecoderTest org.primer.speech.test/androidx.test.runner.AndroidJUnitRunner
adb -t 194 uninstall org.primer.speech.test
adb -t 194 shell dpm set-device-owner --user 0 org.primer.book/org.primer.policy.PrimerAdmin
```

- Initial owner output check rejected a valid empty-owner variant before install. Re-enrolled and verified LOCKED. First unpaced synthetic dinosaur with banana and silence passed, 10,943 ms cold including setup. Timed reruns passed with silence and three distinct phrases. Limiting OpenBLAS threads did not help and was removed. The first timed runs were screen-off, despite an immediate wake check.
- At 01:12:25 UTC, while setting up another run, explicit `am start -W -n org.primer.book/.ReturnToPrimerActivity` during re-enrollment overlapped a task removal. Android logged a system_server NullPointerException at ActivityTaskSupervisor.moveHomeRootTaskToFrontIfNeeded from LockTaskController. The kernel uptime and transport persisted, Android boot count changed from 14 to 15 and Primer returned LOCKED automatically. This happened before any voice firmware or reader update. Rechecked the already installed synthetic APK and camera state. Changed cleanup to wait for the enrolled Home task and omit the trampoline.
- With Primer locked, `adb -t 194 shell input keyevent KEYCODE_SLEEP` and `KEYCODE_WAKEUP` established a fresh awake interval. Ran `.local/backup-r1/.venv/bin/python -I -B -u .local/voice-build/awake.py 194 test`. The 5a52978e31a657f0546824b151cc497ee60a30e1b8bff1d34610386d4d41181d test APK reported awake=true throughout. Cold model load took 6,947 ms. Two 2,050 ms directions produced first usable partials at 3,259 and 3,214 ms and finals 2,440 and 2,289 ms after simulated release. “More bears” and “make it rain” finished 2,303 and 2,194 ms after release. Silence was ignored. All five assertions passed. This is too late for a useful live preview on short phrases. The test includes pacing and the simulated 350 ms rolling buffer. It excludes physical capture and online generation.
- Removed the pinned test package, re-enrolled and verified boot count 15, unchanged saved story, original reader hash, Home and LOCKED. No additional package remained. Local logs include smoke2, timed1, timed3, timed4, timed5, timed6 and timed7. Actual gesture, speech accuracy with children, live app integration and physical release cutoff remain unverified.

### Faster decoder with an explicit story vocabulary

- REAL_R1 · The same identity and transport 194 remained connected. Two attempts to re-enter lock task between installing and starting an isolated test stopped on the owner/lock check. Both removed their test package and verified the original locked reader, ledger and boot count. No new system restart. The alternative Zipformer APK never ran on the R1. It missed short phrases in separate host trials.
- REAL_R1 PASS SYNTHETIC · Used the same temporary commands above with `.local/voice-build/grammar.apk` SHA-256 94fae4fb34d3ded619fd1ab1e7f660dc82a11fb0406c1c96494d138efe84f221. One maintenance interval included installation, a sleep/wake cycle, synthetic instrumentation and removal before restoring ownership. The app and microphone stayed out of the measurement. `.local/backup-r1/.venv/bin/python -I -B -u .local/voice-build/grammar-lab.py 194 test` passed. Cold load 6,894 ms, all five fixtures matched, interactive throughout. No pending story change, same owner and locked Home, boot count 15. The kiosk state during this measurement differed from the locked baseline. The following are observed times, not a controlled causal estimate.

| Synthetic audio | Duration | First usable partial | After release, general | After release, story vocabulary |
| --- | ---: | ---: | ---: | ---: |
| Dinosaur and banana, first | 2,050 ms | 1,352 ms | 2,440 ms | 182 ms |
| Dinosaur and banana, repeat | 2,050 ms | 1,353 ms | 2,289 ms | 184 ms |
| More bears | 900 ms | none | 2,303 ms | 190 ms |
| Make it rain | 1,000 ms | 1,119 ms | 2,194 ms | 222 ms |
| Silence | 1,000 ms | none | 1,626 ms | 209 ms |

The four spoken cases averaged 194.5 ms from simulated release to final text. A short request may finish before a preview is possible. The post-run Android test now requires the dinosaur preview before release. Its stricter assertion compiled and the measured run satisfied the condition. The stricter APK itself was not reinstalled.

## Stage 4 voice update

2026-12-29 UTC · One authorized R1. Development signing, supervised trial. [Artifact digests and simulation results](STATUS.md#2026-12-29-utc--stage-4-deployed-on-the-supervised-r1). Private guards, logs and recovery packages remain under ignored `.local/voice-build/`. Transport IDs below belong to this session only.

1. On USB 194 verified the identity, original recovery archive, slot A, 0900-restored, boot count 15, power, owner, story ledger and rollback package. The first attempt wrapped Python in caffeinate, which lost the libusb search path. Preflight stopped before shutdown. Verified the backend in Python and kept the Mac awake with a separate caffeinate process.
2. The apply guard saved a one-use marker, issued `adb -t 194 shell reboot -p`, matched the storage CID and size with the backup and checked the active vbmeta, both LK copies, logo and DTBO. It ran Haretic installer 1.0.1's `Session.install(pkg, 'update')` with the stock update plan. Both LK copies and the logo were rewritten with identical Haretic bytes. No preloader or data wipe. Write and readback work reached 5,126,975,322 of 5,126,975,322 bytes. Restart requested at 03:44:39 UTC.
3. Same device online on USB 195. One boot, count 16, expected vbmeta digest, filesystem roots, services JAR and profile. Wi-Fi reconnected, manual brightness 255, wheel UI and awake power action 0, SOS off, double-press camera disabled. Both cameras closed and stock camera configuration present. The current story and two pages were intact. The previous reader came up locked before the APK change.
4. Verified the prior daylight APK 6bd896c7122ac0d6b62ce916c56f63c10e4948ad4ec32aaa61a604a8d753a881, matching signer, new APK d6700ed61bcaedda786ad5d306384de485969df134c8da9d02157e4829566e2b and permission delta. Temporarily removed the test owner, replaced the reader in place, granted RECORD_AUDIO for user 0 and re-enrolled. Waited for the existing Home task before considering an implicit HOME request. The prior re-enrollment crash did not recur.

The guarded run used the verified 1.0.1 library directory on the Mac and the following commands. Do not reuse old transport IDs or replay an apply marker.

```sh
source tooling/env.sh
export DYLD_FALLBACK_LIBRARY_PATH="$PWD/.local/install-review/mac-1.0.1/verified/haretic installer.app/Contents/Frameworks"
py=.local/backup-r1/.venv/bin/python
d=.local/voice-build
"$py" -I -B -u "$d/install.py" preflight voice 194
"$py" -I -B -u "$d/install.py" apply voice 194
"$py" -I -B -u "$d/install.py" post voice 195
"$py" -I -B -u "$d/reader.py" 195 check
"$py" -I -B -u "$d/reader.py" 195 apply
```

The package changes inside the last guard were as follows.

```sh
adb -t 195 shell dpm remove-active-admin --user 0 org.primer.book/org.primer.policy.PrimerAdmin
adb -t 195 install --no-incremental -r -t .local/voice-build/voice.apk
adb -t 195 shell pm grant --user 0 org.primer.book android.permission.RECORD_AUDIO
adb -t 195 shell dpm set-device-owner --user 0 org.primer.book/org.primer.policy.PrimerAdmin
```

- REAL_R1 PASS · Same saved ledger, only org.primer.book in the Primer namespace, owner and LOCKED, microphone permission granted, `voice=ready`. No camera permission. No microphone duration in AppOps. After normal sleep, used `adb -t 195 shell input keyevent KEYCODE_WAKEUP` and confirmed BookActivity was focused. Sent `adb -t 195 shell am broadcast --user 0 --receiver-registered-only -p org.primer.book -a org.primer.book.SIDE_VOICE --es phase start --el first 100 --el down 200 --el at 650`. AppOps still showed no use, the ledger stayed idle and the reader remained locked. This unpaired stale shell message checks a negative case only. Both internal key devices advertise KEY_POWER. No new fatal exceptions in the Android crash buffer.
- RECOVERY · Re-verify identity, boot state and ledger against current evidence before any rollback. Restore the same-signed daylight APK first, using the guarded reader replacement. For a firmware return use the rehearsed 1100 update after restoring the earlier reader and comparing every prerequisite again. A changed ledger after real reading requires new evidence. Neither rollback was necessary here.
- PENDING · Use an adult voice and the [physical trial](PUSH_TO_TALK.md). A genuine button hold is required. No charged request, real voice or child recording was used in the checks above.

## Voice caption update

2026-12-29 UTC · REAL_R1. Reader-only update on the same verified unit, USB 195. Verified stage 4 identity, boot count 16, owner, lock, unchanged ledger, idle microphone, 95% battery, source and rollback APK d6700ed6… and matching signer and permission set. Used the same private session environment as the stage 4 update. Ran `.local/backup-r1/.venv/bin/python -I -B -u .local/voice-build/caption.py 195 check`, then `apply` and `post` in place of `check`. Those historical transport IDs and ledger pins must be rechecked for any subsequent operation.

The guarded update briefly dropped the test lock. It woke the sleeping reader, replaced the existing package with data retained and restored the same test owner. The existing microphone grant survived.

```sh
adb -t 195 shell input keyevent KEYCODE_WAKEUP
adb -t 195 shell dpm remove-active-admin --user 0 org.primer.book/org.primer.policy.PrimerAdmin
adb -t 195 install --no-incremental -r -t .local/voice-build/caption.apk
adb -t 195 shell dpm set-device-owner --user 0 org.primer.book/org.primer.policy.PrimerAdmin
```

Postcheck passed. The APK matched the caption hash above. Same boot, verified firmware, owner, LOCKED, focused BookActivity, two pages and ledger unchanged, no pending request, `voice=ready`, no microphone duration and no fatal exceptions. No OS write, audio capture, paid page or physical voice trial. The previous signed reader remains available for an in-place rollback under the same identity and enrollment checks.

## Stage 5 linked side button update

2026-12-30 UTC · One supervised USB R1. These commands document this session. The private wrappers reject another transport, a changed build and reused apply markers. Do not replay them. The [firmware record](../haretic/increments/voice/STAGE5.md) and [forward return](../haretic/increments/voice/RETURN.md) pin the installer packages.

- The R1 started on 1000-primervoice, boot count 16 and slot A, USB transport 218. Verified the saved unit identity, unlocked state, four verified partition roots, services and profile, authenticated shell, single user with no accounts, camera parked, no active microphone, owner and locked Home. The device was asleep at 93%, 21.3 °C and on USB power. The Mac was on AC. Twelve visible pages and a saved draft were present with no pending generation.
- Rechecked the matching original recovery archive and its storage record, the pinned Haretic 1.0.1 source modules, libusb backend and the file-backed rehearsal. Independently extracted and rehashed all six payloads in both the 1750 and 1800 packages. The preflight parser initially read Android's summary column name as the first status field. Removing the column prefix resolved the read-only failure before any change.
- The new voiceLab supports both relays. Verified the current and replacement test APK hashes, test-only flag, same signing certificate, internet and audio permissions. The replacement used the same app ID with data retained. After restoring the owner, the microphone permission, local speech readiness, story, draft pointer, billing and speech receipts matched. No new idea or page was requested.

The private session used the local Android environment and the same Haretic library path as [stage 4](#stage-4-voice-update). The APK guard used the following commands through the verified transport. It checked for the existing Home task before considering a launch.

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
