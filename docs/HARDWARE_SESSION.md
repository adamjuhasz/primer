# R1 handoff · read-only first

**R01 is partial. R02–R04 remain NOT_RUN.** Run `make hardware-plan` on the host to print the proposed probes. The mock guard uses a synthetic model token. It cannot establish real identity.

The authorized read-only Mac `ioreg` observation reported manufacturer `Rabbit`, product `r1`, vendor ID 3725, product ID 8964 and `bcdDevice` 547 (decimal). Before emulator startup, ADB listed no targets. These USB descriptors establish host visibility only. The actual hardware revision, stock build, kernel, developer status, boot state, gauge, input mapping and recovery path remain unknown. Treat the table below as simulation assumptions until individually verified.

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
