# Stock recovery · BLOCKED

The [official developer guide](https://www.rabbit.tech/support/article/unlock-bootloader-rabbit-r1) requires a linked OS3 account, IMEI and warranty acknowledgment. Developer mode permanently voids warranty. Bootloader unlock enablement requires an online R1. Rabbit disclaims assistance with unlocking and restoring. Treat unlock as destructive and expect all local data to be lost.

The [official flash page](https://rabbit-hmi-oss.github.io/flashing/) requires developer access and unlock enablement. It references a Windows driver and a short preloader selection window. The Mac reached bootloader fastboot over USB. End-to-end recovery through the browser is untested. Do not invoke the page's device actions during inventory.

## Read-only audit · 2026-12-26

**Do not use Flash Stock ROM as a test.** The published [entry point](https://rabbit-hmi-oss.github.io/flashing/js/main.js) lines 63–87 sends a selected folder directly into the restore routine after file checks. The [restore code](https://rabbit-hmi-oss.github.io/flashing/js/stock-flash.js) lines 9–55, 59–91 and 100–211 has these effects if successful.

- It matches filenames. The reviewed routine shows no authenticated archive digest, build match or rollback check. If locked, it requests normal and critical unlocking.
- It erases user data and targets 29 partitions. These include both preloader copies, both LK bootloaders, both boot images, modem and power firmware, verified boot metadata, super and userdata. Slot B cannot be treated as a preserved fallback.
- It selects A, attempts to relock and then reboots. There is no intervening stock boot validation. This sequence conflicts with the project's protected-partition and relocking safeguards.

The [official release list](https://github.com/rabbit-hmi-oss/firmware/releases) showed v0.8.293 (2025-05-27) as latest. The public API returned null asset digests for all three stock ZIPs. The latest ZIP predates the date embedded in the observed bootloader string. That date alone cannot establish the running rabbitOS version or downgrade compatibility. No verified stock image, rollback indices or safe recovery route for this unit were established. See [source hashes](../firmware/source-manifest.json) and [hardware observations](HARDWARE_SESSION.md).

## Required checks before reconsidering recovery

1. Match hardware revision, stock build, partition map, rollback constraints and recovery route. Keep identifiers private. Confirm account access, activation requirements and backup limitations with the owner.
2. Identify an exact compatible [stock release](https://github.com/rabbit-hmi-oss/firmware/releases). GitHub asset metadata exposed no digest for the three stock ZIPs reviewed. Obtain independent publisher verification before proceeding. With separate download approval, preserve the original archive privately, compare its local SHA-256 with authenticated publisher evidence and check signatures, license and archive contents. A local hash alone cannot establish provenance.
3. Fill a private copy of the [recovery template](../firmware/recovery-manifest.template.json). Verify transport and entry without writes under separate authorization. Inspect the flash tool's exact partition effects and prerequisites. Stop if the route depends on unknown or protected partitions.
4. Require explicit approval for each operation. Record exact target, command, image and digest, expected loss, prerequisites, rollback and stop rules. Stop on low charge, disconnect, unexpected partition, missing hashes or unknown recovery state. Preserve the known bootable state and logs privately. Avoid speculative retries.
5. Before alternate firmware, require a supervised stock recovery rehearsal under separate approvals and verify boot, charging, wake, input and owner access. A stock restore does not establish safe relocking. [Verified boot states](https://source.android.com/docs/security/features/verifiedboot/device-state)
