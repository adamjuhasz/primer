# R1 handoff · read-only first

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
