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
